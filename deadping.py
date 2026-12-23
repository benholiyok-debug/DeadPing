#!/usr/bin/env python3
"""
DEAD-PING — Metal Edition
A small, local Wi-Fi LAN discovery utility for the first 24 usable IPv4
addresses in the detected /24 network.

Use only on networks you own or are authorized to assess.
"""

from __future__ import annotations

import concurrent.futures
import datetime as dt
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from typing import Any

# ----------------------------- Configuration ------------------------------

HOST_LIMIT = 24
TCP_PORTS = (22, 80, 443, 445, 5353, 8080, 62078)
UDP_PORT = 40125
MAX_WORKERS = 12
PING_TIMEOUT = 1
ARP_TIMEOUT = 2
CONNECT_TIMEOUT = 0.45

# ------------------------------- Appearance -------------------------------

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
MAGENTA = "\033[95m"
CYAN = "\033[96m"
WHITE = "\033[97m"
GRAY = "\033[90m"


def supports_color() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def c(value: str, color: str) -> str:
    return f"{color}{value}{RESET}" if supports_color() else value


def banner() -> None:
    print()
    if shutil.which("toilet"):
        try:
            subprocess.run(
                ["toilet", "-f", "big", "-F", "metal", "DEAD-PING"],
                check=False,
                stdout=sys.stdout,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            print(c("██████╗ ███████╗ █████╗ ██████╗       ██████╗ ██╗███╗   ██╗ ██████╗", MAGENTA))
            print(c("██╔══██╗██╔════╝██╔══██╗██╔══██╗      ██╔══██╗██║████╗  ██║██╔════╝", MAGENTA))
            print(c("██║  ██║█████╗  ███████║██║  ██║█████╗██████╔╝██║██╔██╗ ██║██║  ███╗", MAGENTA))
            print(c("██║  ██║██╔══╝  ██╔══██║██║  ██║╚════╝██╔═══╝ ██║██║╚██╗██║██║   ██║", MAGENTA))
            print(c("██████╔╝███████╗██║  ██║██████╔╝      ██║     ██║██║ ╚████║╚██████╔╝", MAGENTA))
    else:
        print(c("╔══════════════════════════════════════╗", MAGENTA))
        print(c("║              DEAD-PING               ║", MAGENTA + BOLD))
        print(c("╚══════════════════════════════════════╝", MAGENTA))
        print(c("Tip: install 'toilet' for the full metal banner.", DIM))
    print(c("          METAL EDITION  /  LOCAL WI-FI DISCOVERY", GRAY))
    print()


def log(stage: str, message: str, color: str = CYAN) -> None:
    print(f"{c('[' + stage + ']', color)} {message}")


# ------------------------------ Prerequisites -----------------------------

def require_linux_tools() -> None:
    required = ("ip", "ping", "arping")
    missing = [name for name in required if shutil.which(name) is None]
    if missing:
        print(c("Missing system utilities: " + ", ".join(missing), RED))
        print("Run ./setup.sh to install the required packages.")
        raise SystemExit(1)


def ensure_root() -> None:
    """Re-launch through sudo so ARP and neighbour operations have permission."""
    if os.geteuid() == 0:
        return
    sudo = shutil.which("sudo")
    if not sudo:
        print(c("Root permission is required. Install sudo or run as root.", RED))
        raise SystemExit(1)
    print(c("DEAD-PING needs elevated permission for ARP/neighbour checks.", YELLOW))
    print("Requesting sudo permission...")
    os.execvp(sudo, [sudo, sys.executable, os.path.abspath(__file__), *sys.argv[1:]])


# ------------------------------- Network setup ----------------------------

def wireless_interfaces() -> list[str]:
    root = "/sys/class/net"
    found: list[str] = []
    try:
        for name in os.listdir(root):
            if os.path.isdir(os.path.join(root, name, "wireless")):
                found.append(name)
    except OSError:
        pass
    return sorted(found)


def interface_ipv4(interface: str) -> ipaddress.IPv4Interface:
    result = subprocess.run(
        ["ip", "-4", "-o", "addr", "show", "dev", interface, "scope", "global"],
        text=True, capture_output=True, check=False,
    )
    if result.returncode != 0 or not result.stdout.strip():
        raise RuntimeError(f"No active IPv4 address found on {interface}.")
    match = re.search(r"\binet\s+(\d+\.\d+\.\d+\.\d+/\d+)", result.stdout)
    if not match:
        raise RuntimeError(f"Could not read IPv4 address for {interface}.")
    return ipaddress.ip_interface(match.group(1))


def choose_network() -> tuple[str, ipaddress.IPv4Network, ipaddress.IPv4Address]:
    candidates = wireless_interfaces()
    if not candidates:
        raise RuntimeError("No wireless interface detected. Connect your Wi-Fi adapter first.")

    preferred = "wlan0" if "wlan0" in candidates else candidates[0]
    print(c(f"Wireless interface detected: {preferred}", GREEN))
    raw = input(f"Use {preferred}? Press Enter, or type another interface: ").strip()
    interface = raw or preferred

    if interface not in candidates:
        raise RuntimeError(f"{interface} is not detected as a wireless interface.")

    address = interface_ipv4(interface)
    network = address.network
    # Keep the tool intentionally limited to a /24 Wi-Fi segment.
    if network.prefixlen != 24:
        network = ipaddress.ip_network(f"{address.ip}/24", strict=False)

    hosts = list(network.hosts())
    if len(hosts) < HOST_LIMIT:
        raise RuntimeError("The detected network does not contain 24 usable host addresses.")
    return interface, network, address.ip


# ------------------------------- Probe stages -----------------------------

def ping_probe(ip: str, interface: str) -> bool:
    result = subprocess.run(
        ["ping", "-n", "-c", "1", "-W", str(PING_TIMEOUT), "-I", interface, ip],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
    )
    return result.returncode == 0


def arp_probe(ip: str, interface: str) -> str | None:
    result = subprocess.run(
        ["arping", "-c", "2", "-w", str(ARP_TIMEOUT), "-I", interface, ip],
        text=True, capture_output=True, check=False,
    )
    match = re.search(r"(?i)(?:reply from|unicast reply from)\s+" + re.escape(ip) +
                      r"\s+\[([0-9a-f:]{17})\]", result.stdout + result.stderr)
    if match:
        return match.group(1).lower()
    # Alternate arping output formats commonly include a MAC in parentheses.
    match = re.search(r"(?i)\b([0-9a-f]{2}(?::[0-9a-f]{2}){5})\b",
                      result.stdout + result.stderr)
    return match.group(1).lower() if match else None


def tcp_probe(ip: str) -> list[int]:
    opened: list[int] = []
    for port in TCP_PORTS:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(CONNECT_TIMEOUT)
                if sock.connect_ex((ip, port)) == 0:
                    opened.append(port)
        except OSError:
            continue
    return opened


def udp_probe(ip: str) -> str:
    """A lightweight UDP reachability hint; it does not prove a port is open."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(CONNECT_TIMEOUT)
            sock.sendto(b"DEAD-PING discovery probe", (ip, UDP_PORT))
            try:
                sock.recvfrom(512)
                return "response"
            except socket.timeout:
                return "no-response"
            except OSError:
                return "error"
    except OSError:
        return "error"


def resolve_hostname(ip: str) -> str | None:
    if not shutil.which("avahi-resolve"):
        return None
    result = subprocess.run(
        ["avahi-resolve", "-a", ip],
        text=True, capture_output=True, timeout=2, check=False,
    )
    if result.returncode == 0 and result.stdout.strip():
        parts = result.stdout.strip().split()
        return parts[-1] if len(parts) > 1 else None
    return None


def neighbour_info(ip: str, interface: str) -> dict[str, str | None]:
    result = subprocess.run(
        ["ip", "neigh", "show", ip, "dev", interface],
        text=True, capture_output=True, check=False,
    )
    line = result.stdout.strip()
    if not line:
        return {"mac": None, "state": None}
    mac_match = re.search(r"\blladdr\s+([0-9a-f:]{17})", line, re.I)
    state_match = re.search(r"\b(REACHABLE|STALE|DELAY|PROBE|FAILED|INCOMPLETE|PERMANENT|NOARP)\b", line)
    return {
        "mac": mac_match.group(1).lower() if mac_match else None,
        "state": state_match.group(1) if state_match else None,
    }


# --------------------------------- Scan -----------------------------------

def scan_host(ip: str, interface: str) -> dict[str, Any]:
    row: dict[str, Any] = {
        "ip": ip,
        "icmp": False,
        "arp_mac": None,
        "tcp_open": [],
        "udp_40125": "not-tested",
        "hostname": None,
        "neighbour_mac": None,
        "neighbour_state": None,
        "online": False,
    }
    row["icmp"] = ping_probe(ip, interface)
    row["arp_mac"] = arp_probe(ip, interface)
    row["tcp_open"] = tcp_probe(ip)
    row["udp_40125"] = udp_probe(ip)
    row["hostname"] = resolve_hostname(ip)
    neigh = neighbour_info(ip, interface)
    row["neighbour_mac"] = neigh["mac"]
    row["neighbour_state"] = neigh["state"]
    row["online"] = bool(
        row["icmp"] or row["arp_mac"] or row["tcp_open"] or row["neighbour_mac"]
    )
    return row


def main() -> None:
    banner()
    require_linux_tools()
    ensure_root()

    try:
        interface, network, local_ip = choose_network()
    except (RuntimeError, OSError) as exc:
        print(c(f"Setup error: {exc}", RED))
        raise SystemExit(1)

    hosts = list(network.hosts())[:HOST_LIMIT]
    print()
    log("NET", f"Interface : {interface}", WHITE)
    log("NET", f"Local IP  : {local_ip}", WHITE)
    log("NET", f"Network   : {network}", WHITE)
    log("NET", f"Target set: {hosts[0]} - {hosts[-1]} ({len(hosts)} hosts)", WHITE)
    print()
    print(c("Starting four-stage local discovery...", MAGENTA + BOLD))

    # Clear stale cache entries so old neighbour records are not mistaken
    # for fresh scan evidence. The kernel may repopulate entries during probes.
    subprocess.run(
        ["ip", "neigh", "flush", "nud", "stale", "dev", interface],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
    )

    started = time.time()
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(scan_host, str(ip), interface): str(ip) for ip in hosts}
        total = len(futures)
        completed = 0
        for future in concurrent.futures.as_completed(futures):
            completed += 1
            ip = futures[future]
            try:
                row = future.result()
                results.append(row)
                if row["online"]:
                    details = []
                    if row["arp_mac"]:
                        details.append("MAC " + row["arp_mac"])
                    if row["tcp_open"]:
                        details.append("TCP " + ",".join(map(str, row["tcp_open"])))
                    log("LIVE", f"{ip}  " + (" | ".join(details) or "ICMP/neighbor evidence"), GREEN)
            except Exception as exc:
                log("WARN", f"{ip}: {exc}", YELLOW)
            print(f"\r{c('[SCAN]', BLUE)} {completed:02d}/{total:02d} hosts checked", end="", flush=True)

    print()
    results.sort(key=lambda item: ipaddress.ip_address(item["ip"]))
    online = [row for row in results if row["online"]]
    elapsed = round(time.time() - started, 2)

    report = {
        "tool": "DEAD-PING",
        "edition": "Metal Edition",
        "version": "2.0.0",
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        "interface": interface,
        "local_ip": str(local_ip),
        "network": str(network),
        "host_limit": HOST_LIMIT,
        "hosts_checked": len(results),
        "online_count": len(online),
        "offline_count": len(results) - len(online),
        "duration_seconds": elapsed,
        "hosts": results,
        "notes": [
            "Only the first 24 usable IPv4 addresses in the selected /24 were checked.",
            "A UDP no-response result does not establish whether the UDP port is open.",
            "A host may be online while not responding to ICMP.",
        ],
    }

    print()
    print(c("════════════════════ SCAN SUMMARY ════════════════════", MAGENTA + BOLD))
    print(f"{c('Network:', WHITE)}       {network}")
    print(f"{c('Hosts checked:', WHITE)}  {len(results)}")
    print(f"{c('Online:', GREEN)}         {len(online)}")
    print(f"{c('No evidence:', GRAY)}    {len(results) - len(online)}")
    print(f"{c('Duration:', WHITE)}       {elapsed}s")
    print(c("══════════════════════════════════════════════════════", MAGENTA + BOLD))
    print()
    print(c("JSON report is ready.", CYAN + BOLD))
    choice = input("Press Enter to skip saving, or 's' to save JSON: ").strip().lower()
    if choice == "s":
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        filename = f"deadping-report-{stamp}.json"
        with open(filename, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
        print(c(f"Saved: {os.path.abspath(filename)}", GREEN))
    else:
        print(c("Report not saved.", GRAY))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n" + c("Scan cancelled by user.", YELLOW))
        raise SystemExit(130)
