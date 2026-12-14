"""A backend that can't be reached doesn't slow every page: it's skipped for a while, its
VMs are shown from the portal's records, and it's back as soon as its host answers."""
import asyncio
import socket
import ssl
import time

from app import backends, health
from app.platforms import vsphere

from backup_helpers import make_vm
from tests.test_web import client, login


def vc():
    return next(b for b in backends.all_backends() if b.type == "vsphere")


def test_only_network_errors_count():
    b = vc()
    assert not health.failed(b, RuntimeError("Permission check failed"))
    assert not health.failed(b, ssl.SSLCertVerificationError("certificate verify failed"))
    assert health.blocked(b) is None
    assert health.failed(b, ConnectionRefusedError(111, "Connection refused"))
    assert "vc.example" not in health.blocked(b) and "Connection refused" in health.blocked(b)


def test_back_off_doubles_up_to_five_minutes_and_success_clears_it():
    b = vc()
    waits = []
    for _ in range(6):
        health.failed(b, TimeoutError())
        waits.append(round(health.offline(b).retry_at - time.monotonic()))
    assert waits == [30, 60, 120, 240, 300, 300]
    assert "timed out" in health.blocked(b)
    health.succeeded(b)
    assert health.offline(b) is None and health.blocked(b) is None


def test_after_the_wait_pages_try_again():
    b = vc()
    health.failed(b, OSError(113, "No route to host"))
    health.offline(b).retry_at = time.monotonic() - 1
    assert health.blocked(b) is None              # one call goes through; it decides
    assert health.offline(b) is not None          # still shown as offline until it answers


def test_the_probe_brings_it_back_when_the_host_answers(monkeypatch):
    b = vc()
    with socket.socket() as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen()
        port = srv.getsockname()[1]
        monkeypatch.setattr(vsphere, "address", lambda b: ("127.0.0.1", port))
        health.failed(b, OSError(113, "No route to host"))
        asyncio.run(health.probe_offline())
        assert health.offline(b) is None
    health.failed(b, OSError(113, "No route to host"))
    asyncio.run(health.probe_offline())           # closed now: stays offline
    assert health.offline(b) is not None


def test_an_unreachable_backend_is_asked_once_and_its_vms_shown_greyed(monkeypatch):
    make_vm()
    calls = []

    def unreachable(b, fresh=False):
        calls.append(1)
        raise OSError(113, "No route to host")
    monkeypatch.setattr(vsphere, "vms_by_name", unreachable)
    monkeypatch.setattr(vsphere, "templates", lambda b: [])
    with client() as c:
        login(c, "alice", "correct horse battery")
        for _ in range(3):
            page = c.get("/partials/vms").text
        assert len(calls) == 1                    # then skipped, not waited for
        assert 'class="offline"' in page and "Offline" in page
        assert "is unreachable since" in page and "No route to host" in page
        assert "Copy SSH command" not in page
        detail = c.get("/vms/web-01").text
        assert "can't be reached" in detail and "Not found in" not in detail
        assert "Power on" not in detail and "Reboot" not in detail


def test_create_vm_prefers_a_reachable_backend_and_marks_the_other(monkeypatch):
    from app.main import chosen_backend
    from app import users
    b = vc()
    pve = backends.get(backends.create("PVE", "proxmox", {
        "proxmox_server": "192.0.2.10", "proxmox_token_id": "a@pve!b", "proxmox_token_secret": "s",
        "proxmox_node": "pve1", "proxmox_storage": "local-lvm", "proxmox_iso_storage": "local",
        "proxmox_bridge": "vmbr0"}, by="test"))
    admin = users.by_name("admin")
    assert chosen_backend(admin, "").id == b.id
    health.failed(b, TimeoutError())
    assert chosen_backend(admin, "").id == pve.id
    monkeypatch.setattr(vsphere, "templates", lambda b: [])
    with client() as c:
        login(c)
        page = c.get(f"/vms/new?backend={pve.id}").text
        assert f'value="{b.id}" disabled' in page and "unreachable" in page


def test_changing_a_backend_forgets_that_it_was_offline():
    pve = backends.get(backends.create("PVE", "proxmox", {
        "proxmox_server": "192.0.2.10", "proxmox_token_id": "a@pve!b", "proxmox_token_secret": "s",
        "proxmox_node": "pve1", "proxmox_storage": "local-lvm", "proxmox_iso_storage": "local",
        "proxmox_bridge": "vmbr0"}, by="test"))
    health.failed(pve, TimeoutError())
    backends.update(pve, {"proxmox_server": "192.0.2.11", "proxmox_token_secret": "s2"}, by="test")
    assert health.offline(pve) is None
