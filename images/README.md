# Image definitions

Each directory here is an **image definition**: a Packer template plus an
`image.yaml` manifest that tells vm-portal how to build the image and how to
configure VMs cloned from it. The portal lists every definition under
**Images → Image definitions**, where admins set its ISO, sizes and parameters
and start builds.

- **Built-in** definitions live here and ship in the container image (read-only):

  | Id | OS | Installer | Notes |
  |---|---|---|---|
  | `ubuntu-26.04` | Ubuntu 26.04 + Docker | autoinstall (cloud-init) from a second CD | BIOS |
  | `debian-13` | Debian 13 + Docker | preseed over Packer's HTTP server | UEFI, NIC `eth0` |
  | `rocky-10` | Rocky Linux 10 | kickstart from a CD labelled `OEMDRV` | UEFI, NIC `eth0`, SELinux, firewalld; needs x86-64-v3 CPUs |
  | `windows-server-2025` | Windows Server 2025 | `autounattend.xml` on a generated CD, virtio-win ISO for drivers | Proxmox VE only; UEFI + Secure Boot; Cloudbase-Init guest; bring your own ISO and licence |

  They double as starting points: Rocky is the one to copy for RHEL or
  AlmaLinux, Debian for other preseed distros.
- **Custom** definitions live in the data volume (`/data/images/<id>/`). With
  editing turned on (Settings → Images), admins create one from any existing
  definition (**Images → Image definitions → New image definition**) and edit
  its files in the browser. Saving runs `packer validate`; every change is
  audited and snapshotted, and can be restored. The editor takes plain names
  (letters, digits, `.`, `_`, `-`) at most 4 folders deep, at most 100 files,
  256 KB a file and 2 MB in all, and only the file types Packer definitions use
  (`.pkr.hcl`, `.hcl`, `.pkrtpl`, `.json`, `.yaml`, `.sh`, `.ps1`, `.cfg`, `.ks`,
  `.xml`, … and cloud-init's `user-data`, `meta-data`, `network-config`).
  Variable files (`*.pkrvars.*`) are refused, because they tend to hold
  credentials; files the editor wouldn't take aren't in backups either.

## Layout

```
images/<id>/                  id: 2-48 lowercase letters, digits, '.', '-'; starts with a letter or digit
  image.yaml                  the manifest (below)
  *.pkr.hcl                   the Packer template (any layout Packer accepts)
  http/ files/ scripts/ …     whatever the template needs
```

## Manifest (`image.yaml`)

```yaml
name: Ubuntu 26.04 LTS + Docker        # shown in the UI
description: …
os: {family: linux, distro: ubuntu, version: "26.04"}   # distro picks the icon
guest: cloud-init                      # guest driver used for clones (app/guests/)
features: [docker]                     # optional: enables compose.yaml on create
template_prefix: ubuntu-2604-docker    # templates are named <prefix>-YYYYMMDD-HHMM
platforms: [vsphere, proxmox]          # backend types it builds on; default [vsphere]
login_user_parameter: ssh_username     # or `login_user: <name>` for a fixed user
network_interface: "en*"               # NIC name for static IPs (below); default "en*"
build: {cpus: 2, memory_mb: 2048, disk_mb: 25600}   # defaults, editable per image
iso: {hint: "…", match: "ubuntu-26.04*live-server-amd64.iso"}  # preselects an ISO
parameters:                            # extra Packer variables admins can set
  - name: keyboard_layout
    label: Keyboard layout
    default: us
    pattern: "^[a-z]{2,3}$"            # required; values must match it entirely
  - name: driver_iso                   # an ISO on the build's backend, e.g. drivers
    label: Driver ISO
    type: iso                          # chosen per backend, like the installer ISO
    match: "virtio-win*.iso"           # preselects the newest match; no default
```

The portal refuses a manifest it doesn't understand, with the reason, on the
Image definitions page and when an edited one is saved:

| Key | Allowed |
|---|---|
| any | only the keys above; an unknown key is an error |
| `name` | up to 80 characters; `description` up to 1000 |
| `os.family` | `linux` or `windows`; `os.distro` 2-32 lowercase letters, digits, `-` |
| `guest` | `cloud-init` (Linux) or `cloudbase-init` (Windows, and Windows only); cloudbase-init works on `proxmox` only for now and always logs in as `Administrator` |
| `features` | `[docker]` or nothing |
| `template_prefix` | 3-64 lowercase letters, digits, `.`, `_`, `-`, starting with a letter or digit; unique across all definitions |
| `platforms` | one or more of `vsphere`, `proxmox` |
| `login_user` / `login_user_parameter` | a valid Linux user name, or the name of one of the parameters |
| `network_interface` | a NIC name, optionally ending in `*` |
| `build` | `cpus` 1-32, `memory_mb` 1024-65536, `disk_mb` 10240-1048576 |
| `parameters` | at most 20, unique names of lowercase letters, digits and `_` (starting with a letter), not one of the variables in the table below. `type: text` (the default) needs an anchored `pattern` (`^…$`) that the `default` matches; `type: iso` has no default, and only it takes `match` |

Parameters become `PKR_VAR_<name>`. Every value is checked against its anchored
`pattern` before a build, so a parameter can't smuggle extra lines into a
generated file. Still quote values when templating them (e.g. `jsonencode()`).

A `type: iso` parameter names a file on the backend the build runs on, and each
backend has its own paths (`local:iso/…` on Proxmox VE, `[datastore] path/…` on
vSphere). So it gets no default and the admin picks it per backend from that
backend's ISO files, like the installer. Its `pattern` is optional. Before Packer
starts, the build log warns about an ISO the backend doesn't list.

## One definition, every backend type

A build runs on one backend. For each type in `platforms`, the definition has a
Packer source of that type: `vsphere-iso.<name>` for vSphere, `proxmox-iso.<name>`
for Proxmox VE (the built-in ones keep it in `proxmox.pkr.hcl`), and the portal
runs `packer build -only=<type>-iso.*`. The `build` block lists both sources, so
the install steps are shared; a step for one type only takes
`only = ["proxmox-iso.<name>"]`. The other type's variables aren't set on a
build, so give them defaults (`default = ""`).

## Variables the portal passes

The portal sets these for every build (as `PKR_VAR_*`). Declare the ones your
template uses; Packer ignores the rest.

| Variable | Type | Value |
|---|---|---|
| `vsphere_server`, `vsphere_user`, `vsphere_password` | string | vCenter connection (builds on a vCenter backend) |
| `vsphere_insecure` | bool | skip TLS verification (the backend's setting) |
| `vsphere_datacenter`, `vsphere_cluster`, `vsphere_datastore`, `vsphere_network`, `vsphere_folder` | string | placement. `vsphere_datastore` is the one chosen for this build, which can be any datastore the backend allows, not only its default: use the variable, never a fixed name |
| `proxmox_url`, `proxmox_token_id`, `proxmox_token_secret` | string | Proxmox VE API and token (builds on a Proxmox backend). With a pinned certificate the portal sets `SSL_CERT_FILE` to exactly that certificate, so leave `insecure_skip_tls_verify` false |
| `proxmox_node`, `proxmox_storage`, `proxmox_iso_storage`, `proxmox_bridge`, `proxmox_pool` | string | placement (the backend's own node: templates are built there). `proxmox_storage` is the storage chosen for this build, like `vsphere_datastore` |
| `proxmox_vlan` | string | the backend's VLAN tag, `""` when untagged: give it to the network adapter as `vlan_tag`. A definition copied before this variable existed builds untagged until it declares and uses it |
| `vm_name` | string | the new template's name (`<template_prefix>-YYYYMMDD-HHMM`) |
| `template_prefix` | string | from the manifest |
| `iso_url` | string | the installer ISO on the backend: `[datastore] path/file.iso` on vSphere, a volume id such as `local:iso/file.iso` on Proxmox |
| `vm_cpu_num`, `vm_mem_size`, `vm_disk_size` | number | build VM size (MB for memory and disk) |
| `ssh_private_key_file` | string | the portal's build key (private half) |
| `ssh_authorized_keys` | list(string) | the build key's public half |
| `http_ip` | string | address build VMs reach the portal at, for Packer's HTTP server (`http_content`). Settings → Images, or the address the portal uses to reach the backend's API |

## Rules for definitions

- **Don't bake credentials or keys into templates.** Let the installer authorise
  `ssh_authorized_keys` for the build and remove them at the end (see
  `ubuntu-26.04/scripts/cleanup.sh`); clones get their keys from the guest driver.
- **Generalise the template:** remove SSH host keys and machine-id, clean
  cloud-init (`cloud-init clean`), and leave the guest agent installed
  (open-vm-tools on vSphere, qemu-guest-agent on Proxmox: the portal waits for it
  after a Proxmox VM's first boot, to clean up its seed ISO).
  On Proxmox the installer itself must install `qemu-guest-agent` (kickstart
  `%packages`, preseed `pkgsel/include`, autoinstall `packages`): Packer learns
  the build VM's address from the agent, so without it the build waits for SSH
  until it times out.
- **Linux with `guest: cloud-init`** needs cloud-init's datasource for the
  platform: VMware on vSphere (`datasource_list: [ VMware, None ]`, clones read
  `guestinfo.metadata/userdata`), NoCloud on Proxmox (the portal attaches a seed
  ISO labelled CIDATA). The built-in cleanup scripts take it from
  `VMPORTAL_DATASOURCE`, which the build sets from `source.type`. Don't add a
  Proxmox cloud-init drive (`cloud_init = false`): it would be a second datasource.
  Keep cloud-init disabled during the build (`/etc/cloud/cloud-init.disabled`)
  and remove that file in the cleanup script, so the build VM doesn't configure itself.
- **Static IPs:** the portal sends a netplan-style (v2) network config for the
  NIC named by `network_interface`. Only netplan (Ubuntu) understands a glob like
  `en*`; with ifupdown (Debian) or NetworkManager (RHEL family) the name must be
  exact. The Debian and Rocky definitions boot with `net.ifnames=0` so the NIC is
  always `eth0`.
- **Files are per definition.** A definition is copied as a whole for each build
  and when duplicated, so it can't reference files of another one; shared helpers
  (such as `files/grow-root.sh`) are copies.
- **Windows** images use the `cloudbase-init` guest driver
  (`app/guests/cloudbaseinit.py`), on Proxmox VE only for now; copy
  `windows-server-2025` to start one. Remove the OpenSSH host keys at the end of
  the build (its `scripts/cleanup.ps1` does), or every clone has the same ones.
- Only the vSphere and Proxmox Packer plugins are pre-installed. A definition
  that needs another plugin will fail at `packer init`, because the image has no
  writable plugin directory.

## Building outside the portal

Each definition is a normal Packer template:

```sh
cd images/ubuntu-26.04
cp ubuntu.auto.pkrvars.hcl.example ubuntu.auto.pkrvars.hcl   # gitignored
export PKR_VAR_vsphere_password='…'
packer init . && packer build .
```
