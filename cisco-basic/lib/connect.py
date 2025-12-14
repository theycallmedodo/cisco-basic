# -*- coding: utf-8 -*-
"""
lib/connect.py
SSH connection handling (obsługa połączenia SSH) for Cisco IOS/IOS-XE using Netmiko.
"""
VENDOR_CMDS = {
    "cisco":   {"backup": "show running-config",                 "save": "write memory"},
    "juniper": {"backup": "show configuration | display set",    "save": "commit"},
    "huawei":  {"backup": "display current-configuration",       "save": "save"},
    "comware": {"backup": "display current-configuration",       "save": "save force"},
}

def _vendor_from_dev(dev):
    v = (dev.get("vendor") or "").lower()
    if v: return v
    dt = (dev.get("device_type") or "").lower()
    if "juniper" in dt: return "juniper"
    if "huawei"  in dt: return "huawei"
    if "comware" in dt or "hp_" in dt: return "comware"
    return "cisco"

import os
import time
import yaml
from datetime import datetime
from typing import Dict, Any, List
from netmiko import ConnectHandler
from netmiko.exceptions import NetmikoTimeoutException, NetmikoAuthenticationException

INVENTORY_DEFAULT = "inventory/devices.yaml"

def get_device(name: str, inventory_path: str = INVENTORY_DEFAULT) -> Dict[str, Any]:
    with open(inventory_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    devices = data.get("devices") or {}
    if name not in devices:
        raise KeyError(f"Device '{name}' not found in {inventory_path}")
    dev = devices[name].copy()
    # Netmiko requires 'device_type' key (typ platformy)
    if "device_type" not in dev:
        dev["device_type"] = "cisco_xe"
    # Map common alias (mapowanie nazw)
    if dev["device_type"] in ("ios", "cisco_ios"):
        dev["device_type"] = "cisco_ios"
    elif dev["device_type"] in ("xe", "cisco_xe", "iosxe", "cisco_iosxe"):
        dev["device_type"] = "cisco_xe"
    # Optional port (opcjonalny port)
    if "port" not in dev:
        dev["port"] = 22
    return dev

class CiscoSession:
    """
    Context manager (menedżer kontekstu) for a Netmiko session.
    Provides helpers:
    - send_config(commands)  # push config set (zastosuj zestaw)
    - show(cmd)              # run show command (polecenie show)
    - save()                 # write memory
    - backup_running_config()
    """
    def __init__(self, device: Dict[str, Any], verbose: bool = False):
        self.device = device
        self.verbose = verbose
        self.conn = None

    def __enter__(self):
        try:
            self.conn = ConnectHandler(**self.device)
            # Enter enable (tryb uprzywilejowany)
            secret = self.device.get("secret")
            if secret:
                self.conn.enable()
            return self
        except (NetmikoTimeoutException, NetmikoAuthenticationException) as e:
            raise e

    def __exit__(self, exc_type, exc, tb):
        if self.conn:
            self.conn.disconnect()

    def send_config(self, commands: List[str]) -> str:
        """Send a list of configuration commands (lista komend konfiguracyjnych)."""
        if self.verbose:
            print("\n[DEBUG] CONFIG TO APPLY:")
            print("\n".join(commands))
        return self.conn.send_config_set(commands)

    def show(self, command: str) -> str:
        """Run a show command and return output (uruchom show)."""
        return self.conn.send_command(command, use_textfsm=False)

    def save(self):
        dev_dict = self.dev if hasattr(self, "dev") else self.device
        vendor = _vendor_from_dev(dev_dict)
        save_cmd = VENDOR_CMDS.get(vendor, VENDOR_CMDS["cisco"])["save"]

        if vendor == "juniper":
        # Junos: commit
            try:
                return self.conn.commit()
            except Exception:
                return self.show("commit")

        elif vendor in ("huawei", "comware"):
        # VRP/Comware: save (z potwierdzeniem)
            out = self.conn.send_command_timing(save_cmd)
            if any(x in out.lower() for x in ("y/n", "yes/no", "continue", "confirm")):
                out += self.conn.send_command_timing("y")
            return out

        else:
        # Cisco
            try:
                return self.conn.save_config()
            except Exception:
                return self.show(save_cmd)

    def backup_running_config(self) -> str:
        dev_dict = self.dev if hasattr(self, "dev") else self.device
        vendor = _vendor_from_dev(dev_dict)
        host = dev_dict.get("host", "unknown")

        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        filename = f"backups/{host}-{ts}.cfg"

        backup_cmd = VENDOR_CMDS.get(vendor, VENDOR_CMDS["cisco"])["backup"]
        out = self.show(backup_cmd)

        with open(filename, "w", encoding="utf-8") as f:
            f.write(out)
        return filename

    def run_commands(self, commands: List[str]):
        """Yield output for each provided command (compat for GUI streaming)."""
        if not self.conn:
            raise RuntimeError("Session not connected")
        for cmd in commands:
            if not isinstance(cmd, str):
                raise TypeError("Commands must be strings")
            stripped = cmd.strip()
            if not stripped:
                continue
            yield self.conn.send_command(stripped, use_textfsm=False)
