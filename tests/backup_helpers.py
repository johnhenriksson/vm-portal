"""Shared helpers for the backup tests: a VM with OpenTofu state, as the portal makes it."""
import base64
import hashlib
import hmac
import json
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app import db, provision, users

PROVIDER = 'provider["registry.opentofu.org/vmware/vsphere"]'
UUID = "42001111-2222-4333-8444-555566667777"   # the VM's UUID: the provider's id for it


def state(name="web-01", moid="vm-42", extra=(), uuid=UUID):
    resources = [
        {"mode": "data", "type": "vsphere_datacenter", "name": "this", "provider": PROVIDER,
         "instances": [{"attributes": {"id": "datacenter-1"}}]},
        {"mode": "managed", "type": "vsphere_virtual_machine", "name": "this", "provider": PROVIDER,
         "instances": [{"attributes": {"id": uuid, "name": name, "moid": moid, "uuid": uuid}}]},
        *extra,
    ]
    return json.dumps({"version": 4, "terraform_version": "1.10.0", "resources": resources}).encode()


def tfvars(name="web-01", **extra):
    return json.dumps({"datacenter": "DC", "cluster": "C", "datastore": "DS", "network": "N", "folder": "",
                       "template": "ubuntu-2604-docker-20261101-0300", "name": name, "cpus": 2,
                       "memory_mb": 4096, "disk_gb": 40, "metadata": "m", "userdata": "#cloud-config\n",
                       "annotation": "Created by vm-portal from ubuntu-2604-docker-20261101-0300", **extra}).encode()


def make_vm(name="web-01", moid="vm-42", owner="alice", ip="10.0.0.11"):
    if not users.by_name(owner):
        users.create(owner, "correct horse battery", "user")
    uid = users.by_name(owner)["id"]
    db.execute("INSERT INTO vms (name, status, template, cpus, memory_mb, disk_gb, ip_mode, ip, has_compose,"
               " created_at, owner_id, notes, backend_id) VALUES (?, 'ready', 't', 2, 4096, 40, 'static', ?, 0, ?, ?,"
               " 'hi', ?)", (name, ip, db.now(), uid, vc().id))
    d = provision.vm_dir(name)
    d.mkdir(parents=True)
    (d / "terraform.tfstate").write_bytes(state(name, moid))
    (d / "terraform.tfvars.json").write_bytes(tfvars(name, vsphere_server="old.example"))
    return d


def admin():
    if not users.by_name("admin2"):
        users.create("admin2", "correct horse battery", "admin")
    return users.by_name("admin2")


def good_facts(name="web-01"):
    return {"name": name, "template": False, "annotation": "Created by vm-portal from x",
            "datacenter": "DC", "folder": "", "uuid": UUID}


def vc():
    """The vCenter backend the test environment describes (VSPHERE_* in conftest)."""
    from app import backends
    return next(b for b in backends.all_backends() if b.type == "vsphere")


def age_encrypt_to(public_key: str, plaintext: bytes, nonce: bytes) -> bytes:
    """An age v1 file encrypted to `public_key` (age1…), written by hand the way anyone holding the
    public key can, so the caller picks the 16-byte payload nonce (https://age-encryption.org/v1)."""
    def hkdf(ikm, salt, info):
        return HKDF(hashes.SHA256(), 32, salt, info).derive(ikm)

    def b64(data):
        return base64.b64encode(data).rstrip(b"=")

    acc = bits = 0
    recipient = bytearray()
    for c in public_key.strip().rpartition("1")[2][:-6]:   # bech32 data, without the checksum
        acc, bits = (acc << 5) | "qpzry9x8gf2tvdw0s3jn54khce6mua7l".index(c), bits + 5
        if bits >= 8:
            bits -= 8
            recipient.append((acc >> bits) & 0xFF)
    recipient = bytes(recipient)
    file_key, ephemeral = os.urandom(16), X25519PrivateKey.generate()
    share = ephemeral.public_key().public_bytes_raw()
    wrap_key = hkdf(ephemeral.exchange(X25519PublicKey.from_public_bytes(recipient)), share + recipient,
                    b"age-encryption.org/v1/X25519")
    body = ChaCha20Poly1305(wrap_key).encrypt(bytes(12), file_key, None)
    header = b"age-encryption.org/v1\n-> X25519 " + b64(share) + b"\n" + b64(body) + b"\n---"
    mac = hmac.new(hkdf(file_key, b"", b"header"), header, hashlib.sha256).digest()
    out = header + b" " + b64(mac) + b"\n" + nonce
    payload = ChaCha20Poly1305(hkdf(file_key, nonce, b"payload"))
    chunks = [plaintext[i:i + 65536] for i in range(0, len(plaintext), 65536)] or [b""]
    for n, chunk in enumerate(chunks):
        out += payload.encrypt(n.to_bytes(11, "big") + bytes([n == len(chunks) - 1]), chunk, None)
    return out
