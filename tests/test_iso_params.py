"""ISO parameters (e.g. the virtio-win drivers): an ISO on the backend the build runs on,
chosen per backend like the installer, never one guessed value for all of them."""
import pytest
from pydantic import ValidationError

from app import backends, images, packer
from app.platforms import proxmox, vsphere

from backup_helpers import vc
from tests.test_images import BASE, make_custom
from tests.test_web import client, csrf, login

DRIVERS = {"name": "drivers", "label": "Driver ISO", "type": "iso", "match": "virtio-win*.iso"}


@pytest.fixture
def img(data_dir):
    make_custom(data_dir, platforms=["vsphere", "proxmox"],
                parameters=[DRIVERS, {"name": "lang", "label": "Language", "default": "en", "pattern": "^[a-z]{2}$"}])
    return images.get("acme-1")


@pytest.fixture
def pve():
    return backends.get(backends.create("PVE", "proxmox", {
        "proxmox_server": "192.0.2.10", "proxmox_token_id": "a@pve!b", "proxmox_token_secret": "s",
        "proxmox_node": "pve1", "proxmox_storage": "local-lvm", "proxmox_iso_storage": "local",
        "proxmox_bridge": "vmbr0"}, by="test"))


@pytest.mark.parametrize("bad", [
    {**DRIVERS, "default": "local:iso/virtio-win.iso"},             # paths differ per backend
    {"name": "x", "label": "x"},                                     # a text parameter needs a pattern
    {"name": "x", "label": "x", "pattern": "^a$", "match": "*.iso"},  # match is for ISOs
])
def test_manifest_rules(bad):
    with pytest.raises(ValidationError):
        images.Manifest.model_validate({**BASE, "parameters": [bad]})


def test_each_backend_has_its_own_value(img, pve):
    cfg = images.validate_config(img, {"param_isos": {"drivers": {
        str(vc().id): "[ds1] ISO/virtio-win-0.1.302.iso", str(pve.id): "local:iso/virtio-win-0.1.302.iso"}}})
    drivers = img.manifest.parameters[0]
    assert images.param_value(cfg, drivers, vc()) == "[ds1] ISO/virtio-win-0.1.302.iso"
    assert images.param_value(cfg, drivers, pve) == "local:iso/virtio-win-0.1.302.iso"
    env = packer.packer_env(img, cfg, "acme-1-x", vc())
    assert env["PKR_VAR_drivers"] == "[ds1] ISO/virtio-win-0.1.302.iso" and env["PKR_VAR_lang"] == "en"
    with pytest.raises(ValueError):
        images.validate_config(img, {"param_isos": {"drivers": {str(pve.id): "local:iso/a.iso\nx"}}})
    assert "evil" not in images.validate_config(img, {"param_isos": {"evil": {"1": "a.iso"}}}).param_isos


def test_an_old_single_value_is_the_fallback(img, pve):
    """Before ISO parameters, a value was one text for every backend: keep using it where a
    backend has none of its own."""
    cfg = images.validate_config(img, {"params": {"drivers": "local:iso/virtio-win.iso"},
                                       "param_isos": {"drivers": {str(vc().id): "[ds1] ISO/v.iso"}}})
    drivers = img.manifest.parameters[0]
    assert images.param_value(cfg, drivers, pve) == "local:iso/virtio-win.iso"
    assert images.param_value(cfg, drivers, vc()) == "[ds1] ISO/v.iso"


def test_preflight_asks_for_it_per_backend(img, pve):
    cfg = images.validate_config(img, {"isos": {str(vc().id): "[ds1] ISO/os.iso", str(pve.id): "local:iso/os.iso"},
                                       "param_isos": {"drivers": {str(vc().id): "[ds1] ISO/v.iso"}}})
    assert not any("Driver ISO" in p for p in packer.preflight(img, cfg, vc()))
    assert "Choose the Driver ISO for PVE in the image's settings" in packer.preflight(img, cfg, pve)


def test_build_log_warns_about_an_iso_the_backend_does_not_list(img, monkeypatch):
    cfg = images.validate_config(img, {"isos": {str(vc().id): "[ds1] ISO/os.iso"},
                                       "param_isos": {"drivers": {str(vc().id): "[ds1] ISO/virtio-win.iso"}}})
    monkeypatch.setattr(vsphere, "list_isos", lambda b: ["[ds1] ISO/os.iso"])
    written = []
    log = type("Log", (), {"write": lambda self, s: written.append(s)})()
    packer.check_isos(img, cfg, vc(), log)
    assert "Driver ISO [ds1] ISO/virtio-win.iso" in written[0] and "os.iso" not in written[0]
    monkeypatch.setattr(vsphere, "list_isos", lambda b: ["[ds1] ISO/os.iso", "[ds1] ISO/virtio-win.iso"])
    written.clear()
    packer.check_isos(img, cfg, vc(), log)
    assert written == []


def test_picker_and_saving_per_backend(img, pve, monkeypatch):
    monkeypatch.setattr(proxmox, "list_isos", lambda b: [
        "local:iso/virtio-win-0.1.285.iso", "local:iso/virtio-win-0.1.302.iso", "local:iso/os.iso"])
    with client() as c:
        login(c)
        r = c.get(f"/images/defs/acme-1/isos?backend={pve.id}&param=drivers")
        assert "Driver ISO on PVE" in r.text and f'name="param_drivers_{pve.id}"' in r.text
        assert '<option value="local:iso/virtio-win-0.1.302.iso" selected>' in r.text     # the newest
        assert c.get(f"/images/defs/acme-1/isos?backend={pve.id}&param=lang").status_code == 404
        page = c.get("/images/defs/acme-1").text
        assert "param=drivers" in page and 'name="param_lang"' in page
        r = c.post("/images/defs/acme-1/settings", data={
            "csrf_token": csrf(c, "/images/defs/acme-1"), "enabled": "on", "cpus": 2, "memory_mb": 2048,
            "disk_mb": 25600, "keep": 3, "param_lang": "sv",
            f"param_drivers_{pve.id}": "local:iso/virtio-win-0.1.302.iso"})
        assert r.status_code == 200, r.text
    cfg = images.config(img)
    assert cfg.param_isos == {"drivers": {str(pve.id): "local:iso/virtio-win-0.1.302.iso"}}
    assert cfg.params["lang"] == "sv"
