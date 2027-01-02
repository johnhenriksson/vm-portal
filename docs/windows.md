# Windows Server

vm-portal can build a Windows Server 2025 template and create VMs from it on
**Proxmox VE**. Windows on vSphere isn't supported yet.

This page is not legal advice. Microsoft's own terms, linked below, are the
authority; check them, or ask your licensing partner, before you run Windows VMs.

## What you bring

vm-portal never ships, downloads or stores Microsoft software or product keys.
You provide:

- **A Windows Server 2025 ISO**, on the backend's ISO storage: the 180-day
  evaluation from Microsoft's
  [Evaluation Center](https://www.microsoft.com/en-us/evalcenter/evaluate-windows-server-2025),
  or your volume licence media. Evaluation media is for evaluation, not production.
- **The virtio-win ISO**, on the same storage: the disk and network drivers and the
  QEMU guest agent, from the
  [virtio-win project](https://github.com/virtio-win/virtio-win-pkg-scripts/blob/master/README.md).
  Pick it per backend on the image's page, like the installer ISO.
- **Licences** for every Windows VM the portal creates, and for the hosts they can
  run on.

The image's other settings, on its page under **Images → Image definitions**:

- **Edition (image index)**: the image in the ISO's `install.wim`. On the
  evaluation ISO, 2 is Standard and 4 Datacenter, both with Desktop Experience;
  1 and 3 are Server Core, which this build doesn't support.
- **Secure Boot** (on by default), **Language**, **Keyboard**, **Formats** and
  **Time zone** (a Windows time zone id, as `tzutil /l` lists them).

Building the template accepts Microsoft's licence terms for the media: the answer
file sets `AcceptEula`. Only build it if you accept them.

During the build, the build VM downloads
[Cloudbase-Init](https://github.com/cloudbase/cloudbase-init) (Apache-2.0) from
its GitHub release and checks the file's SHA-256 before installing it, so the build
VM needs internet access.

## Activation

- **Evaluation media:** leave *Product key* empty. The template and its VMs run the
  evaluation and expire with it.
- **Volume media:** enter Microsoft's published
  [KMS client key](https://learn.microsoft.com/windows-server/get-started/kms-client-activation-keys)
  (GVLK) for the edition in *Product key*; the VMs then activate against your KMS
  host. Activate MAK or retail keys inside the VM, not in the portal: a key in the
  image's settings ends up in the template.
- Automatic VM Activation (AVMA) needs a Hyper-V Datacenter host, so it doesn't
  apply to Proxmox VE.

vm-portal shows no licence counts and enforces nothing. Keeping the Windows VMs on
your hosts within your licences is up to you.

## Licensing

How many Windows VMs a host may run, and what moving VMs between hosts means for
licences, depends on the edition and on how you buy it. Read:

- [Windows Server 2025 licensing](https://www.microsoft.com/en-us/windows-server/pricing)
- [Microsoft Product Terms](https://www.microsoft.com/licensing/terms/)

Providing Windows VMs to other organisations or customers needs a hosting licence
(SPLA), not ordinary volume licences.

## What a VM gets

- An Administrator password, asked for when the VM is created: 12 to 127
  characters, with three of upper-case letters, lower-case letters, digits and
  symbols, and not containing "Administrator". The portal never stores or shows
  it. Windows takes no password hash, so it reaches the VM in plain text on the
  seed ISO, which the portal replaces with a clean one once the VM reports its
  first boot.
- Your SSH keys for Administrator, through OpenSSH Server.
- Remote Desktop (with Network Level Authentication) and SSH open. WinRM is off.
- C: grown to the VM's disk size on first boot.
- A static IP or DHCP, like Linux VMs (static IPs haven't been tried on real
  hardware yet). VM names are limited to 15 characters.
- SSH host keys of its own. Templates built with vm-portal 0.2.0 kept theirs, so
  their VMs share them: rebuild the template, and see the 0.3.0 upgrade notes in
  the [changelog](../CHANGELOG.md) for those VMs.

Docker and the `compose.yaml` box aren't available for Windows images.

"Windows" and "Windows Server" are trademarks of Microsoft. vm-portal is not
affiliated with or endorsed by Microsoft.
