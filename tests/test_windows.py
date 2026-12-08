"""Windows Server VMs: the cloudbase-init guest driver, the Windows image definition, and how
the create form and the Proxmox VE platform handle them (plans/windows.md has the spike)."""
import json
import re
from pathlib import Path

import pytest
import yaml
from test_proxmox import UPID, b, pve  # noqa: F401 - fixtures
from test_web import client, csrf, login

from app import backends, db, firstboot, guests, images, provision
from app.guests import cloudbaseinit
from app.guests.cloudbaseinit import CloudbaseInit, validate_admin_password
from app.platforms import proxmox

WIN_TEMPLATE = "windows-server-2025-20261207-1200"
PASSWORD = "Tr0ub4dor&'3x’"        # a quote and a smart quote: both end a PowerShell string
READ = "GET /nodes/pve1/qemu/{vmid}/agent/file-read?file="


def win_req(**kw) -> provision.VMRequest:
    return provision.VMRequest(**{"name": "win01", "template": WIN_TEMPLATE, "cpus": 2, "memory_mb": 4096,
                                  "disk_gb": 60, "ssh_keys": ["ssh-ed25519 AAAAkey3 x@y"], "guest": "cloudbase-init",
                                  "login_user": "Administrator", "features": (), "image_id": "windows-server-2025",
                                  "admin_password": PASSWORD, **kw})


@pytest.fixture
def win(pve):  # noqa: F811
    """A Windows template on the fake Proxmox VE, as the image definition builds it."""
    pve.api["GET /cluster/resources?type=vm"].append(
        {"type": "qemu", "vmid": 110, "node": "pve1", "name": WIN_TEMPLATE, "status": "stopped", "template": 1})
    pve.api["GET /nodes/pve1/qemu/110/config"] = {
        "description": "Built by vm-portal", "ostype": "win11", "machine": "q35", "bios": "ovmf",
        "efidisk0": "local-lvm:base-110-disk-1,efitype=4m,ms-cert=2023k,pre-enrolled-keys=1,size=4M",
        "scsi0": "local-lvm:base-110-disk-0,size=40G"}
    return pve


# --- the driver ---------------------------------------------------------------------------

def test_dhcp_metadata_has_no_network():
    md = yaml.safe_load(CloudbaseInit().metadata(win_req()))
    assert md["local-hostname"] == "win01" and md["instance-id"].startswith("win01-") and "network" not in md


def test_a_static_ip_names_the_adapter_by_mac():
    req = win_req(ip="10.9.0.10", ip_prefix=24, ip_gateway="10.9.0.1", ip_dns=("10.9.0.2",), mac="BC:24:11:AA:BB:CC")
    eth = yaml.safe_load(CloudbaseInit().metadata(req))["network"]["ethernets"]
    # Keyed by the adapter's name, Cloudbase-Init 1.1.9's NetworkConfigPlugin crashes.
    assert eth == {"nic0": {"match": {"macaddress": "bc:24:11:aa:bb:cc"}, "addresses": ["10.9.0.10/24"],
                            "gateway4": "10.9.0.1", "nameservers": {"addresses": ["10.9.0.2"]}}}
    with pytest.raises(ValueError, match="MAC"):
        CloudbaseInit().metadata(win_req(ip="10.9.0.10", ip_gateway="10.9.0.1"))


def test_user_data_sets_the_password_and_keys_and_reports_last():
    ud = CloudbaseInit().userdata(win_req())
    lines = ud.split("\r\n")
    assert lines[0] == "#ps1_sysnative" and "\n" not in ud.replace("\r\n", "")
    # Quotes are doubled, so the password can't end the string it's in.
    assert "'Tr0ub4dor&''3x’’'" in ud
    assert "'ssh-ed25519 AAAAkey3 x@y'" in ud and "'ssh-ed25519 AAAAkey1 a@b'" in ud      # default keys too
    assert "administrators_authorized_keys" in ud and "*S-1-5-32-544:F" in ud
    # The copies Cloudbase-Init leaves (the seed's files, this script) are deleted, then the
    # report is written: the portal takes the report as "the seed has been read".
    order = [next(i for i, line in enumerate(lines) if key in line)
             for key in ("Set-LocalUser", "-Filter 'tmp*'", "'#ps1_sysnative'", cloudbaseinit.REPORT_PATH)]
    assert order == sorted(order)


def test_no_password_no_vm():
    with pytest.raises(ValueError, match="Administrator password"):
        CloudbaseInit().userdata(win_req(admin_password=None))


def test_the_password_stays_out_of_the_requests_repr():
    assert PASSWORD not in repr(win_req()) and "admin_password" not in repr(win_req())


@pytest.mark.parametrize("pw, msg", [
    ("Short1!", "12 to 127"),
    ("alllowercaseletters", "three of"),
    ("MyAdministrator1!", "Administrator"),
    ("Good-passw0rd\x07", "control"),
])
def test_windows_password_rules(pw, msg):
    with pytest.raises(ValueError, match=msg):
        validate_admin_password(pw, pw)
    with pytest.raises(ValueError, match="match"):
        validate_admin_password("Good-passw0rd", "Good-passw0rD")
    assert validate_admin_password("Good-passw0rd", "Good-passw0rd") == "Good-passw0rd"


def test_first_boot_reads_the_scripts_report():
    files: dict[str, str] = {}
    driver = CloudbaseInit()
    assert driver.first_boot(files.get) is None
    files[cloudbaseinit.REPORT_PATH] = '﻿{"v":1,"errors":[],"log":""}'          # PowerShell may add a BOM
    assert driver.first_boot(files.get) == firstboot.Result(ok=True)
    files[cloudbaseinit.REPORT_PATH] = json.dumps({"v": 1, "errors": ["Setting the Administrator password failed: x"],
                                                   "log": ""})
    files[cloudbaseinit.CBI_LOG] = "".join(f"line {i}\n" for i in range(50))
    r = driver.first_boot(files.get)
    assert not r.ok and "password failed" in r.errors[0] and r.log.splitlines()[-1] == "line 49"


# --- the image definition -------------------------------------------------------------------

def test_the_windows_image_definition():
    img = images.get("windows-server-2025")
    assert img and img.usable and img.manifest.guest == "cloudbase-init"
    assert images.login_user(img) == "Administrator"
    cfg = images.config(img)
    assert cfg.params["secure_boot"] == "true" and cfg.params["product_key"] == ""
    root = Path(img.path)
    for f in ("windows.pkr.hcl", "proxmox.pkr.hcl", "files/autounattend.pkrtpl.xml", "scripts/sysprep.ps1"):
        assert (root / f).is_file()
    # Never anyone's media, keys or drivers in the definition.
    assert not [p for p in root.rglob("*") if p.suffix.lower() in (".iso", ".msi", ".exe", ".cab", ".wim")]


def manifest(**kw) -> dict:
    return {"name": "W", "os": {"family": "windows", "distro": "windows"}, "guest": "cloudbase-init",
            "template_prefix": "w-2025", "platforms": ["proxmox"], **kw}


@pytest.mark.parametrize("change, msg", [
    ({"guest": "cloud-init"}, "cloudbase-init"),
    ({"os": {"family": "linux", "distro": "debian"}}, "cloudbase-init"),
    ({"platforms": ["vsphere", "proxmox"]}, "vsphere"),
    ({"login_user": "admin"}, "Administrator"),
])
def test_windows_manifests_are_checked(change, msg):
    images.Manifest.model_validate(manifest())
    with pytest.raises(ValueError, match=msg):
        images.Manifest.model_validate(manifest(**change))


# --- Proxmox VE -----------------------------------------------------------------------------

class Log:
    text = ""

    def step(self, t):
        self.text += t + "\n"

    def write(self, t):
        self.text += t


def test_vsphere_is_refused_and_proxmox_gives_a_mac(b):  # noqa: F811
    vc = backends.all_backends()[0]
    assert vc.platform.NAME == "vsphere"
    with pytest.raises(ValueError, match="can't be used"):
        provision.prepared(win_req(backend_id=vc.id), vc)
    mac = provision.prepared(win_req(backend_id=b.id), b).mac
    assert re.fullmatch(r"BC:24:11(:[0-9A-F]{2}){3}", mac)
    assert provision.prepared(provision.VMRequest(name="l", template="t", cpus=1, memory_mb=1024, disk_gb=10), b).mac \
        is None                                                       # Linux VMs keep a random one


async def test_a_windows_clone_keeps_its_templates_hardware_and_no_password_on_disk(b, win, data_dir):  # noqa: F811
    req = provision.prepared(win_req(backend_id=b.id, ip="10.9.0.10"), b)
    d = data_dir / "vms" / "win01"
    d.mkdir(parents=True)
    extra = await proxmox.before_create(b, req, d, Log())
    assert extra["os_type"] == "win11" and extra["machine"] == "q35" and extra["secure_boot"] is True
    assert extra["mac_address"] == req.mac and extra["bios"] == "ovmf" and extra["disk_gb"] == 60
    assert extra["userdata"] == "" and req.mac.lower() in extra["metadata"]
    upload = next(body for m, p, body in win.seen if (m, p) == ("POST", "/nodes/pve1/storage/local/upload"))
    assert b"#ps1_sysnative" in upload and b"Tr0ub4dor" in upload        # on the seed, and only there
    values = {**provision.tfvars(req, b), **extra}
    assert "Tr0ub4dor" not in json.dumps(values)                        # what goes into terraform.tfvars.json


def test_hardware_from_odd_template_configs():
    assert proxmox.template_hardware({}) == {"os_type": "l26"}
    assert proxmox.template_hardware({"ostype": "win11; rm", "machine": "q35,viommu=virtio\n"}) == {"os_type": "l26"}
    assert proxmox.template_hardware({"machine": "pc-q35-9.2+pve1"})["machine"] == "pc-q35-9.2+pve1"
    assert "secure_boot" not in proxmox.template_hardware({"efidisk0": "x,pre-enrolled-keys=0"})


def windows_vm(b, data_dir):  # noqa: F811
    d = data_dir / "vms" / "web-01"
    d.mkdir(parents=True)
    (d / "terraform.tfvars.json").write_text(json.dumps({"metadata": "instance-id: web-01-1\n", "userdata": ""}))
    db.execute("INSERT INTO vms (name, status, template, cpus, memory_mb, disk_gb, ip_mode, created_at, backend_id,"
               " seed_pending, image_id) VALUES ('web-01', 'ready', ?, 1, 1024, 10, 'dhcp', ?, ?, 1,"
               " 'windows-server-2025')", (WIN_TEMPLATE, db.now(), b.id))


def test_the_seed_keeps_the_password_until_the_guest_has_read_it(b, pve, data_dir):  # noqa: F811
    windows_vm(b, data_dir)
    # The agent answers early on Windows, before Cloudbase-Init has run the user data.
    assert not proxmox.clean_seed(b, "web-01", "101", wait=0)
    assert not [p for m, p in pve.calls() if m == "POST" and p.endswith("/upload")]
    pve.api[READ.format(vmid=101) + cloudbaseinit.REPORT_PATH] = {"content": '{"v":1,"errors":[],"log":""}'}
    assert proxmox.clean_seed(b, "web-01", "101", wait=0)
    upload = next(body for m, p, body in pve.seen if (m, p) == ("POST", "/nodes/pve1/storage/local/upload"))
    assert b"instance-id: web-01-1" in upload and b"cloud-config" not in upload    # empty user data
    assert db.active_vm("web-01")["seed_pending"] == 0


def test_first_boot_of_a_windows_vm(b, pve, data_dir):  # noqa: F811
    windows_vm(b, data_dir)
    assert proxmox.first_boot(b, "web-01", "101") is None
    pve.api[READ.format(vmid=101) + cloudbaseinit.REPORT_PATH] = {
        "content": json.dumps({"v": 1, "errors": ["Writing the SSH keys failed: denied"], "log": ""})}
    r = proxmox.first_boot(b, "web-01", "101")
    assert not r.ok and r.errors == ["Writing the SSH keys failed: denied"]


# --- the create form ------------------------------------------------------------------------

def post_create(c, b, **kw):  # noqa: F811
    return c.post("/vms", follow_redirects=False, data={"name": "win01", "template": WIN_TEMPLATE, "cpus": 2, "memory_mb": 4096,
                                "disk_gb": 60, "backend_id": b.id, "csrf_token": csrf(c, f"/vms/new?backend={b.id}"),
                                **kw})


def test_the_form_asks_windows_vms_for_an_administrator_password(b, win, monkeypatch):  # noqa: F811
    created = []
    monkeypatch.setattr(provision, "create", lambda req, owner_id=None: created.append(req) or 1)
    monkeypatch.setattr(proxmox, "name_exists", lambda b, name: False)
    with client() as c:
        login(c)
        page = c.get(f"/vms/new?backend={b.id}").text
        assert WIN_TEMPLATE in page and 'data-admin-password="yes"' in page and 'data-max-name="15"' in page
        r = post_create(c, b, admin_password="weakweakweakweak", admin_password_confirm="weakweakweakweak")
        assert r.status_code == 400 and "three of" in r.text and "weakweakweakweak" not in r.text
        r = post_create(c, b, name="a-very-long-name1", admin_password=PASSWORD, admin_password_confirm=PASSWORD)
        assert r.status_code == 400 and "15 characters" in r.text and "Tr0ub4dor" not in r.text
        r = post_create(c, b, console_password="Good-passw0rd", console_password_confirm="Good-passw0rd",
                        admin_password=PASSWORD, admin_password_confirm=PASSWORD)
        assert r.status_code == 400 and "console password" in r.text
        assert not created
        r = post_create(c, b, admin_password=PASSWORD, admin_password_confirm=PASSWORD)
        assert r.status_code == 303, r.text
    req = created[0]
    assert req.guest == "cloudbase-init" and req.admin_password == PASSWORD and req.login_user == "Administrator"
    assert PASSWORD not in json.dumps([dict(a) for a in db.query("SELECT * FROM audit")])
