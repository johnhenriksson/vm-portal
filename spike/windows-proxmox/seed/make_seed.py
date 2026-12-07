"""SPIKE: a NoCloud seed ISO for one Windows test clone, as the cloudbase-init guest driver
would make it. Prompts for the Administrator password (never an argument: it would sit in
the shell history and in `ps`).

    python3 -I make_seed.py --name wintest01 --keys ~/.ssh/id_ed25519.pub --out /tmp/x/seed.iso
    python3 -I make_seed.py --name wintest02 --keys k.pub --out s.iso \\
        --ip 192.0.2.50/24 --gateway 192.0.2.1 --dns 192.0.2.1 [--mac BC:24:11:..|--iface Ethernet]

Without --ip: DHCP (no network-config file). The ISO holds the password in plain text:
delete it from your disk and from the Proxmox ISO storage after the test.
"""
import argparse
import getpass
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,13}[a-z0-9]$")      # NetBIOS: 15 characters at most
KEY_RE = re.compile(r"^(ssh-(ed25519|rsa)|ecdsa-sha2-nistp(256|384|521)) [A-Za-z0-9+/=]+( [^\r\n']*)?$")
MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")


def ps_quote(s: str) -> str:
    """A PowerShell single-quoted string: only ' is special (doubled)."""
    return "'" + s.replace("'", "''") + "'"


def user_data(password: str, keys: list[str]) -> str:
    # #ps1_sysnative: Cloudbase-Init runs it with the 64-bit PowerShell, once per instance id.
    return "\r\n".join([
        "#ps1_sysnative",
        "$ErrorActionPreference = 'Stop'",
        f"Set-LocalUser -Name Administrator -Password (ConvertTo-SecureString {ps_quote(password)} -AsPlainText -Force)",
        "$f = Join-Path $env:ProgramData 'ssh\\administrators_authorized_keys'",
        f"Set-Content -Path $f -Encoding ascii -Value @({', '.join(ps_quote(k) for k in keys)})",
        "icacls.exe $f /inheritance:r /grant '*S-1-5-32-544:F' /grant '*S-1-5-18:F' | Out-Null",
        "New-Item -ItemType Directory -Force 'C:\\ProgramData\\vm-portal' | Out-Null",
        "Set-Content 'C:\\ProgramData\\vm-portal\\firstboot.txt' ('user-data done ' + (Get-Date -Format o))",
        # Each Cloudbase-Init run (the specialize pass, the service; more than one on first
        # boot) copies the seed to C:\Windows\Temp\tmp* and tries to delete the copy when
        # done, but the files keep the CD's ReadOnly flag and the delete fails, leaving this
        # very script (with the password) on disk. Delete every copy: the data is loaded.
        "Get-ChildItem \"$env:windir\\Temp\" -Directory -Filter 'tmp*' | "
        "Where-Object { Test-Path (Join-Path $_.FullName 'user-data') } | "
        "ForEach-Object { Get-ChildItem $_.FullName -File -Force | ForEach-Object { $_.Attributes = 'Normal' }; "
        "Remove-Item $_.FullName -Recurse -Force }",
        # Cloudbase-Init runs this from C:\Windows\Temp\<guid>.ps1 and leaves it there
        # ($PSCommandPath didn't name it). Delete every user-data script there.
        "Add-Content 'C:\\ProgramData\\vm-portal\\firstboot.txt' \"PSCommandPath=[$PSCommandPath]\"",
        "Get-ChildItem \"$env:windir\\Temp\" -Filter '*.ps1' -File -Force | "
        "Where-Object { (Get-Content -LiteralPath $_.FullName -TotalCount 1) -eq '#ps1_sysnative' } | "
        "Remove-Item -Force",
        "",
    ])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--keys", required=True, type=Path, help="file with OpenSSH public keys")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--ip", help="static address with prefix, e.g. 192.0.2.50/24")
    ap.add_argument("--gateway")
    ap.add_argument("--dns", action="append", default=[])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--iface", default="Ethernet", help="network-config key = Windows adapter name (default Ethernet)")
    g.add_argument("--mac", help="match the adapter by MAC instead (from the VM's Hardware tab)")
    ap.add_argument("--label", default="CIDATA", choices=["CIDATA", "cidata"],
                    help="volume label (the portal's Linux seeds use CIDATA)")
    a = ap.parse_args()

    if not NAME_RE.match(a.name):
        sys.exit("name: 3-15 characters, lowercase letters, digits and '-'")
    keys = [k.strip() for k in a.keys.read_text().splitlines() if k.strip() and not k.startswith("#")]
    if not keys or not all(KEY_RE.match(k) for k in keys):
        sys.exit(f"{a.keys}: no keys, or a line that isn't an OpenSSH public key")
    if a.mac and not MAC_RE.match(a.mac):
        sys.exit("--mac: like BC:24:11:AA:BB:CC")

    pw = getpass.getpass("Administrator password: ")
    if pw != getpass.getpass("Again: "):
        sys.exit("The passwords don't match")
    if len(pw) < 12 or any(ord(c) < 32 for c in pw):
        sys.exit("Use at least 12 characters, no control characters (Windows also wants 3 of: upper, lower, digit, symbol)")

    files = {
        # JSON is YAML: no quoting surprises.
        "meta-data": json.dumps({"instance-id": f"{a.name}-{uuid.uuid4().hex[:8]}", "local-hostname": a.name}),
        "user-data": user_data(pw, keys),
    }
    if a.ip:
        iface = ipaddress.ip_interface(a.ip)
        if not a.gateway:
            sys.exit("--gateway is needed with --ip")
        eth = {"addresses": [str(iface)], "gateway4": str(ipaddress.ip_address(a.gateway)),
               "nameservers": {"addresses": [str(ipaddress.ip_address(d)) for d in (a.dns or [a.gateway])]}}
        if a.mac:
            key, eth = "nic0", {"match": {"macaddress": a.mac.lower()}, **eth}
        else:
            key = a.iface
        files["network-config"] = json.dumps({"version": 2, "ethernets": {key: eth}}, indent=2)

    tool = shutil.which("xorriso")
    cmd = [tool, "-as", "mkisofs"] if tool else [shutil.which("genisoimage") or shutil.which("mkisofs") or "mkisofs"]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    old = os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for n, text in files.items():
                Path(tmp, n).write_text(text, newline="")
            subprocess.run([*cmd, "-quiet", "-output", str(a.out.resolve()), "-volid", a.label, "-joliet", "-rock",
                            *sorted(files)], cwd=tmp, check=True)
    finally:
        os.umask(old)
    print(f"Wrote {a.out} ({', '.join(sorted(files))}); it holds the password: delete it after the test.")
    if "network-config" in files:
        print(files["network-config"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
