# Changelog

All notable changes to vm-portal are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/). Until 1.0, a minor version may change
settings or behaviour; the notes say when, and what to do.

## [Unreleased]

## [0.1.0] - 2026-12-02

The first release.

### Platforms

- VMware vSphere: vCenter 7 and 8, through one service account with a role that has
  only the privileges the portal needs.
- Proxmox VE 8 and 9, through a privilege-separated API token, with the cluster's
  certificate pinned by its SHA-256 fingerprint. Tested on a single node with
  Proxmox VE 9.2; clusters with several nodes and VLAN tags pass against a simulated
  API but haven't been tried on real hardware yet.
- Any number of backends (vCenters and Proxmox VE clusters) in one portal, each with
  its own placement settings and IP pool.

### For users

- Create Linux VMs from templates: image and version, vCPUs, memory and disk, DHCP or
  a static address from the backend's IP pool (with a free-IP finder), SSH keys, an
  optional console password and an optional `compose.yaml` that starts on first
  boot.
- Power on, off and reboot, resize (vCPUs, memory, a bigger disk), autostart with the
  host, notes, and destroy.
- A browser console (noVNC), relayed by the portal, so users need no route to the
  hosts.
- Whether the first-boot setup worked, read from cloud-init through VMware Tools or
  the QEMU guest agent.

### For admins

- Built-in images: Ubuntu 26.04 and Debian 13 with Docker, and Rocky Linux 10 (its
  firewall allows SSH only). Packer builds them from the installer ISO, from the
  browser, with a live log; old templates are pruned.
- Image definitions can be copied and edited in the browser, with `packer validate`
  on every save. Off by default.
- Every VM has its own OpenTofu state; a resize goes ahead only if the plan changes
  nothing but vCPUs, memory and disk.
- Encrypted backups of the whole portal (on demand, scheduled, or from the command
  line) and per-VM exports, restored in the browser, during setup or from the
  command line.
- Local users (admins and users who see only their own VMs), a one-time setup token
  for the first admin, an audit log, and the full log of every OpenTofu and Packer
  run.
- One container, published to `ghcr.io` with a signed build provenance attestation.

[Unreleased]: https://github.com/johnhenriksson/vm-portal/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/johnhenriksson/vm-portal/releases/tag/v0.1.0
