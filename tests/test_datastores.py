"""Several datastores per backend: the backend's default datastore (vsphere_datastore,
proxmox_storage) plus more that users may put a VM on, and an optional "Automatic" choice."""
import json
import re
from types import SimpleNamespace

import pytest

from app import backends, config, datastores, db, packer, provision, routes_backends, users
from app.backup import archive, collect, restore
from app.backup.archive import BackupError
from app.platforms import proxmox, vsphere
from app.platforms.base import Datastore

from backup_helpers import vc
from test_proxmox import b as pve_backend, pve  # noqa: F401 - the fake Proxmox API
from test_web import add_backend, client, csrf, login, no_env_backend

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


# --- the backend's settings page (step 2) ---------------------------------------------------


VC_INV = {"about": "vCenter 9", "datacenters": [{"name": "DC", "folders": [], "clusters": [
    {"name": "C", "networks": ["N"], "datastores": [
        {"name": "vsan", "type": "vsan", "free_gb": 600, "capacity_gb": 1000, "allocate": True},
        {"name": "nfs, old", "type": "NFS", "free_gb": 10, "capacity_gb": 100, "allocate": True},
        {"name": "ssd-01", "type": "VMFS", "free_gb": 900, "capacity_gb": 1000, "allocate": False}]}]}]}


@pytest.fixture
def vc_ui(monkeypatch):
    monkeypatch.setattr(vsphere, "inventory", lambda **kw: VC_INV)
    no_env_backend(monkeypatch)
    with client() as c:
        login(c)
        bid = add_backend(c)
        token = csrf(c, f"/settings/backends/{bid}")
        base = {"csrf_token": token, "name": "Lab vCenter", "enabled": "on", "vsphere_server": "vc.lab",
                "vsphere_user": "u", "vsphere_password": "pw", "vsphere_datacenter": "DC", "vsphere_cluster": "C",
                "vsphere_datastore": "vsan", "vsphere_network": "N"}
        yield c, bid, base


def test_settings_list_the_clusters_datastores_with_their_space(vc_ui):
    c, bid, base = vc_ui
    r = c.post(f"/settings/backends/{bid}/placement", data=base)
    assert r.status_code == 200
    html = r.text
    assert 'name="_shown" value="vsphere_datastores"' in html and 'name="_shown" value="vsphere_datastore_auto"' in html
    assert re.search(r'value="vsan" checked\s+disabled', html)          # the default: always, not a choice
    assert "600 GB free of 1,000 GB" in html and "10 GB free of 100 GB, nearly full" in html
    assert 'style="width: 90%"' in html                                  # nfs, old: 90 % used
    assert "may not create disks here" in html                           # ssd-01
    r = c.post(f"/settings/backends/{bid}/placement", data={**base, "_shown": "vsphere_datastores",
                                                             "vsphere_datastores": ["ssd-01", "gone"]})
    assert "Not found in cluster C" in r.text and "Datastore &gt; Allocate space" in r.text


def test_saving_ticked_datastores(vc_ui):
    c, bid, base = vc_ui
    shown = {"_shown": ["vsphere_datastores", "vsphere_datastore_auto"]}
    r = c.post(f"/settings/backends/{bid}", data={**base, **shown, "vsphere_datastores": ["nfs, old", "ssd-01"],
                                                  "vsphere_datastore_auto": "on"})
    assert r.status_code == 200, r.text
    cfg = backends.get(bid).cfg
    assert cfg.vsphere_datastores == ["nfs, old", "ssd-01"] and cfg.vsphere_datastore_auto   # a comma is fine here
    # A form sent before the placement section loaded changes neither.
    c.post(f"/settings/backends/{bid}", data=base)
    cfg = backends.get(bid).cfg
    assert cfg.vsphere_datastores == ["nfs, old", "ssd-01"] and cfg.vsphere_datastore_auto
    # Nothing ticked: none.
    c.post(f"/settings/backends/{bid}", data={**base, **shown})
    cfg = backends.get(bid).cfg
    assert cfg.vsphere_datastores == [] and not cfg.vsphere_datastore_auto
    # A forged value is checked like any other.
    r = c.post(f"/settings/backends/{bid}", data={**base, **shown, "vsphere_datastores": ["bad\nname"]})
    assert r.status_code == 400 and backends.get(bid).cfg.vsphere_datastores == []


def test_environment_datastores_are_shown_not_offered(monkeypatch):
    monkeypatch.setattr(vsphere, "inventory", lambda **kw: VC_INV)
    monkeypatch.setenv("VSPHERE_DATASTORES", "ssd-01")
    config.get_settings.cache_clear()
    b = vc()
    with client() as c:
        login(c)
        r = c.post(f"/settings/backends/{b.id}/placement", data={"csrf_token": csrf(c, f"/settings/backends/{b.id}")})
        assert "VSPHERE_DATASTORES" in r.text and 'name="vsphere_datastores"' not in r.text
        c.post(f"/settings/backends/{b.id}", data={"csrf_token": csrf(c, f"/settings/backends/{b.id}"),
                                                   "name": b.name, "enabled": "on", "_shown": "vsphere_datastores"})
    assert backends.get(b.id).cfg.vsphere_datastores == ["ssd-01"]


def test_vcenter_says_which_datastores_the_user_may_fill():
    def ds(moid, name):
        return SimpleNamespace(_moId=moid, summary=SimpleNamespace(name=name, accessible=True, type="VMFS",
                                                                   freeSpace=2 * 2**30, capacity=4 * 2**30))
    a, b_ = ds("datastore-1", "a"), ds("datastore-2", "b")
    granted = {"datastore-1": True, "datastore-2": False}
    seen = {}

    def has(entity, sessionId, privId):
        seen.update(session=sessionId, priv=privId)
        return [SimpleNamespace(entity=e, privAvailability=[SimpleNamespace(isGranted=granted[e._moId])])
                for e in entity]
    content = SimpleNamespace(sessionManager=SimpleNamespace(currentSession=SimpleNamespace(key="s1")),
                              authorizationManager=SimpleNamespace(HasPrivilegeOnEntities=has))
    cl = vsphere._cluster(SimpleNamespace(name="C", datastore=[a, b_], network=[]), content)
    assert [(d["name"], d["allocate"]) for d in cl["datastores"]] == [("a", True), ("b", False)]
    assert seen == {"session": "s1", "priv": ["Datastore.AllocateSpace"]}

    def old_vcenter(**kw):
        raise AttributeError("HasPrivilegeOnEntities")
    content.authorizationManager.HasPrivilegeOnEntities = old_vcenter
    assert [d["allocate"] for d in vsphere._cluster(SimpleNamespace(name="C", datastore=[a], network=[]),
                                                    content)["datastores"]] == [None]   # unknown: no warning


def test_proxmox_storage_privileges():
    perms = {"/": {"VM.Audit": 1}, "/storage": {"Datastore.AllocateSpace": 1, "Datastore.Audit": 1},
             "/storage/backup": {"Datastore.Audit": 1}}
    assert proxmox.storage_privilege(perms, "ceph", "Datastore.AllocateSpace") is True      # handed down
    assert proxmox.storage_privilege(perms, "backup", "Datastore.AllocateSpace") is False   # its own ACL
    assert proxmox.storage_privilege({"/": {"Datastore.AllocateSpace": 0}}, "ceph", "Datastore.AllocateSpace") \
        is False                                                                             # not propagated
    assert proxmox.storage_privilege({}, "ceph", "Datastore.AllocateSpace") is False
    assert proxmox.storage_privilege(None, "ceph", "Datastore.AllocateSpace") is None


def _st(name, *, shared=False, content=("images",), free=100, total=200):
    return {"name": name, "type": "rbd" if shared else "lvmthin", "content": list(content), "free_gb": free,
            "capacity_gb": total, "shared": shared}


PVE_INV = {"nodes": [
    {"name": "pve1", "online": True, "bridges": ["vmbr0"], "storages": [
        _st("ceph", shared=True, free=3000, total=5000), _st("local-lvm", free=40), _st("iso", content=("iso",))]},
    {"name": "pve2", "online": True, "bridges": ["vmbr0"], "storages": [
        _st("ceph", shared=True, free=3000, total=5000), _st("fast")]},
    {"name": "pve3", "online": False, "bridges": [], "storages": []}], "pools": [],
    "permissions": {"/": {"Datastore.AllocateSpace": 1}, "/storage/fast": {"Datastore.Audit": 1}}}


def test_proxmox_storages_of_the_nodes_vms_may_go_on():
    chosen = {"proxmox_node": "pve1", "proxmox_nodes": ["pve2", "pve3"], "proxmox_storage": "ceph",
              "proxmox_storages": ["local-lvm", "gone"]}
    rows = {r["name"]: r for r in routes_backends.proxmox_store_rows(PVE_INV, chosen)}
    assert list(rows) == ["ceph", "local-lvm", "fast", "gone"]                     # never ISO-only storages
    assert rows["ceph"]["default"] and rows["ceph"]["detail"] == "rbd, shared between nodes"
    assert rows["local-lvm"]["checked"] and rows["local-lvm"]["detail"] == "lvmthin, on pve1"
    assert rows["local-lvm"]["note"] == "Not on pve2: VMs there can't use it"
    assert "may not create disks" in rows["fast"]["note"] and not rows["fast"]["checked"]
    assert rows["gone"]["missing"] and rows["gone"]["checked"]
    # Only the backend's node: nothing about other nodes.
    one = routes_backends.proxmox_store_rows(PVE_INV, {**chosen, "proxmox_nodes": []})
    assert [(r["name"], r["detail"], r["note"]) for r in one][:2] == [
        ("ceph", "rbd, shared between nodes", ""), ("local-lvm", "lvmthin", "")]
    assert routes_backends.proxmox_store_rows(PVE_INV, {**chosen, "proxmox_node": "pve3"}) == []


def test_proxmox_warns_about_storages_the_token_may_not_fill():
    chosen = {"proxmox_node": "pve1", "proxmox_storage": "ceph", "proxmox_iso_storage": "iso",
              "proxmox_storages": ["fast"]}
    text = " ".join(routes_backends.proxmox_access({**PVE_INV, "privileges": None}, chosen))
    assert "may not create disks or files on fast." in text
    assert "on ceph" not in text


def test_space_rows():
    r = datastores.row("x", free_gb=10, capacity_gb=100, detail="", checked=False)
    assert (r["used"], r["full"]) == (90, True)
    r = datastores.row("x", free_gb=0, capacity_gb=0, detail="", checked=False)
    assert (r["used"], r["full"]) == (0, False)
    assert datastores.row("x", free_gb=None, capacity_gb=None, detail="", checked=True)["used"] is None


# --- what the platforms report, and where a VM may go (step 3) ------------------------------

def test_proxmox_reports_the_allowed_storages_on_the_vms_node(pve, pve_backend):
    b = pve_backend
    pve.api["GET /nodes/pve1/storage"].append(
        {"storage": "nfs-1", "type": "nfs", "content": "images", "avail": 3 * 1024 ** 3, "total": 4 * 1024 ** 3,
         "active": 1, "enabled": 1, "shared": 1})
    assert [d.name for d in proxmox.datastores(b)] == ["local-lvm"]          # only the default yet
    backends.update(b, {"proxmox_storages": ["nfs-1", "off", "local", "ceph"]}, "t")
    b = backends.get(b.id)
    assert proxmox.allowed_datastores(b) == ["local-lvm", "nfs-1", "off", "local", "ceph"]
    stores = proxmox.datastores(b, fresh=True)
    # off: not active; local: takes no disk images; ceph: not on this node.
    assert [(d.name, d.free_gb, d.capacity_gb, d.shared, d.default) for d in stores] == [
        ("local-lvm", 200, 400, False, True), ("nfs-1", 3, 4, True, False)]
    with pytest.raises(ValueError, match="doesn't put VMs on node"):
        proxmox.datastores(b, "pve2")
    assert proxmox.tf_placement(b, None, "nfs-1")["datastore"] == "nfs-1"
    assert proxmox.tf_placement(b)["datastore"] == "local-lvm"
    with pytest.raises(ValueError, match="doesn't put VMs on storage 'iso'"):
        proxmox.tf_placement(b, None, "iso")


def test_vcenter_reports_the_allowed_datastores_of_its_cluster(monkeypatch):
    b = vc()
    backends.update(b, {"vsphere_datastores": ["ssd-01", "gone", "offline"]}, "t")
    b = vc()

    def ds(name, accessible=True, shared=True):
        return SimpleNamespace(summary=SimpleNamespace(name=name, accessible=accessible, type="VMFS",
                                                       freeSpace=50 * 2**30, capacity=100 * 2**30,
                                                       multipleHostAccess=shared))
    calls = []

    def stores(backend):
        calls.append(1)
        return [ds("other"), ds("offline", accessible=False), ds("ssd-01", shared=False), ds(b.cfg.vsphere_datastore)]
    monkeypatch.setattr(vsphere, "_cluster_stores_locked", stores)
    found = vsphere.datastores(b)
    assert [(d.name, d.default, d.shared) for d in found] == [(b.cfg.vsphere_datastore, True, True),
                                                               ("ssd-01", False, False)]
    vsphere.datastores(b)
    assert len(calls) == 1                     # briefly cached
    vsphere.datastores(b, fresh=True)
    assert len(calls) == 2
    assert vsphere.tf_placement(b, None, "ssd-01")["datastore"] == "ssd-01"
    with pytest.raises(ValueError, match="doesn't put VMs on datastore 'other'"):
        vsphere.tf_placement(b, None, "other")
    vsphere.close(b)


def test_a_vms_variables_name_its_datastore():
    from app import provision
    b = vc()
    backends.update(b, {"vsphere_datastores": ["ssd-01"]}, "t")
    b = vc()
    req = provision.VMRequest(name="web-01", template="t", cpus=1, memory_mb=1024, disk_gb=20, backend_id=b.id,
                              datastore="ssd-01")
    assert provision.tfvars(req, b)["datastore"] == "ssd-01"
    assert provision.tfvars(provision.VMRequest(name="web-01", template="t", cpus=1, memory_mb=1024, disk_gb=20),
                            b)["datastore"] == b.cfg.vsphere_datastore


# --- the create form (step 4) -----------------------------------------------------------------


KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKey test@example"


@pytest.fixture
def vc_create(monkeypatch):
    """The environment's vCenter with one template, three allowed datastores, and creates captured."""
    b = vc()
    backends.update(b, {"vsphere_datastores": ["ssd-01", "nfs-1"]}, "t")
    t = vsphere.VMInfo("ubuntu-2604-docker-20261101-1200", True, disk_gb=20)
    monkeypatch.setattr(vsphere, "templates", lambda b: [t])
    monkeypatch.setattr(vsphere, "name_exists", lambda b, name: False)
    space = {b.cfg.vsphere_datastore: (100, 1000), "ssd-01": (500, 1000), "nfs-1": (900, 1000)}
    asked = []

    def stores(b, location=None, fresh=False):
        asked.append(fresh)
        return [Datastore(n, *space[n], "VMFS", True, n == b.cfg.vsphere_datastore)
                for n in vsphere.allowed_datastores(b) if n in space]
    monkeypatch.setattr(vsphere, "datastores", stores)
    created = []
    monkeypatch.setattr(provision, "create", lambda req, owner_id=None: created.append(req) or 1)
    with client() as c:
        login(c)
        yield SimpleNamespace(c=c, b=b, t=t, space=space, asked=asked, created=created)


def create(env, **kw):
    data = {"name": "web-01", "template": env.t.name, "cpus": 2, "memory_mb": 2048, "disk_gb": 40,
            "ssh_keys": KEY, "backend_id": env.b.id, "csrf_token": csrf(env.c, "/vms/new"), **kw}
    return env.c.post("/vms", data=data, follow_redirects=False)


def test_the_create_form_lists_the_datastores(vc_create):
    page = vc_create.c.get("/vms/new").text
    assert "Choose a datastore" in page and 'data-sum="datastore"' in page
    assert re.search(r'value="DS" checked', page)                           # the default, preselected
    assert 'value="auto"' not in page                                        # not offered by this backend
    assert 'data-room="850"' in page                                         # nfs-1: 900 free, 50 to spare


def test_a_vm_goes_on_the_chosen_datastore(vc_create):
    env = vc_create
    r = create(env, datastore="ssd-01")
    assert r.status_code == 303, r.text
    assert env.created[-1].datastore == "ssd-01" and env.asked[-1] is True     # space asked afresh
    assert db.one("SELECT detail FROM audit WHERE action='vm.create'")["detail"].endswith("(datastore ssd-01)")
    r = create(env)                                                           # nothing chosen: the default
    assert env.created[-1].datastore == env.b.cfg.vsphere_datastore


def test_a_datastore_must_be_allowed_and_have_room(vc_create):
    env = vc_create
    r = create(env, datastore="secret-ds")
    assert r.status_code == 400 and "Datastore &#39;secret-ds&#39; isn&#39;t available" in r.text
    r = create(env, datastore=env.b.cfg.vsphere_datastore, disk_gb=60)       # 100 free, 50 to spare
    assert r.status_code == 400 and "too little for a 60 GB disk" in r.text and "Choose another: ssd-01, nfs-1" in r.text
    r = create(env, datastore="auto")
    assert r.status_code == 400 and "Choose a datastore" in r.text            # Automatic isn't offered here
    assert not env.created


def test_automatic_picks_the_one_with_most_room(vc_create):
    env = vc_create
    backends.update(env.b, {"vsphere_datastore_auto": True}, "t")
    page = env.c.get("/vms/new").text
    assert re.search(r'value="auto" checked', page)
    r = create(env, datastore="auto")
    assert r.status_code == 303 and env.created[-1].datastore == "nfs-1"
    env.space["nfs-1"] = (55, 1000)                                           # now too full for 40 GB
    create(env, datastore="auto")
    assert env.created[-1].datastore == "ssd-01"
    r = create(env, datastore="auto", disk_gb=4000)
    assert r.status_code == 400 and "No datastore has room for a 4,000 GB disk" in r.text


def test_one_datastore_is_not_a_choice_but_is_still_checked(vc_create):
    env = vc_create
    backends.update(env.b, {"vsphere_datastores": []}, "t")
    assert "Choose a datastore" not in env.c.get("/vms/new").text
    r = create(env, disk_gb=80)
    assert r.status_code == 400 and "too little" in r.text
    assert create(env, disk_gb=40).status_code == 303


def test_the_list_reloads_for_another_node(pve, pve_backend):
    b = pve_backend
    backends.update(b, {"proxmox_nodes": ["pve2"], "proxmox_storages": ["local"]}, "t")
    pve.api["GET /nodes"] = [{"node": "pve1", "status": "online"}, {"node": "pve2", "status": "online"}]
    pve.api["GET /nodes/pve2/storage"] = []
    with client() as c:
        login(c)
        url = f"/vms/new/datastores?backend={b.id}&disk_gb=20"
        assert c.get(url + "&location=pve9").status_code == 400
        r = c.get(url + "&location=pve2")
        assert r.status_code == 200 and "No storage can take VMs on node pve2" in r.text
        assert "Not available on node pve2: local-lvm, local." in r.text


def test_rules():
    ds = Datastore("a", free_gb=100, capacity_gb=1000)
    assert datastores.spare_gb(ds) == 50 and datastores.room_gb(ds) == 50
    assert datastores.room_gb(Datastore("b", free_gb=3, capacity_gb=10)) == 0
    assert datastores.warning(Datastore("c", free_gb=200, capacity_gb=1000), 60) == \
        "Datastore c will be about 86 % full with this disk."
    assert datastores.warning(Datastore("c", free_gb=500, capacity_gb=1000), 60) == ""
    tie = [Datastore("x", 500, 1000, default=True), Datastore("y", 500, 1000)]
    assert datastores.most_free(tie, 10).name == "x"


# --- a disk moved after the VM was created (step 5) -------------------------------------------

class Log:
    text = ""

    def step(self, t):
        self.text += t + "\n"

    def write(self, t):
        self.text += t


def workspace(data_dir, state: dict, tfvars: dict):
    d = data_dir / "vms" / "web-01"
    d.mkdir(parents=True)
    (d / "terraform.tfstate").write_text(json.dumps(state))
    (d / "terraform.tfvars.json").write_text(json.dumps(tfvars))
    return d


async def test_proxmox_follows_a_moved_disk(pve, pve_backend, data_dir):
    from test_proxmox import state_on
    d = workspace(data_dir, state_on("pve1"), {"node": "pve1", "datastore": "local-lvm", "name": "web-01"})
    pve.api["GET /nodes/pve1/qemu/101/config"]["scsi0"] = "ceph:vm-101-disk-0,iothread=1,size=40G"
    log = Log()
    await proxmox.before_change(pve_backend, d, log)
    assert json.loads((d / "terraform.tfvars.json").read_text())["datastore"] == "ceph"
    assert "on storage ceph now (it was created on local-lvm)" in log.text
    log = Log()
    await proxmox.before_change(pve_backend, d, log)                       # nothing moved since
    assert log.text == ""
    assert proxmox.disk_storage({"scsi0": "../x:vm-1"}) is None
    assert proxmox.disk_storage({"scsi0": "/dev/sdb,size=40G"}) is None
    assert proxmox.disk_storage({}) is None


async def test_vcenter_follows_a_storage_vmotion(monkeypatch, data_dir):
    b = vc()
    state = {"version": 4, "resources": [{"mode": "managed", "type": "vsphere_virtual_machine", "name": "this",
                                          "instances": [{"attributes": {"moid": "vm-42"}}]}]}
    d = workspace(data_dir, state, {"datastore": "DS", "name": "web-01"})
    where = {"vm-42": "ssd 01"}
    monkeypatch.setattr(vsphere, "vm_datastore", lambda b, moid: where.get(moid))
    log = Log()
    await vsphere.before_change(b, d, log)
    assert json.loads((d / "terraform.tfvars.json").read_text()) == {"datastore": "ssd 01", "name": "web-01"}
    assert "on datastore ssd 01 now (it was created on DS)" in log.text
    where.clear()                                                            # gone: left for the plan
    await vsphere.before_change(b, d, Log())
    assert json.loads((d / "terraform.tfvars.json").read_text())["datastore"] == "ssd 01"


def test_vcenter_reads_the_datastore_from_the_vmx_path(monkeypatch):
    b = vc()
    files = SimpleNamespace(vmPathName="[nfs, old] web-01/web-01.vmx")
    monkeypatch.setattr(vsphere, "_connect", lambda b: SimpleNamespace(_stub=None))
    monkeypatch.setattr(vsphere.vim, "VirtualMachine",
                        lambda moid, stub: SimpleNamespace(config=SimpleNamespace(files=files)))
    assert vsphere.vm_datastore(b, "vm-1") == "nfs, old"
    files.vmPathName = "web-01.vmx"
    assert vsphere.vm_datastore(b, "vm-1") is None


# --- image builds (step 6) -----------------------------------------------------------------

def test_a_build_can_go_on_another_allowed_datastore(pve_backend):
    b = vc()
    backends.update(b, {"vsphere_datastores": ["ssd-01"]}, "t")
    b = vc()
    assert vsphere.packer_vars(b)["PKR_VAR_vsphere_datastore"] == b.cfg.vsphere_datastore
    assert vsphere.packer_vars(b, "ssd-01")["PKR_VAR_vsphere_datastore"] == "ssd-01"
    with pytest.raises(ValueError, match="doesn't put templates on datastore"):
        vsphere.packer_vars(b, "other")
    backends.update(pve_backend, {"proxmox_storages": ["ceph"]}, "t")
    p = backends.get(pve_backend.id)
    assert proxmox.packer_vars(p, "ceph")["PKR_VAR_proxmox_storage"] == "ceph"
    with pytest.raises(ValueError, match="doesn't put templates on storage"):
        proxmox.packer_vars(p, "local")


@pytest.fixture
def builds(vc_create, monkeypatch):
    started = []
    monkeypatch.setattr(packer, "start_build",
                        lambda img, b, user_id=None, datastore=None: started.append(datastore) or 1)
    monkeypatch.setattr(packer, "preflight", lambda img=None, cfg=None, b=None: [])
    vc_create.started = started
    return vc_create


def test_the_build_page_lists_the_datastores(builds):
    c = builds.c
    assert 'href="/images/defs/ubuntu-26.04/build"' in c.get("/images/defs/ubuntu-26.04").text
    builds.space["ssd-01"] = (40, 1000)                    # 25 GB build disk + 50 to spare: too full
    page = c.get("/images/defs/ubuntu-26.04/build").text
    assert "Choose a datastore" in page and "build VM's disk is 25 GB" in page
    assert re.search(r'value="DS" checked', page)
    assert re.search(r'value="ssd-01"\s+disabled', page) and "Room for a disk of 0 GB at most" in page


def test_a_build_goes_where_it_was_asked(builds):
    c, tok = builds.c, csrf(builds.c, "/images/defs/ubuntu-26.04")
    url = "/images/defs/ubuntu-26.04/build"
    data = {"csrf_token": tok, "backend_id": builds.b.id}
    assert c.post(url, data={**data, "datastore": "nfs-1"}, follow_redirects=False).status_code == 303
    assert c.post(url, data=data, follow_redirects=False).status_code == 303      # the default
    assert builds.started == ["nfs-1", builds.b.cfg.vsphere_datastore] and builds.asked[-1] is True
    r = c.post(url, data={**data, "datastore": "elsewhere"})
    assert r.status_code == 400 and "elsewhere" in r.text
    builds.space["nfs-1"] = (60, 1000)
    r = c.post(url, data={**data, "datastore": "nfs-1"})
    assert r.status_code == 400 and "too little for a 25 GB disk" in r.text
    assert len(builds.started) == 2


def test_a_refused_build_comes_back_to_the_build_page(builds):
    """The space is read again on Build: a datastore that filled up since the page was
    loaded shows the page again, with why and the space as it is now."""
    c, tok = builds.c, csrf(builds.c, "/images/defs/ubuntu-26.04")
    builds.space["nfs-1"] = (60, 1000)
    r = c.post("/images/defs/ubuntu-26.04/build", data={"csrf_token": tok, "backend_id": builds.b.id,
                                                         "datastore": "nfs-1"})
    assert r.status_code == 400 and 'role="alert"' in r.text and "too little for a 25 GB disk" in r.text
    assert "Choose a datastore" in r.text and 'action="/images/defs/ubuntu-26.04/build"' in r.text
    assert re.search(r'value="nfs-1"\s+disabled', r.text)              # now too full to choose
    assert f'name="backend_id" value="{builds.b.id}"' in r.text and builds.started == []


def test_one_datastore_builds_as_before(builds):
    backends.update(builds.b, {"vsphere_datastores": []}, "t")
    c, tok = builds.c, csrf(builds.c, "/images/defs/ubuntu-26.04")
    assert 'action="/images/defs/ubuntu-26.04/build"' in c.get("/images/defs/ubuntu-26.04").text
    r = c.post("/images/defs/ubuntu-26.04/build", data={"csrf_token": tok, "backend_id": builds.b.id},
               follow_redirects=False)
    assert r.status_code == 303 and builds.started == [None] and builds.asked == []   # no space asked


def test_templates_say_which_datastore_they_are_on(pve_backend):
    [t] = proxmox.templates(pve_backend)
    assert t.datastore == "local-lvm"                                   # scsi0 local-lvm:base-100-disk-0
    assert vsphere._datastore_of("[nfs, old] t/t.vmx") == "nfs, old"
    assert vsphere._datastore_of(None) is None and vsphere._datastore_of("t.vmx") is None


def test_the_vm_page_names_its_datastore(data_dir, monkeypatch):
    from backup_helpers import make_vm
    monkeypatch.setattr(vsphere, "vms_by_name", lambda b, fresh=False: {})
    d = make_vm()
    (d / "terraform.tfvars.json").write_text(json.dumps({"datastore": "ssd-01"}))
    with client() as c:
        login(c, "alice", "correct horse battery")                     # the VM's owner
        page = c.get("/vms/web-01").text
    assert re.search(r"<dt>Datastore</dt><dd>ssd-01</dd>", page)
    (d / "terraform.tfvars.json").write_text("[]")
    assert provision.recorded_datastore("web-01") is None
