# -*- coding: utf-8 -*-
"""
lib/helpers.py
Utility helpers (narzędzia pomocnicze):
- logging, dirs
- command builders (generatory komend)
- vendor adapters (Cisco / Juniper / Huawei / Comware)
"""

import ipaddress
import logging
import os
from datetime import datetime
from typing import List, Optional


# -------------------- Utils --------------------

def ensure_dirs():
    os.makedirs("backups", exist_ok=True)
    os.makedirs("logs", exist_ok=True)


def init_logger():
    ensure_dirs()
    date = datetime.now().strftime("%Y-%m-%d")
    log_path = os.path.join("logs", f"{date}.log")
    logging.basicConfig(
        filename=log_path,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s"
    )
    return logging.getLogger("cisco-basic")


def log_info(logger, msg: str):
    print(msg)
    try:
        logger.info(msg)
    except Exception:
        pass


def mask_from_prefix(prefix_len: int) -> str:
    """Convert prefix length (/24) to dotted mask (maska kropkowa)."""
    return str(ipaddress.IPv4Network(f"0.0.0.0/{prefix_len}").netmask)


def ip_and_mask_from_args(ip: str, mask: Optional[str] = None):
    """Normalize IP and mask (normalizacja IP i maski)."""
    if "/" in ip:
        net = ipaddress.ip_interface(ip)
        return str(net.ip), str(net.netmask)
    if mask:
        return ip, mask
    raise ValueError("Provide ip/prefix or ip + mask (podaj ip/prefix lub ip + maskę)")


# -------------------- Cisco command builders (baseline) --------------------

def build_assign_ip_commands(interface: str, ip: str, mask: str, desc: Optional[str] = None) -> List[str]:
    """Assign IP to L3 interface or SVI (przypisz IP do L3 interfejsu lub SVI)."""
    ip_str, mask_str = ip_and_mask_from_args(ip, mask)

    cmds: List[str] = []
    # If SVI like Vlan10, ensure VLAN exists (jeśli SVI, upewnij się że VLAN istnieje)
    if interface.lower().startswith("vlan"):
        try:
            vlan_id = int(interface.lower().replace("vlan", ""))
            cmds += [f"vlan {vlan_id}", "exit"]
        except ValueError:
            pass

    cmds += [
        f"interface {interface}",
    ]
    if not interface.lower().startswith("vlan"):
        # On switches, make it L3 (no switchport) – may be ignored on routers (może być ignorowane)
        cmds.append("no switchport")
    if desc:
        cmds.append(f"description {desc}")
    cmds += [
        f"ip address {ip_str} {mask_str}",
        "no shutdown",
        "exit"
    ]
    return cmds


def build_dhcp_commands(name: str, network_cidr: str, gw: str, dns: str, excluded: List[str]) -> List[str]:
    """Build DHCP server commands (buduje komendy DHCP)."""
    net = ipaddress.ip_network(network_cidr, strict=False)
    mask = str(net.netmask)
    network_ip = str(net.network_address)

    cmds: List[str] = []
    # Excluded addresses – single lines (pojedyncze linie)
    for addr in excluded:
        cmds.append(f"ip dhcp excluded-address {addr}")

    cmds += [
        f"ip dhcp pool {name}",
        f" network {network_ip} {mask}",
        f" default-router {gw}",
        f" dns-server {dns}",
        " exit"
    ]
    return cmds


def build_vlan_commands(vlan_id: int, name: Optional[str], access_if: str, desc: Optional[str]) -> List[str]:
    """Create VLAN and set access port (utwórz VLAN i ustaw port access)."""
    cmds: List[str] = [
        f"vlan {vlan_id}",
    ]
    if name:
        cmds.append(f" name {name}")
    cmds += [
        " exit",
        f"interface {access_if}",
        "switchport mode access",
        f"switchport access vlan {vlan_id}",
    ]
    if desc:
        cmds.append(f"description {desc}")
    cmds += [
        "no shutdown",
        "exit"
    ]
    return cmds


def build_acl_commands(name: str, rules: List[str], apply_if: str, direction: str) -> List[str]:
    """Create standard ACL and apply to interface (utwórz ACL standard i przypnij)."""
    cmds: List[str] = [
        f"ip access-list standard {name}",
    ]
    for r in rules:
        # Accept raw rule line (przyjmij surową linię)
        cmds.append(f" {r}")
    cmds += [
        " exit",
        f"interface {apply_if}",
        f"ip access-group {name} {direction}",
        "exit"
    ]
    return cmds


def build_ssh_baseline_commands(hostname: str, domain: str, user: str, password: str, exec_timeout_min: int) -> List[str]:
    """Basic SSH mgmt baseline (podstawy zarządzania)."""
    cmds: List[str] = [
        f"hostname {hostname}",
        f"ip domain-name {domain}",
        "ip ssh version 2",
        "crypto key generate rsa modulus 2048",
        f"username {user} privilege 15 secret {password}",
        "line vty 0 4",
        " transport input ssh",
        " login local",
        f" exec-timeout {exec_timeout_min} 0",
        " exit"
    ]
    return cmds


def build_preconfig_commands(username: str, password: str,
                             loop_ip: str, loop_mask: str,
                             hostname: str = "", enable_telnet: bool = True,
                             exec_timeout_min: int = 10) -> list[str]:
    """
    Day-0 / preconfig:
    - (opc.) hostname
    - lokalny użytkownik privilege 15 (secret)
    - Loopback0 z IP/maską
    - Telnet+SSH na VTY z login local (jeśli enable_telnet=True)
    - no ip domain-lookup
    """
    cmds: list[str] = ["no ip domain-lookup"]
    if hostname:
        cmds.append(f"hostname {hostname}")

    cmds.append(f"username {username} privilege 15 secret {password}")

    cmds += [
        "interface Loopback0",
        f" ip address {loop_ip} {loop_mask}",
        " no shutdown",
        " exit",
    ]

    if enable_telnet:
        cmds += [
            "line vty 0 4",
            " transport input telnet ssh",
            " login local",
            f" exec-timeout {exec_timeout_min} 0",
            " exit",
        ]
    return cmds


def build_trunk_commands(trunk_if: str, allowed: str = "", native: int | None = None, desc: str | None = None) -> list[str]:
    cmds = [
        f"interface {trunk_if}",
        "switchport",
        "switchport mode trunk",
    ]
    if allowed:
        cmds.append(f"switchport trunk allowed vlan {allowed}")  # np. "10,20,30"
    if native:
        cmds.append(f"switchport trunk native vlan {native}")
    if desc:
        cmds.append(f"description {desc}")
    cmds += ["no shutdown", "exit"]
    return cmds


def build_port_security_commands(access_if: str, maximum: int = 2, sticky: bool = True,
                                 violation: str = "restrict", aging_time: int = 0,
                                 desc: str | None = None) -> list[str]:
    cmds = [
        f"interface {access_if}",
        "switchport",
        "switchport mode access",
        "switchport port-security",
        f"switchport port-security maximum {maximum}",
        f"switchport port-security violation {violation}",
    ]
    if sticky:
        cmds.append("switchport port-security mac-address sticky")
    if aging_time > 0:
        cmds.append(f"switchport port-security aging time {aging_time}")
    if desc:
        cmds.append(f"description {desc}")
    cmds += ["no shutdown", "exit"]
    return cmds


# -------------------- Routing (Cisco baseline) --------------------

def _cidr_to_net_and_mask(cidr: str) -> tuple[str, str]:
    net = ipaddress.ip_network(cidr, strict=False)
    return str(net.network_address), str(net.netmask)


def _wildcard_from_cidr(cidr: str) -> str:
    net = ipaddress.ip_network(cidr, strict=False)
    return str(net.hostmask)


def build_static_route_command(prefix_cidr: str, next_hop: str, distance: Optional[int] = None) -> List[str]:
    """ip route <network> <mask> <next-hop> [distance]"""
    n, m = _cidr_to_net_and_mask(prefix_cidr)
    cmd = f"ip route {n} {m} {next_hop}"
    if distance is not None and str(distance).strip():
        cmd += f" {int(distance)}"
    return [cmd]


def build_ospf_commands(process_id: int, networks_cidr: List[str], area: int, router_id: Optional[str] = None) -> List[str]:
    """Minimal OSPFv2: router ospf <pid>, optional router-id, network ... area <area>"""
    cmds: List[str] = [f"router ospf {int(process_id)}"]
    if router_id:
        cmds.append(f" router-id {router_id}")
    for c in networks_cidr:
        c = c.strip()
        if not c:
            continue
        n = str(ipaddress.ip_network(c, strict=False).network_address)
        w = _wildcard_from_cidr(c)
        cmds.append(f" network {n} {w} area {int(area)}")
    cmds.append(" exit")
    return cmds


def build_rip_routing_commands(networks: List[str], version2: bool = True, no_auto_summary: bool = True) -> List[str]:
    """RIPv2 basic: router rip, version 2, no auto-summary, network <major>"""
    cmds: List[str] = ["router rip"]
    if version2:
        cmds.append(" version 2")
    if no_auto_summary:
        cmds.append(" no auto-summary")
    for n in networks:
        n = n.strip()
        if n:
            cmds.append(f" network {n}")
    cmds.append(" exit")
    return cmds


def build_eigrp_commands(asn: int, networks_cidr: List[str], router_id: Optional[str] = None, no_auto_summary: bool = True) -> List[str]:
    """Classic EIGRP (IPv4): router eigrp <asn>, network <net> <wildcard>, no auto-summary"""
    cmds: List[str] = [f"router eigrp {int(asn)}"]
    if router_id:
        cmds.append(f" eigrp router-id {router_id}")
    if no_auto_summary:
        cmds.append(" no auto-summary")
    for c in networks_cidr:
        c = c.strip()
        if not c:
            continue
        n = str(ipaddress.ip_network(c, strict=False).network_address)
        w = _wildcard_from_cidr(c)
        cmds.append(f" network {n} {w}")
    cmds.append(" exit")
    return cmds


# -------------------- Vendor adapters (Cisco / Juniper / Huawei / Comware) --------------------

def _mask_to_prefix(mask: str) -> int:
    return ipaddress.IPv4Network(f"0.0.0.0/{mask}").prefixlen


def build_assign_ip_vendor(vendor: str, interface: str, ip: str, mask: str, desc: str | None):
    """IP na porcie/SVI – różne komendy per vendor."""
    vendor = (vendor or "cisco").lower()

    if vendor == "cisco":
        return build_assign_ip_commands(interface, ip, mask, desc)

    if vendor == "juniper":
        # Junos: 'set interfaces <if> unit 0 family inet address x/y'
        prefix = _mask_to_prefix(mask)
        cmds = []
        if desc:
            cmds.append(f"set interfaces {interface} description \"{desc}\"")
        cmds.append(f"set interfaces {interface} unit 0 family inet address {ip}/{prefix}")
        return cmds

    if vendor in ("huawei", "comware"):
        # VRP/Comware
        cmds = [f"interface {interface}"]
        if desc:
            cmds.append(f"description {desc}")
        cmds += [f"ip address {ip} {mask}", "quit"]
        return cmds

    # default -> Cisco
    return build_assign_ip_commands(interface, ip, mask, desc)


def build_vlan_access_vendor(vendor: str, vlan: int, name: str | None, access_if: str, desc: str | None):
    """Port access do VLAN – różne komendy per vendor."""
    vendor = (vendor or "cisco").lower()

    if vendor == "cisco":
        return build_vlan_commands(vlan, name, access_if, desc)

    if vendor == "juniper":
        vlan_name = name or f"VLAN{vlan}"
        cmds = [
            f"set vlans {vlan_name} vlan-id {vlan}",
            f"set interfaces {access_if} unit 0 family ethernet-switching interface-mode access",
            f"set interfaces {access_if} unit 0 family ethernet-switching vlan members {vlan_name}",
        ]
        if desc:
            cmds.append(f"set interfaces {access_if} description \"{desc}\"")
        return cmds

    if vendor in ("huawei", "comware"):
        cmds = [f"vlan {vlan}"]
        if name:
            cmds.append(f"name {name}")
        cmds += [
            "quit",
            f"interface {access_if}",
            "port link-type access",
            f"port default vlan {vlan}",
        ]
        if desc:
            cmds.append(f"description {desc}")
        cmds.append("quit")
        return cmds

    return build_vlan_commands(vlan, name, access_if, desc)


def build_static_route_vendor(vendor: str, prefix_cidr: str, next_hop: str, distance: int | None = None):
    """Statyczna trasa – różne komendy per vendor."""
    vendor = (vendor or "cisco").lower()

    if vendor == "cisco":
        return build_static_route_command(prefix_cidr, next_hop, distance)

    if vendor == "juniper":
        return [f"set routing-options static route {prefix_cidr} next-hop {next_hop}"]

    if vendor in ("huawei", "comware"):
        net = ipaddress.ip_network(prefix_cidr, strict=False)
        return [f"ip route-static {net.network_address} {net.netmask} {next_hop}"]

    return build_static_route_command(prefix_cidr, next_hop, distance)


def build_ospf_vendor(vendor: str, process_id: int, networks_cidr: list[str],
                      area: str = "0", router_id: Optional[str] = None) -> list[str]:
    """OSPF (basic) – różne komendy per vendor."""
    vendor = (vendor or "cisco").lower()

    if vendor == "cisco":
        return build_ospf_commands(process_id, networks_cidr, int(area), router_id)

    if vendor == "juniper":
        cmds = []
        if router_id:
            cmds.append(f"set routing-options router-id {router_id}")
        # MVP: włącz OSPF na wszystkich L3 interfejsach
        cmds.append("set protocols ospf area 0.0.0.0 interface all")
        return cmds

    if vendor in ("huawei", "comware"):
        cmds = [f"ospf {int(process_id)}", f" area 0.0.0.{int(area)}"]
        for c in networks_cidr:
            if not c.strip():
                continue
            net = ipaddress.ip_network(c, strict=False)
            cmds.append(f"  network {net.network_address} {net.hostmask}")
        cmds.append(" quit")
        cmds.append("quit")
        return cmds

    return build_ospf_commands(process_id, networks_cidr, int(area), router_id)


# -------------------- Post-checks --------------------

POST_CHECK_COMMANDS: List[str] = [
    "show ip interface brief",
    "show vlan brief",
    "show access-lists"
]
