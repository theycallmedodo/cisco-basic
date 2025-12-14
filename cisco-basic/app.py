#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cisco-basic/app.py
Entry point (punkt wejścia) – minimal CLI + tryb menu interaktywnego.

Uses:
- Netmiko (SSH transport do urządzeń Cisco IOS/IOS-XE)
- PyYAML (ładowanie inventory)
- argparse (CLI parser)
- logging (prosty log operacji)

Design goal: simple and readable (proste i czytelne).
"""

import argparse
import sys
from lib.connect import CiscoSession, get_device
from lib.helpers import (
    ensure_dirs, init_logger, log_info, mask_from_prefix, 
    ip_and_mask_from_args, build_assign_ip_commands, build_dhcp_commands,
    build_vlan_commands, build_acl_commands, build_ssh_baseline_commands,
    POST_CHECK_COMMANDS
)

def print_dry_run(cmds):
    print("\n--- DRY-RUN (plan) ---")
    for c in cmds:
        print(c)
    print("--- END ---\n")

def run_commands(device_name, cmds, args):
    """Execute command set (wykonaj zestaw komend) or dry-run."""
    if args.check:
        print_dry_run(cmds)
        return

    dev = get_device(device_name, args.inventory)
    ensure_dirs()
    logger = init_logger()
    log_info(logger, f"Target device: {device_name} -> {dev.get('host')}")
    try:
        with CiscoSession(dev, verbose=args.verbose) as sess:
            # Backup before changes (backup przed zmianami)
            backup_file = sess.backup_running_config()
            log_info(logger, f"Backup saved to: {backup_file}")

            # Send config
            out = sess.send_config(cmds)
            log_info(logger, f"Applied {len(cmds)} commands.")
            if args.verbose:
                print("\n--- DEVICE RESPONSE (send_config_set) ---")
                print(out)
                print("--- END ---")

            # Save config (zapisz konfigurację)
            sess.save()
            log_info(logger, "Configuration saved (write memory).")

            # Quick post-checks (szybkie sprawdzenie)
            print("\n--- QUICK POST-CHECKS ---")
            for sc in POST_CHECK_COMMANDS:
                try:
                    res = sess.show(sc)
                    print(f"\n# {sc}\n{res}\n")
                except Exception as e:
                    print(f"[WARN] Failed '{sc}': {e}")
            print("--- END ---\n")

    except Exception as e:
        print(f"[ERROR] {type(e).__name__}: {e}")
        sys.exit(2)

def cli():
    parser = argparse.ArgumentParser(
        description="Cisco IOS/IOS-XE basic automation via Netmiko (prosty automat konfiguracji)."
    )
    parser.add_argument("--device", help="Device name from inventory (nazwa z inventory/devices.yaml)")
    parser.add_argument("--inventory", default="inventory/devices.yaml", help="Path to inventory YAML")
    parser.add_argument("--check", action="store_true", help="Dry-run: print planned commands only (bez wysyłania)")
    parser.add_argument("--verbose", action="store_true", help="Verbose output")

    sub = parser.add_subparsers(dest="cmd")

    # assign-ip
    p_ip = sub.add_parser("assign-ip", help="Assign IP to L3 interface or SVI (przypisz adres IP)")
    p_ip.add_argument("--interface", required=True, help="e.g., GigabitEthernet0/0/1 or Vlan10")
    p_ip.add_argument("--ip", required=True, help="IPv4 address, e.g. 192.0.2.10")
    p_ip.add_argument("--mask", required=True, help="Subnet mask, e.g. 255.255.255.0")
    p_ip.add_argument("--desc", default=None, help="Description (opis) for the interface")

    # dhcp
    p_dhcp = sub.add_parser("dhcp", help="Enable basic DHCP server (włącz prosty DHCP)")
    p_dhcp.add_argument("--name", required=True, help="Pool name")
    p_dhcp.add_argument("--network", required=True, help="CIDR, e.g. 10.10.10.0/24")
    p_dhcp.add_argument("--gw", required=True, help="Default gateway (default-router)")
    p_dhcp.add_argument("--dns", required=True, help="DNS server, single IP")
    p_dhcp.add_argument("--exclude", nargs="*", default=[], help="Excluded addresses (pojedyncze IP)")

    # vlan
    p_vlan = sub.add_parser("vlan", help="Create VLAN and set access port (utwórz VLAN i przypisz port access)")
    p_vlan.add_argument("--vlan", type=int, required=True, help="VLAN ID")
    p_vlan.add_argument("--name", default=None, help="VLAN name (opcjonalnie)")
    p_vlan.add_argument("--access-if", required=True, help="Access interface, e.g., Gi0/0/2")
    p_vlan.add_argument("--desc", default=None, help="Description on access interface")

    # acl
    p_acl = sub.add_parser("acl", help="Create standard ACL and apply (utwórz ACL standard i przypnij)")
    p_acl.add_argument("--name", required=True, help="ACL name")
    p_acl.add_argument("--rule", action="append", required=True,
                       help="e.g., 'permit 10.0.0.0 0.0.0.255' or 'deny any'. Repeatable.")
    p_acl.add_argument("--apply-if", required=True, help="Interface to apply, e.g., Vlan10 or Gi0/0/1")
    p_acl.add_argument("--direction", choices=["in", "out"], required=True, help="Direction (kierunek)")

    # ssh-baseline
    p_ssh = sub.add_parser("ssh-baseline", help="Minimal SSH mgmt baseline (podstawy zarządzania SSH)")
    p_ssh.add_argument("--hostname", required=True)
    p_ssh.add_argument("--domain", required=True, help="ip domain-name")
    p_ssh.add_argument("--user", required=True, help="local username")
    p_ssh.add_argument("--password", required=True, help="local user password (uwaga: jawny tekst)")
    p_ssh.add_argument("--exec-timeout", type=int, default=10, help="exec-timeout (minutes)")

    # If no subcommand: interactive mini-menu
    args = parser.parse_args()

    if not args.cmd:
        print("\n== cisco-basic: mini menu (tryb interaktywny) ==")
        print("1) assign-ip")
        print("2) dhcp")
        print("3) vlan")
        print("4) acl")
        print("5) ssh-baseline")
        choice = input("Wybierz (1-5): ").strip()

        # Collect minimal inputs
        if choice == "1":
            args.cmd = "assign-ip"
            if not args.device:
                args.device = input("Device (z inventory): ").strip()
            args.interface = input("Interface (np. Gi0/0/1 lub Vlan10): ").strip()
            args.ip = input("IP (np. 192.0.2.10): ").strip()
            args.mask = input("Mask (np. 255.255.255.0): ").strip()
            args.desc = input("Opis (opcjonalnie, Enter pomiń): ").strip() or None
        elif choice == "2":
            args.cmd = "dhcp"
            if not args.device:
                args.device = input("Device (z inventory): ").strip()
            args.name = input("Pool name: ").strip()
            args.network = input("Network CIDR (np. 10.10.10.0/24): ").strip()
            args.gw = input("Default-router (np. 10.10.10.1): ").strip()
            args.dns = input("DNS (np. 1.1.1.1): ").strip()
            excl = input("Excluded addresses (spacja, opcjonalnie): ").strip()
            args.exclude = excl.split() if excl else []
        elif choice == "3":
            args.cmd = "vlan"
            if not args.device:
                args.device = input("Device (z inventory): ").strip()
            args.vlan = int(input("VLAN ID: ").strip())
            args.name = input("VLAN name (opcjonalnie): ").strip() or None
            args.access_if = input("Access interface (np. Gi0/0/2): ").strip()
            args.desc = input("Opis interfejsu (opcjonalnie): ").strip() or None
        elif choice == "4":
            args.cmd = "acl"
            if not args.device:
                args.device = input("Device (z inventory): ").strip()
            args.name = input("ACL name: ").strip()
            rules = []
            print("Dodaj reguły (np. 'permit 10.0.0.0 0.0.0.255', pusta linia kończy):")
            while True:
                r = input("> ").strip()
                if not r:
                    break
                rules.append(r)
            args.rule = rules or ["permit any"]
            args.apply_if = input("Apply on interface (np. Vlan10): ").strip()
            args.direction = input("Direction (in/out): ").strip()
        elif choice == "5":
            args.cmd = "ssh-baseline"
            if not args.device:
                args.device = input("Device (z inventory): ").strip()
            args.hostname = input("Hostname: ").strip()
            args.domain = input("ip domain-name (np. example.local): ").strip()
            args.user = input("Local username: ").strip()
            args.password = input("User password: ").strip()
            try:
                args.exec_timeout = int(input("exec-timeout (minuty, domyślnie 10): ").strip() or "10")
            except:
                args.exec_timeout = 10
        else:
            print("Nieprawidłowy wybór.")
            sys.exit(1)

    # Dispatch per subcommand
    if args.cmd == "assign-ip":
        cmds = build_assign_ip_commands(args.interface, args.ip, args.mask, args.desc)
        run_commands(args.device, cmds, args)

    elif args.cmd == "dhcp":
        cmds = build_dhcp_commands(args.name, args.network, args.gw, args.dns, args.exclude)
        run_commands(args.device, cmds, args)

    elif args.cmd == "vlan":
        cmds = build_vlan_commands(args.vlan, args.name, args.access_if, args.desc)
        run_commands(args.device, cmds, args)

    elif args.cmd == "acl":
        cmds = build_acl_commands(args.name, args.rule, args.apply_if, args.direction)
        run_commands(args.device, cmds, args)

    elif args.cmd == "ssh-baseline":
        cmds = build_ssh_baseline_commands(args.hostname, args.domain, args.user, args.password, args.exec_timeout)
        run_commands(args.device, cmds, args)
    else:
        print("Unknown command.")
        sys.exit(1)

if __name__ == "__main__":
    cli()
