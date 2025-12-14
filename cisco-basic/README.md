# cisco-basic

Prosty program w **Python 3.11** do automatycznej konfiguracji **Cisco IOS/IOS‑XE** przez SSH z użyciem **Netmiko** i **PyYAML**. Minimalny, czytelny, łatwy w uruchomieniu.

## Funkcje (MVP)

- **Assign IP to interface / SVI** – ustawia *IP/maskę i opis* na interfejsie L3 (`no switchport`) lub SVI `VlanX` (jeśli SVI → tworzy też `vlan X`).
- **DHCP server (basic)** – tworzy pulę: `name`, `network/prefix`, `default-router`, `dns`, `exclude` (lista IP jako pojedyncze `ip dhcp excluded-address`).
- **VLAN + przypisanie portu** – tworzy `vlan <id> [name]` i ustawia port w tryb `access` do tego VLANu.
- **ACL (standard) + apply** – tworzy `ip access-list standard <NAME>` z regułami (np. `permit 10.0.0.0 0.0.0.255`, `deny any`) i przypina `ip access-group NAME in|out` na interfejsie.
- **SSH management (minimum)** – `hostname`, `ip domain-name`, `ip ssh v2`, `crypto key rsa 2048`, `line vty` (`transport ssh`, `login local`, `exec-timeout`), *jeden lokalny użytkownik* (`username ... secret ...`).
- **Save & verify** – `write memory` i szybkie post-checks: `show ip int br`, `show vlan brief`, `show access-lists`.

> **Uwaga o idempotency (idempotencja):** skrypt nie zapewnia pełnej idempotencji ani detekcji kolizji – jest *basic*.

## Struktura

```
cisco-basic/
 ├─ app.py            # punkt wejścia (menu + CLI)
 ├─ lib/
 │   ├─ connect.py    # nawiązywanie SSH, send_config_set, save, show, backup
 │   └─ helpers.py    # backup, log, generatory komend, utils
 ├─ inventory/
 │   └─ devices.yaml  # przykładowy szablon (placeholdery)
 ├─ backups/          # automatycznie tworzone
 ├─ logs/             # automatycznie tworzone
 └─ README.md
```

## Instalacja

Wymagane pakiety (minimalne):

```bash
pip install netmiko pyyaml
```

*(Opcjonalnie: `pip install textfsm` jeśli chcesz lepiej parsować `show` – nieużywane tutaj).*

## Konfiguracja inventory

Plik `inventory/devices.yaml`:

```yaml
devices:
  R1:
    host: 192.0.2.1
    username: cisco
    password: CHANGEME
    secret: ENABLE_PASS
    device_type: cisco_xe   # lub cisco_ios
    port: 22
```

> **Bezpieczeństwo:** nie trzymaj haseł w repo publicznym.

## Użycie – CLI

**Dry-run** w każdej komendzie: dodaj `--check` (pokaże planowane komendy, nic nie wyśle).

```bash
# Assign IP to L3 interfejsu:
python app.py --device R1 assign-ip --interface GigabitEthernet0/0/1 --ip 192.0.2.10 --mask 255.255.255.0 --desc "Uplink"

# Assign IP to SVI (utworzy też VLAN 10):
python app.py --device R1 assign-ip --interface Vlan10 --ip 10.10.10.1 --mask 255.255.255.0

# DHCP (basic):
python app.py --device R1 dhcp --name USERS --network 10.10.10.0/24 --gw 10.10.10.1 --dns 1.1.1.1 --exclude 10.10.10.1 10.10.10.2

# VLAN + access port:
python app.py --device R1 vlan --vlan 20 --name USERS --access-if Gi0/0/2

# ACL (standard) + apply:
python app.py --device R1 acl --name MGMT --rule "permit 10.0.0.0 0.0.0.255" --apply-if Vlan10 --direction in

# SSH baseline:
python app.py --device R1 ssh-baseline --hostname EDGE01 --domain example.local --user netops --password 'P@ss!' --exec-timeout 10
```

**Tryb interaktywny:** bez subkomendy pojawi się proste menu z pytaniami w konsoli.

## Dziennik i backup

- Przed zmianami skrypt robi `show running-config` → zapis do `backups/<host>-<timestamp>.cfg`.
- Tworzy prosty log dzienny w `logs/YYYY-MM-DD.log`.

## Ograniczenia / uwagi

- Brak pełnej idempotencji (np. powtórne uruchomienie może zgłaszać istniejące elementy).
- Tylko IOS/IOS‑XE (Netmiko `device_type`: `cisco_xe` / `cisco_ios`).
- ACL obsługiwane: *standard* (prosty przykład).
- **Dry-run** nie łączy się do urządzenia ani nie wykonuje backupu – tylko pokazuje komendy.

## Demo szybkie

1. Dry-run (nic nie zmienia):

```bash
python app.py --device R1 assign-ip --interface Vlan10 --ip 10.10.10.1 --mask 255.255.255.0 --check
```

2. Właściwe wykonanie:

```bash
python app.py --device R1 assign-ip --interface Vlan10 --ip 10.10.10.1 --mask 255.255.255.0
```

## Definition of Done

- Mogę wybrać urządzenie z `devices.yaml`.
- Uruchamiam: `assign-ip`, `vlan`, `dhcp`, `acl`, `ssh-baseline`.
- Z `--check` widzę planowane komendy.
- Bez `--check` konfiguracja jest wysyłana, `write memory` wykonane.
- Backup i log powstają.
