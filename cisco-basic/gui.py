#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modern customtkinter GUI for cisco-basic.

This version removes the accidental nested duplicate module so the
application can actually start and display its window. It keeps the
existing workflows (dry-run support, helper function calls, threading)
while adding lightweight startup logging for easier diagnostics.
"""

from __future__ import annotations

import colorsys
import math
import os
import sys
import time
import platform
import threading
import traceback
import tkinter as tk
from tkinter import messagebox

try:
    import customtkinter as ctk
except Exception as exc:  # pragma: no cover - user environment issue
    raise RuntimeError(
        "customtkinter is required. Install dependencies via requirements.txt"
    ) from exc

import yaml

from lib.connect import get_device, CiscoSession
from lib.helpers import (
    build_vlan_access_vendor,
    build_assign_ip_vendor,
    build_dhcp_commands,
    build_acl_commands,
    build_ssh_baseline_commands,
    build_preconfig_commands,
    build_trunk_commands,
    build_port_security_commands,
    build_static_route_vendor,
    build_ospf_vendor,
    build_rip_routing_commands,
    build_eigrp_commands,
    POST_CHECK_COMMANDS,
)

LOG_PATH = os.path.join(os.getcwd(), "gui_start.log")
INVENTORY_PATH = os.path.join("inventory", "devices.yaml")


def _write_log(msg: str) -> None:
    """Append a timestamped line to the local GUI log."""
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except Exception:
        pass  # logging must never crash the GUI


def _excepthook(exc_type, exc_value, exc_tb):  # pragma: no cover - crash path
    tb = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    _write_log("UNCAUGHT EXCEPTION:\n" + tb)
    sys.__excepthook__(exc_type, exc_value, exc_tb)


sys.excepthook = _excepthook
_write_log("=== gui.py starting ===")
_write_log(f"Python: {platform.python_version()} exec: {sys.executable}")
_write_log(f"CWD: {os.getcwd()}")


def load_devices(path: str = INVENTORY_PATH) -> list[str]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        return list((data.get("devices") or {}).keys())
    except FileNotFoundError:
        _write_log(f"Inventory not found at {path}")
    except Exception as exc:  # pragma: no cover - IO error
        _write_log(f"Failed to load inventory: {exc}")
    return []


def run_in_thread(fn):
    def wrapper(*args, **kwargs):
        thread = threading.Thread(target=fn, args=args, kwargs=kwargs, daemon=True)
        thread.start()

    return wrapper


class ModernApp(ctk.CTk):
    def __init__(self):
        _write_log("ModernApp.__init__ start")
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        self.title("cisco-basic • Modern UI")
        self.geometry("1000x640")

        # Animated gradient banner across the top edge for subtle motion feedback.
        self.gradient_canvas = tk.Canvas(self, height=24, highlightthickness=0, bd=0)
        self.gradient_canvas.pack(side="top", fill="x")
        self.gradient_phase = 0.0
        self.gradient_wave = 0.0
        self.gradient_canvas.bind("<Configure>", lambda _event: self._draw_gradient())
        self.after(80, self._animate_gradient)

        # Sidebar
        sidebar = ctk.CTkFrame(self, width=260, corner_radius=0)
        sidebar.pack(side="left", fill="y")

        ctk.CTkLabel(
            sidebar,
            text="cisco-basic",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(pady=(18, 12))

        ctk.CTkLabel(sidebar, text="Device").pack(padx=12, anchor="w")
        self.device_var = tk.StringVar()
        self.device_menu = ctk.CTkOptionMenu(sidebar, variable=self.device_var, values=[], width=220)
        self.device_menu.pack(padx=12, pady=(0, 8))

        ctk.CTkLabel(sidebar, text="Action").pack(padx=12, anchor="w")
        self.action_var = tk.StringVar(value="vlan")
        actions = [
            "vlan",
            "assign-ip",
            "dhcp",
            "acl",
            "ssh-baseline",
            "preconfig",
            "trunk",
            "port-security",
            "static-route",
            "ospf",
            "rip",
            "eigrp",
        ]
        self.action_menu = ctk.CTkOptionMenu(
            sidebar,
            variable=self.action_var,
            values=actions,
            width=220,
            command=lambda _: self.render_form(),
        )
        self.action_menu.pack(padx=12, pady=(0, 8))

        self.dry_var = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            sidebar, text="Dry-run (no device changes)", variable=self.dry_var
        ).pack(padx=12, pady=(6, 6))

        self.run_btn = ctk.CTkButton(sidebar, text="Run", fg_color="#7c3aed", command=self.on_run_clicked)
        self.run_btn.pack(padx=12, pady=(12, 6), fill="x")

        ctk.CTkButton(sidebar, text="Reload devices", command=self.reload_devices).pack(
            padx=12, pady=(6, 6), fill="x"
        )
        ctk.CTkButton(sidebar, text="Clear output", command=lambda: self.set_output("")).pack(
            padx=12, pady=(6, 12), fill="x"
        )

        # Main content (form + output)
        content = ctk.CTkFrame(self)
        content.pack(side="right", fill="both", expand=True, padx=12, pady=12)

        self.form_frame = ctk.CTkFrame(content)
        self.form_frame.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.form_widgets: dict[str, tk.Variable | ctk.CTkTextbox] = {}

        self.output = ctk.CTkTextbox(content, wrap="word", height=20)
        self.output.grid(row=1, column=0, sticky="nsew")

        content.grid_rowconfigure(1, weight=1)
        content.grid_columnconfigure(0, weight=1)

        self.current_vendor = "cisco"

        self.reload_devices()
        self.render_form()
        _write_log("ModernApp.__init__ complete")

    def reload_devices(self):
        devices = load_devices()
        if devices:
            self.device_menu.configure(values=devices)
            if not self.device_var.get():
                self.device_var.set(devices[0])
        else:
            self.device_var.set("")

    def set_output(self, text: str, append: bool = False):
        if not append:
            self.output.delete("0.0", tk.END)
        self.output.insert(tk.END, text + ("" if text.endswith("\n") else "\n"))
        self.output.see(tk.END)

    def clear_form(self):
        for widget in self.form_frame.winfo_children():
            widget.destroy()
        self.form_widgets.clear()

    def add_entry(self, label: str, key: str, default: str = ""):
        row = ctk.CTkFrame(self.form_frame)
        row.pack(fill="x", pady=6)
        ctk.CTkLabel(row, text=label, width=180, anchor="w").pack(side="left")
        var = tk.StringVar(value=default)
        entry = ctk.CTkEntry(row, textvariable=var)
        entry.pack(side="left", fill="x", expand=True, padx=(12, 0))
        self.form_widgets[key] = var

    def add_textarea(self, label: str, key: str, default: str = ""):
        row = ctk.CTkFrame(self.form_frame)
        row.pack(fill="x", pady=6)
        ctk.CTkLabel(row, text=label, width=180, anchor="nw").pack(side="left")
        txt = ctk.CTkTextbox(row, width=600, height=80)
        txt.pack(side="left", fill="x", expand=True, padx=(12, 0))
        txt.delete("0.0", tk.END)
        txt.insert(tk.END, default)
        self.form_widgets[key] = txt

    def add_option(self, label: str, key: str, values: list[str], default: str | None = None):
        row = ctk.CTkFrame(self.form_frame)
        row.pack(fill="x", pady=6)
        ctk.CTkLabel(row, text=label, width=180, anchor="w").pack(side="left")
        var = tk.StringVar(value=default or (values[0] if values else ""))
        option = ctk.CTkOptionMenu(row, variable=var, values=values)
        option.pack(side="left", padx=(12, 0))
        self.form_widgets[key] = var

    def add_checkbox(self, label: str, key: str, default: bool = False):
        row = ctk.CTkFrame(self.form_frame)
        row.pack(fill="x", pady=6)
        ctk.CTkLabel(row, text=label, width=180, anchor="w").pack(side="left")
        var = tk.BooleanVar(value=default)
        ctk.CTkCheckBox(row, variable=var).pack(side="left", padx=(12, 0))
        self.form_widgets[key] = var

    def render_form(self):
        self.clear_form()
        action = self.action_var.get()
        if action == "vlan":
            self.add_entry("VLAN ID", "vlan", "")
            self.add_entry("VLAN name", "name", "USERS")
            self.add_entry("Access interface", "access_if", "Vlan20")
            self.add_entry("Description (optional)", "desc", "")
        elif action == "assign-ip":
            self.add_entry("Interface", "interface", "Vlan20")
            self.add_entry("IP address", "ip", "192.168.20.1")
            self.add_entry("Mask", "mask", "255.255.255.0")
            self.add_entry("Description (optional)", "desc", "")
        elif action == "dhcp":
            self.add_entry("Pool name", "name", "USERS")
            self.add_entry("Network (CIDR)", "network", "192.168.20.0/24")
            self.add_entry("Gateway", "gw", "192.168.20.1")
            self.add_entry("DNS server", "dns", "8.8.8.8")
            self.add_textarea("Excluded addresses (one per line)", "excluded", "")
        elif action == "acl":
            self.add_entry("ACL name", "name", "USERS-ACL")
            self.add_textarea("Rule(s)", "rules", "permit 192.168.20.0 0.0.0.255")
            self.add_entry("Apply interface", "apply_if", "Vlan20")
            self.add_option("Direction", "direction", ["in", "out"], default="out")
        elif action == "ssh-baseline":
            self.add_entry("Hostname", "hostname", "switch1")
            self.add_entry("Domain", "domain", "example.local")
            self.add_entry("Username", "user", "admin")
            self.add_entry("Password", "password", "")
            self.add_entry("Exec timeout (min)", "exec_timeout", "5")
        elif action == "preconfig":
            self.add_entry("Username", "pc_user", "admin")
            self.add_entry("Password", "pc_password", "admin")
            self.add_entry("Loopback IP", "loop_ip", "10.0.0.1")
            self.add_entry("Loopback mask", "loop_mask", "255.255.255.255")
            self.add_entry("Hostname (optional)", "pc_hostname", "")
            self.add_checkbox("Enable telnet", "enable_telnet", True)
            self.add_entry("Exec timeout (min)", "pc_exec_timeout", "10")
        elif action == "trunk":
            self.add_entry("Interface", "interface", "GigabitEthernet1/0/1")
            self.add_entry("Allowed VLANs", "vlans", "10,20,30")
            self.add_entry("Native VLAN (optional)", "native", "")
            self.add_entry("Description (optional)", "desc", "")
        elif action == "port-security":
            self.add_entry("Interface", "interface", "GigabitEthernet1/0/2")
            self.add_option("Max MACs", "max_macs", ["1", "2", "3"], default="1")
            self.add_checkbox("Sticky", "sticky", True)
            self.add_option("Violation", "violation", ["restrict", "shutdown", "protect"], default="restrict")
            self.add_entry("Aging time (min)", "aging", "0")
            self.add_entry("Description (optional)", "desc", "")
        elif action == "static-route":
            self.add_entry("Network (dest)", "dest", "0.0.0.0/0")
            self.add_entry("Next-hop", "next_hop", "192.168.1.1")
            self.add_entry("Distance (optional)", "distance", "")
        elif action == "ospf":
            self.add_entry("Process ID", "pid", "1")
            self.add_textarea("Network(s)", "network", "10.0.0.0/8")
            self.add_entry("Area", "area", "0")
            self.add_entry("Router ID (optional)", "router_id", "")
        elif action == "rip":
            self.add_textarea("Networks (one per line)", "networks", "10.0.0.0/8")
            self.add_option("Version", "version", ["1", "2"], default="2")
        elif action == "eigrp":
            self.add_entry("AS number", "asn", "100")
            self.add_textarea("Networks (one per line)", "networks", "10.0.0.0/8")
            self.add_entry("Router ID (optional)", "router_id", "")

    def build_commands_for_action(self):
        action = self.action_var.get()
        try:
            if action == "vlan":
                vid = int(self.form_widgets["vlan"].get())
                name = self.form_widgets["name"].get() or None
                access_if = self.form_widgets["access_if"].get() or None
                desc = self.form_widgets["desc"].get() or None
                return build_vlan_access_vendor(self.current_vendor, vid, name, access_if, desc)
            if action == "assign-ip":
                iface = self.form_widgets["interface"].get()
                ip = self.form_widgets["ip"].get()
                mask = self.form_widgets["mask"].get()
                desc = self.form_widgets["desc"].get() or None
                return build_assign_ip_vendor(self.current_vendor, iface, ip, mask, desc)
            if action == "dhcp":
                name = self.form_widgets["name"].get()
                network = self.form_widgets["network"].get()
                gw = self.form_widgets["gw"].get() or None
                dns = self.form_widgets["dns"].get() or None
                excluded_box = self.form_widgets.get("excluded")
                excluded = []
                if isinstance(excluded_box, ctk.CTkTextbox):
                    excluded = [line.strip() for line in excluded_box.get("0.0", tk.END).splitlines() if line.strip()]
                return build_dhcp_commands(name, network, gw, dns, excluded)
            if action == "acl":
                name = self.form_widgets["name"].get()
                rules_box = self.form_widgets["rules"]
                rules = []
                if isinstance(rules_box, ctk.CTkTextbox):
                    rules = [line for line in rules_box.get("0.0", tk.END).splitlines() if line.strip()]
                apply_if = self.form_widgets["apply_if"].get() or ""
                direction = self.form_widgets["direction"].get() or "in"
                return build_acl_commands(name, rules, apply_if, direction)
            if action == "ssh-baseline":
                hostname = self.form_widgets["hostname"].get() or ""
                domain = self.form_widgets["domain"].get() or ""
                user = self.form_widgets["user"].get() or ""
                password = self.form_widgets["password"].get() or ""
                exec_timeout = int(self.form_widgets["exec_timeout"].get() or 5)
                return build_ssh_baseline_commands(hostname, domain, user, password, exec_timeout)
            if action == "preconfig":
                username = self.form_widgets["pc_user"].get() or "admin"
                password = self.form_widgets["pc_password"].get() or "admin"
                loop_ip = self.form_widgets["loop_ip"].get() or ""
                loop_mask = self.form_widgets["loop_mask"].get() or ""
                hostname = self.form_widgets["pc_hostname"].get() or ""
                enable_telnet = bool(self.form_widgets["enable_telnet"].get())
                exec_timeout = int(self.form_widgets["pc_exec_timeout"].get() or 10)
                return build_preconfig_commands(
                    username, password, loop_ip, loop_mask, hostname, enable_telnet, exec_timeout
                )
            if action == "trunk":
                iface = self.form_widgets["interface"].get()
                allowed = self.form_widgets["vlans"].get() or ""
                native = self.form_widgets["native"].get() or ""
                native_val = int(native) if native.strip().isdigit() else None
                desc = self.form_widgets["desc"].get() or None
                return build_trunk_commands(iface, allowed, native_val, desc)
            if action == "port-security":
                iface = self.form_widgets["interface"].get()
                max_macs = int(self.form_widgets["max_macs"].get() or 1)
                sticky = bool(self.form_widgets["sticky"].get())
                violation = self.form_widgets["violation"].get() or "restrict"
                aging = int(self.form_widgets["aging"].get() or 0)
                desc = self.form_widgets["desc"].get() or None
                return build_port_security_commands(
                    iface,
                    maximum=max_macs,
                    sticky=sticky,
                    violation=violation,
                    aging_time=aging,
                    desc=desc,
                )
            if action == "static-route":
                dest = self.form_widgets["dest"].get()
                next_hop = self.form_widgets["next_hop"].get()
                distance = self.form_widgets["distance"].get().strip()
                dist_val = int(distance) if distance else None
                return build_static_route_vendor(self.current_vendor, dest, next_hop, dist_val)
            if action == "ospf":
                pid = int(self.form_widgets["pid"].get() or 1)
                networks_box = self.form_widgets["network"]
                networks = []
                if isinstance(networks_box, ctk.CTkTextbox):
                    networks = [line.strip() for line in networks_box.get("0.0", tk.END).splitlines() if line.strip()]
                area = self.form_widgets["area"].get() or "0"
                router_id = self.form_widgets["router_id"].get() or None
                return build_ospf_vendor(self.current_vendor, pid, networks or [""], area, router_id)
            if action == "rip":
                networks_box = self.form_widgets["networks"]
                networks = []
                if isinstance(networks_box, ctk.CTkTextbox):
                    networks = [line.strip() for line in networks_box.get("0.0", tk.END).splitlines() if line.strip()]
                version = self.form_widgets["version"].get()
                return build_rip_routing_commands(networks, version2=(version == "2"))
            if action == "eigrp":
                asn = int(self.form_widgets["asn"].get() or 100)
                networks_box = self.form_widgets["networks"]
                networks = []
                if isinstance(networks_box, ctk.CTkTextbox):
                    networks = [line.strip() for line in networks_box.get("0.0", tk.END).splitlines() if line.strip()]
                router_id = self.form_widgets["router_id"].get() or None
                return build_eigrp_commands(asn, networks, router_id)
        except Exception as exc:
            return [f"Error building commands: {exc}"]

    @run_in_thread
    def on_run_clicked(self):
        _write_log("Run button pressed")
        self.run_btn.configure(state="disabled")
        try:
            commands = self.build_commands_for_action()
            if not isinstance(commands, (list, tuple)):
                commands = [commands]

            if self.dry_var.get():
                self.set_output("DRY-RUN: the following commands would be executed:")
                for cmd in commands:
                    self.set_output(cmd, append=True)
                return

            device_name = self.device_var.get()
            if not device_name:
                messagebox.showwarning("No device", "Select a device first")
                return

            device_obj = get_device(device_name)
            self.set_output(f"Connecting to {device_name}...")
            with CiscoSession(device_obj) as session:
                response = session.send_config(list(commands))
                if response:
                    self.set_output(response, append=True)
                session.save()
                for check in POST_CHECK_COMMANDS:
                    try:
                        self.set_output(f"Post-check: {check}", append=True)
                        self.set_output(session.show(check), append=True)
                    except Exception as check_exc:
                        warn = f"[WARN] {check}: {check_exc}"
                        self.set_output(warn, append=True)
                        _write_log(warn)
        except Exception:
            tb = traceback.format_exc()
            self.set_output(tb)
            _write_log(tb)
        finally:
            self.run_btn.configure(state="normal")

    def _hsv_to_hex(self, hue: float, value: float = 1.0) -> str:
        r, g, b = colorsys.hsv_to_rgb(hue % 1.0, 0.65, max(0.0, min(1.0, value)))
        return f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"

    def _draw_gradient(self):
        canvas = self.gradient_canvas
        width = max(canvas.winfo_width(), 1)
        height = max(canvas.winfo_height(), 1)
        canvas.delete("all")
        steps = 80
        slice_width = width / steps
        for i in range(steps):
            hue = (self.gradient_phase + i / steps) % 1.0
            # Small sine wave to pulse brightness and create more apparent animation.
            value = 0.8 + 0.2 * math.sin(self.gradient_wave + (i / steps) * 2 * math.pi)
            color = self._hsv_to_hex(hue, value)
            x0 = int(i * slice_width)
            x1 = int((i + 1) * slice_width) + 1
            canvas.create_rectangle(x0, 0, x1, height, outline="", fill=color)

    def _animate_gradient(self):
        self.gradient_phase = (self.gradient_phase + 0.01) % 1.0
        self.gradient_wave = (self.gradient_wave + 0.15) % (2 * math.pi)
        self._draw_gradient()
        self.after(80, self._animate_gradient)


def main():
    _write_log("main() creating ModernApp")
    app = ModernApp()
    _write_log("Starting mainloop")
    app.mainloop()
    _write_log("mainloop exited")


if __name__ == "__main__":
    main()
