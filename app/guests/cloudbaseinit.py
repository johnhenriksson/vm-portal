"""Cloudbase-Init for Windows Server templates (images/windows-server-2025/).

Cloudbase-Init reads the same NoCloud seed the Linux templates get on Proxmox VE: meta-data
(instance id, host name), network-config and user-data. The user data here is a PowerShell
script (#ps1_sysnative) that Cloudbase-Init runs once per instance id: it sets the
Administrator password, writes the OpenSSH keys and reports the outcome.

What the spike on Proxmox VE 9.3.1 with Cloudbase-Init 1.1.9 showed (plans/windows.md):
- A static IP needs the adapter's MAC in network-config. Keyed by name, Cloudbase-Init's
  NetworkConfigPlugin crashes and the VM stays on DHCP. So the platform gives the VM a MAC
  before the first boot (VMRequest.mac).
- Cloudbase-Init leaves the seed's files (copied from the CD with their ReadOnly flag, so its
  own delete fails) and the user-data script in C:\\Windows\\Temp. With the password in them,
  the script deletes them itself.
- The guest agent answers long before the user data has run, so "the agent answers" doesn't
  mean the seed has been read. The report file does: it is written last (seed_used_path).

Windows takes no password hash, so the password reaches the guest in plain text. The portal
never stores it: it is in the request only, and on Proxmox only on the seed ISO, which is
replaced by a clean copy once the report is there.

vSphere isn't supported yet: Cloudbase-Init's guestinfo service and blanking guestinfo.userdata
after the first boot still need their own spike.
"""
import re
import uuid

import yaml

from ..config import get_settings

ADMIN = "Administrator"
# Written by the user-data script when it is done, after it has removed the copies with the
# password: the portal reads it through the guest agent.
REPORT_PATH = r"C:\ProgramData\vm-portal\firstboot.json"
CBI_LOG = r"C:\Program Files\Cloudbase Solutions\Cloudbase-Init\log\cloudbase-init.log"
MIN_PASSWORD = 12
MAX_PASSWORD = 127          # Windows' own limit for a local account
NETBIOS_MAX = 15

_CLASSES = (re.compile(r"[A-Z]"), re.compile(r"[a-z]"), re.compile(r"[0-9]"), re.compile(r"[^A-Za-z0-9]"))


def ps_quote(s: str) -> str:
    """A PowerShell single-quoted string: nothing in it is special except ' (doubled). Smart
    quotes count as quotes in PowerShell too, so they're doubled the same way."""
    return "'" + re.sub(r"(['\u2018\u2019\u201a\u201b])", r"\1\1", s) + "'"


def validate_admin_password(password: str, confirm: str) -> str:
    """Windows' default complexity rules, checked before the VM is made: a rejected password
    would only show up as a failed first boot, with no way in."""
    if password != confirm:
        raise ValueError("The Administrator passwords don't match")
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise ValueError(f"The Administrator password needs {MIN_PASSWORD} to {MAX_PASSWORD} characters")
    if any(not c.isprintable() for c in password):
        raise ValueError("The Administrator password can't contain control characters")
    if sum(bool(r.search(password)) for r in _CLASSES) < 3:
        raise ValueError("The Administrator password needs three of: upper-case letters, lower-case letters, "
                         "digits and symbols (Windows' rule)")
    if ADMIN.lower() in password.lower():
        raise ValueError("The Administrator password can't contain the word Administrator (Windows' rule)")
    return password


class CloudbaseInit:
    name = "cloudbase-init"
    label = "Cloudbase-Init (Windows)"
    supports_static_ip = True
    supports_console_password = False   # Windows logs in with the Administrator password
    supports_compose = False
    needs_admin_password = True
    needs_mac = True                    # network-config matches the adapter by MAC
    max_name = NETBIOS_MAX
    platforms = ("proxmox",)
    login_user = ADMIN
    seed_used_path = REPORT_PATH

    def tfvars(self, req) -> dict[str, str]:
        return {"metadata": self.metadata(req), "userdata": self.userdata(req)}

    def metadata(self, req) -> str:
        md: dict = {
            "instance-id": f"{req.name}-{uuid.uuid4().hex[:8]}",
            "local-hostname": req.name,     # SetHostName, in sysprep's specialize pass
        }
        if req.ip:
            if not req.ip_gateway:
                raise ValueError("A static IP needs the backend's gateway")
            if not req.mac:
                raise ValueError("A static IP on Windows needs the VM's MAC address")
            dns = [x for x in req.ip_dns if x] or [req.ip_gateway]
            md["network"] = {"version": 2, "ethernets": {"nic0": {
                "match": {"macaddress": req.mac.lower()},
                "addresses": [f"{req.ip}/{req.ip_prefix}"],
                "gateway4": req.ip_gateway,
                "nameservers": {"addresses": dns},
            }}}
        return yaml.safe_dump(md, sort_keys=False)

    def userdata(self, req) -> str:
        if not req.admin_password:
            raise ValueError("Set the Administrator password")
        s = get_settings()
        keys = list(dict.fromkeys([*s.default_ssh_keys, *req.ssh_keys]))
        if not keys:
            raise ValueError("Add at least one SSH key")
        report_dir = REPORT_PATH.rsplit("\\", 1)[0]
        lines = [
            # Cloudbase-Init runs it with the 64-bit PowerShell, once per instance id.
            "#ps1_sysnative",
            "$ErrorActionPreference = 'Stop'",
            "$errors = @()",
            "try {",
            f"    Set-LocalUser -Name {ps_quote(ADMIN)} -Password "
            f"(ConvertTo-SecureString {ps_quote(req.admin_password)} -AsPlainText -Force)",
            "} catch { $errors += 'Setting the Administrator password failed: ' + $_.Exception.Message }",
            "try {",
            "    $f = Join-Path $env:ProgramData 'ssh\\administrators_authorized_keys'",
            f"    Set-Content -Path $f -Encoding ascii -Value @({', '.join(ps_quote(k) for k in keys)})",
            # OpenSSH ignores the file unless only Administrators and SYSTEM may write it.
            "    icacls.exe $f /inheritance:r /grant '*S-1-5-32-544:F' /grant '*S-1-5-18:F' | Out-Null",
            "    if ($LASTEXITCODE -ne 0) { throw \"icacls exited with $LASTEXITCODE\" }",
            "} catch { $errors += 'Writing the SSH keys failed: ' + $_.Exception.Message }",
            "$ErrorActionPreference = 'Continue'",
            # Each Cloudbase-Init run (sysprep's specialize pass, then the service; more than
            # one on the first boot) copies the seed to C:\Windows\Temp\tmp*, and its delete
            # fails on the CD's ReadOnly flag. This script stays there too, as <guid>.ps1.
            "Get-ChildItem \"$env:windir\\Temp\" -Directory -Filter 'tmp*' -Force | "
            "Where-Object { Test-Path (Join-Path $_.FullName 'user-data') } | ForEach-Object {",
            "    Get-ChildItem $_.FullName -File -Force | ForEach-Object { $_.Attributes = 'Normal' }",
            "    Remove-Item $_.FullName -Recurse -Force",
            "}",
            "Get-ChildItem \"$env:windir\\Temp\" -Filter '*.ps1' -File -Force | "
            "Where-Object { (Get-Content -LiteralPath $_.FullName -TotalCount 1) -eq '#ps1_sysnative' } | "
            "Remove-Item -Force",
            # Last: the portal takes the report as "the seed has been read" and then removes the
            # password from it. Only Administrators and SYSTEM may write there.
            f"New-Item -ItemType Directory -Force {ps_quote(report_dir)} | Out-Null",
            f"icacls.exe {ps_quote(report_dir)} /inheritance:r /grant '*S-1-5-32-544:(OI)(CI)F' "
            "/grant '*S-1-5-18:(OI)(CI)F' | Out-Null",
            "$report = @{ v = 1; errors = @($errors); log = '' } | ConvertTo-Json -Compress",
            f"Set-Content -Path {ps_quote(REPORT_PATH)} -Encoding ascii -Value $report",
            "",
        ]
        return "\r\n".join(lines)

    def clean_userdata(self) -> str:
        """What the seed keeps after the first boot: nothing to run (and with the same instance
        id Cloudbase-Init doesn't run user data again anyway)."""
        return ""

    def first_boot(self, read):
        """The user-data script's report (firstboot.Result), or None while there is none.
        read(path) returns a file in the guest, or None."""
        from .. import firstboot
        text = read(REPORT_PATH)
        if text is None:
            return None
        r = firstboot.parse_report(text.lstrip("\ufeff"))
        if not r.ok:
            r.log = firstboot.tail(read(CBI_LOG) or "")
        return r
