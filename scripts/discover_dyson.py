#!/usr/bin/env python3
"""Scan a local subnet for Dyson devices listening on MQTT port 1883."""

from __future__ import annotations

import concurrent.futures
import ipaddress
import socket
import subprocess
import sys


def check_port_1883(ip: str, timeout: float = 0.4) -> str | None:
    try:
        with socket.create_connection((ip, 1883), timeout=timeout):
            return ip
    except OSError:
        return None


def scan_subnet(cidr: str = "192.168.1.0/24") -> list[str]:
    network = ipaddress.ip_network(cidr, strict=False)
    hosts = [str(ip) for ip in network.hosts()]
    found: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as executor:
        for result in executor.map(check_port_1883, hosts):
            if result:
                found.append(result)
    return sorted(found, key=lambda ip: ipaddress.ip_address(ip))


def browse_mdns(timeout: float = 3.0) -> str:
    """Query macOS Bonjour for _dyson_mqtt._tcp services."""
    try:
        proc = subprocess.run(
            ["dns-sd", "-B", "_dyson_mqtt._tcp", "local."],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return proc.stdout.strip()
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout
        if isinstance(out, bytes):
            return out.decode("utf-8", errors="replace").strip()
        return (out or "").strip()
    except FileNotFoundError:
        return ""


def resolve_mdns_instance(instance: str, timeout: float = 2.0) -> str:
    """Resolve a discovered _dyson_mqtt._tcp instance to its hostname and IP."""
    try:
        proc = subprocess.run(
            ["dns-sd", "-L", instance, "_dyson_mqtt._tcp", "local."],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        out = proc.stdout
    except subprocess.TimeoutExpired as exc:
        raw = exc.stdout
        out = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else (raw or "")
    except FileNotFoundError:
        return ""

    hostname = ""
    for line in out.splitlines():
        if "can be reached at" in line:
            part = line.split("can be reached at", 1)[1].strip()
            hostname = part.split(":")[0].rstrip(".")
            break
    if not hostname:
        return ""
    try:
        ip = socket.gethostbyname(hostname)
        return f"{hostname} -> {ip}"
    except OSError:
        return hostname


def main() -> None:
    cidr = sys.argv[1] if len(sys.argv) > 1 else "192.168.1.0/24"
    print("[1/2] Searching for Dyson devices via mDNS (_dyson_mqtt._tcp)...")
    mdns_out = browse_mdns()
    if mdns_out:
        print(mdns_out)
        for line in mdns_out.splitlines():
            if "_dyson_mqtt._tcp." in line and "Add" in line:
                instance = line.split("_dyson_mqtt._tcp.")[-1].strip()
                if instance:
                    resolved = resolve_mdns_instance(instance)
                    if resolved:
                        print(f"  => Resolved ({instance}): {resolved}")
    else:
        print("(No mDNS response received; falling back to TCP port 1883 scan)")

    print(f"\n[2/2] Scanning {cidr} for hosts with MQTT port 1883 open...")
    hosts = scan_subnet(cidr)
    if hosts:
        print("Found hosts with port 1883 open:")
        for ip in hosts:
            print(f"  - {ip}")
    else:
        print("No hosts with port 1883 open found. Ensure your machine and HJ10 are on the same Wi-Fi LAN.")


if __name__ == "__main__":
    main()
