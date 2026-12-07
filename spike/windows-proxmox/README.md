# Spike: Windows Server 2025 on Proxmox VE

Throwaway. Run on 2026-12-07 (results in plans/windows.md). It answers the open questions in the Windows plan before we write the
`cloudbase-init` guest driver and `images/windows-server-2025/`. Nothing here is used by
the portal.

**What you bring (never in this repo):** the Windows Server 2025 ISO (the evaluation ISO
from Microsoft's Evaluation Center is fine for this: evaluation only, not production) and
`virtio-win.iso` (Proxmox recommends 0.1.302 as of 2026-12), both uploaded to the ISO
storage. The build VM needs internet access to download Cloudbase-Init from GitHub; the
build checks its SHA-256. Running the build means you accept Microsoft's licence terms
for the media (the answer file sets `AcceptEula`).

## 1. Build the template

Use a throwaway container of the portal image: it has Packer 1.16, the Proxmox plugin
and xorriso. Don't run this in the live portal container.

```sh
W=$(mktemp -d) && chmod 700 "$W"
ssh-keygen -t ed25519 -N '' -C winspike -f "$W/k"
# The PVE CA, so TLS is checked (the same trust the portal uses):
scp root@<node>:/etc/pve/pve-root-ca.pem "$W/pve-ca.pem"
cat > "$W/spike.env" <<EOF
PKR_VAR_proxmox_url=https://<node>:8006/api2/json
PKR_VAR_proxmox_token_id=<user>@pve!<token>
PKR_VAR_proxmox_token_secret=<secret>
PKR_VAR_proxmox_node=<node>
PKR_VAR_proxmox_storage=local-lvm
PKR_VAR_proxmox_iso_storage=local
PKR_VAR_iso_file=local:iso/<windows-server-2025>.iso
PKR_VAR_virtio_iso_file=local:iso/virtio-win.iso
PKR_VAR_ssh_private_key_file=/w/k
SSL_CERT_FILE=/w/pve-ca.pem
EOF
chmod 600 "$W/spike.env"

docker run --rm -it --env-file "$W/spike.env" \
  -v "$PWD:/spike:ro" -v "$W:/w:ro" -w /spike --entrypoint packer vm-portal:latest \
  build -var "ssh_authorized_keys=[\"$(cat "$W/k.pub")\"]" .
```

The portal's backend token works. Windows Setup with Desktop Experience takes about
15–30 minutes. Watch the VM's console in Proxmox. Optional variables:
`image_index` (default 2 = Standard with Desktop Experience on the evaluation ISO),
`input_locale` (keyboard, e.g. `sv-SE`), `timezone`, `secure_boot=true` (on a second run).

## 2. Clone it and boot with a seed

Make a seed on your workstation (it needs xorriso, genisoimage or mkisofs; or run it in the
same container). It prompts for the Administrator password:

```sh
python3 -I seed/make_seed.py --name wintest01 --keys ~/.ssh/id_ed25519.pub --out "$W/wintest01.iso"
```

Upload it to the ISO storage, then on the node:

```sh
qm clone <template-vmid> 9101 --name wintest01 --full 1
qm set 9101 --ide2 local:iso/wintest01.iso,media=cdrom
qm resize 9101 scsi0 +20G
qm start 9101
```

Repeat with a static IP: `--ip <addr>/<prefix> --gateway <gw> --dns <dns> --mac <MAC>`
(the clone's MAC, from its Hardware tab). Without `--mac` Cloudbase-Init 1.1.9 fails on the
network config and the VM stays on DHCP. Delete the seed ISOs afterwards: they hold the
password.

On a small thin pool, use linked clones (`--full 0`): the template alone writes ~17 GB, and
a full clone filling the pool froze the VM in the firmware.

## 3. What to check (write the answers into plans/windows.md)

Build
- [ ] Setup finds the disk and the NIC (virtio drivers from DriverPaths). Packer gets the IP from qemu-ga and logs in over SSH.
- [ ] Cloudbase-Init downloads and the hash matches. Sysprep reaches `GeneralizationState 7`. The template is created.
- [ ] Total build time.
- [ ] With `secure_boot=true`: do the virtio drivers still load (Windows *Server* and attestation-signed drivers)?

Clone (DHCP)
- [ ] It boots to the login screen with no OOBE questions. The host name is `wintest01`.
- [ ] RDP works with the password from the seed. `ssh Administrator@<ip>` works with your key.
- [ ] C: grew by about 20 GB (ExtendVolumes).
- [ ] The Proxmox summary shows the IP (qemu-ga). Shutdown and reboot from Proxmox work.
- [ ] The portal's first-boot reader can read Cloudbase-Init's log:
      `pvesh get /nodes/<node>/qemu/9101/agent/file-read --file 'C:\Program Files\Cloudbase Solutions\Cloudbase-Init\log\cloudbase-init.log'`
- [ ] **Search the logs for the password** (`Select-String -Path 'C:\Program Files\Cloudbase Solutions\Cloudbase-Init\log\*' -SimpleMatch '<password>'`): debug logging may print user data.
- [ ] Is a copy of the user data left anywhere on disk (`C:\Windows\Temp`, the Cloudbase-Init folders)?
- [ ] Is `CIDATA` (upper case) found, or does it need `--label cidata`?

Clone (static)
- [ ] Which works: the adapter name (`Ethernet`) or the MAC match? Check the address, gateway and DNS (`ipconfig /all`).

Second boot and seed clean-up (as the portal does on Linux)
- [ ] Reboot with the seed still attached: the user data must not run again (same instance-id).
- [ ] Swap the seed for one without user data (same instance-id), then remove it entirely and reboot. Nothing should change, and the password must stay.

Licensing
- [ ] `slmgr /dlv` and `Get-WindowsEdition -Online` on the clone: what do evaluation media report (edition `ServerStandardEval`, days left)? The portal would show this as a badge.

Clean up: `qm destroy 9101`, delete the template, the seed ISOs and `$W`.
