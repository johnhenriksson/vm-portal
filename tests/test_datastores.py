"""Several datastores per backend: the backend's default datastore (vsphere_datastore,
proxmox_storage) plus more that users may put a VM on, and an optional "Automatic" choice."""
import json

import pytest

from app import backends, config, db, users
from app.backup import archive, collect, restore
from app.backup.archive import BackupError

from backup_helpers import vc

PASS = "correct horse battery staple"


def stored_config(bid: int) -> dict:
    return json.loads(db.one("SELECT config FROM backends WHERE id=?", (bid,))["config"])


def test_datastore_lists_are_split_and_checked():
    f = config.BackendFields(vsphere_datastores="DS 2, ssd-01 ,DS 2,", proxmox_storages=["ceph", "ceph", "nfs-1"])
    assert f.vsphere_datastores == ["DS 2", "ssd-01"]          # comma separated, trimmed, once each
    assert f.proxmox_storages == ["ceph", "nfs-1"]
    assert not f.vsphere_datastore_auto and not f.proxmox_storage_auto
    assert config.BackendFields().vsphere_datastores == [] == config.BackendFields().proxmox_storages
    for bad, match in [({"proxmox_storages": "local-lvm, ../etc"}, "not a storage name"),
                       ({"vsphere_datastores": ["DS\n2"]}, "control characters"),
                       ({"vsphere_datastores": ["x" * 256]}, "1 to 255"),
                       ({"vsphere_datastores": [3]}, "valid string"),
                       ({"proxmox_storages": [f"s{i}" for i in range(config.MAX_DATASTORES + 1)]}, "at most")]:
        with pytest.raises(ValueError, match=match):
            config.BackendFields(**bad)


def test_they_are_settings_of_their_own_backend_type_only():
    with pytest.raises(ValueError, match="Not settings of a Proxmox"):
        backends.validate("proxmox", {"vsphere_datastores": ["DS2"]})
    with pytest.raises(ValueError, match="Not settings of a VMware vSphere"):
        backends.validate("vsphere", {"proxmox_storage_auto": True})


def test_unused_settings_are_not_stored_so_backups_still_restore_on_older_portals():
    """An older portal refuses a backend setting it doesn't know: until someone uses the new
    ones, nothing stored (and so nothing in a backup) names them."""
    users.create("boss", "correct horse battery", "admin")
    bid = backends.create("Proxmox Oslo", "proxmox", {"proxmox_server": "pve.lab", "proxmox_storages": "",
                                                      "proxmox_storage_auto": False}, by="t")
    assert stored_config(bid) == {"proxmox_server": "pve.lab"}
    # A save of the whole placement form sends every field, the new ones at their defaults.
    backends.update(backends.get(bid), {"proxmox_node": "pve1", "proxmox_storages": "",
                                        "proxmox_storage_auto": False}, "t")
    assert stored_config(bid) == {"proxmox_server": "pve.lab", "proxmox_node": "pve1"}
    rows = json.loads(collect.full("boss")[0]["db/backends.json"])
    assert not any(k.startswith(("proxmox_storages", "proxmox_storage_auto", "vsphere_datastore"))
                   for r in rows for k in r["config"])

    changed = backends.update(backends.get(bid), {"proxmox_storages": "ceph, nfs-1", "proxmox_storage_auto": True},
                              "t")
    assert changed == ["proxmox_storage_auto", "proxmox_storages"]
    b = backends.get(bid)
    assert b.cfg.proxmox_storages == ["ceph", "nfs-1"] and b.cfg.proxmox_storage_auto
    # Once used, a setting stays stored when it goes back to its default.
    assert backends.update(b, {"proxmox_storages": "", "proxmox_storage_auto": False}, "t") == \
        ["proxmox_storage_auto", "proxmox_storages"]
    assert stored_config(bid)["proxmox_storages"] == [] and stored_config(bid)["proxmox_storage_auto"] is False


def test_the_environment_sets_them(monkeypatch):
    monkeypatch.setenv("VSPHERE_DATASTORES", "DS 2, DS 3")
    monkeypatch.setenv("VSPHERE_DATASTORE_AUTO", "true")
    config.get_settings.cache_clear()
    b = vc()
    assert b.cfg.vsphere_datastores == ["DS 2", "DS 3"] and b.cfg.vsphere_datastore_auto
    assert {"vsphere_datastores", "vsphere_datastore_auto"} <= b.locked


def test_full_backup_round_trip_keeps_them():
    users.create("boss", "correct horse battery", "admin")
    bid = backends.create("Proxmox Oslo", "proxmox", {"proxmox_server": "pve.lab", "proxmox_storages": "ceph",
                                                      "proxmox_storage_auto": True}, by="t")
    files, meta = collect.full("boss")
    db.execute("DELETE FROM backends WHERE id=?", (bid,))
    restore.apply_full_restore(restore.plan_full_restore(archive.read(archive.write("full", files, passphrase=PASS,
                                                                                    **meta), PASS)), by="boss")
    b = backends.get(bid)
    assert b.cfg.proxmox_storages == ["ceph"] and b.cfg.proxmox_storage_auto

    rows = json.loads(files["db/backends.json"])
    tampered = [{**r, "config": {**r["config"], "proxmox_storages": ["../../etc"]}} if r["id"] == bid else r
                for r in rows]
    data = archive.write("full", {**files, "db/backends.json": json.dumps(tampered).encode()}, passphrase=PASS,
                         **meta)
    with pytest.raises(BackupError, match="not a storage name"):
        restore.plan_full_restore(archive.read(data, PASS))
