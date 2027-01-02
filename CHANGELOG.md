# Changelog

All notable changes to vm-portal are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/). Until 1.0, a minor version may change
settings or behaviour; the notes say when, and what to do.

## [Unreleased]

### Documentation

- The website's docs pages render lists as GitHub does: the Requirements and most
  of the Proxmox VE setup showed as plain text with dashes. The site build now
  fails on a link to a section that doesn't exist, and CI builds the docs on
  every pull request.
- How to trust vCenter's own CA (`SSL_CERT_FILE`) instead of skipping TLS
  verification, and that installs from before image definitions kept it
  skipped: check your vCenter backends.
- Windows VMs: how the Administrator password reaches the VM, the image's
  settings, password rules; SECURITY.md covers them too.
- Corrections: the environment variables (`IP_*`, `DATA_DIR`, list separators,
  the HTTPS-only escape), Settings tabs, image-definition rules, what's tested,
  backup contents and version compatibility.
- Docs pages on phones: the contents at the top, folded, and the Docs link in
  the header; section links no longer land under the header.

## [0.3.1] - 2027-01-02

Updated dependencies.

### Upgrading from 0.3.0

Nothing to do: pull the new image and restart. Backups move freely between 0.3.0
and 0.3.1.

### Security

- Updated Python dependencies: FastAPI 0.170, uvicorn 0.58, python-multipart
  0.0.37 and PyYAML 6.0.5. The portal now also answers `HEAD` requests for its
  pages, as it does `GET`.

### Website

- Updated the Python-Markdown that builds the docs pages, and the GitHub action
  that uploads the site.

## [0.3.0] - 2026-12-29

More than one datastore per backend, and fifteen security fixes from a full
security review.

### Upgrading from 0.2.0

Pull the new image and restart; settings carry over. Then:

- **Windows Server on Proxmox VE:** rebuild the template. Templates built with
  0.2.0 kept their OpenSSH host keys, so every VM cloned from one has the same
  keys. On those VMs, delete `C:\ProgramData\ssh\ssh_host_*` and restart the
  `sshd` service to get keys of their own (SSH clients will warn once that the
  key changed).
- Backups from 0.2.0 restore into 0.3.0. Backups from 0.3.0 restore into 0.2.0
  until you allow a second datastore or turn on Automatic on a backend; after
  that, only into 0.3.0 or later.
- Re-enabling a disabled admin now asks for your password, like making someone
  an admin.

### Datastores

- A backend can allow more than one datastore (Proxmox VE: storage for VM disks).
  The admin ticks them on the backend's page, which shows each one's free space
  and warns when the account may not create disks there. See
  [Datastores](README.md#datastores).
- Create VM asks which datastore when there's a choice, with free space, and
  greys out those without room for the disk. *Automatic* (per backend, optional)
  picks the one with the most free space.
- Every create now checks the datastore's free space first: the disk plus 5 GB or
  5 % to spare. Before, a full datastore showed up as a failed or frozen clone.
- Template builds can go on another allowed datastore; the templates list shows
  where each template is.
- A VM whose disk was moved (Storage vMotion, Proxmox *Move disk*) is followed
  before a resize or destroy instead of being moved back.
- The VM page, job log and audit log name the datastore.
- Tested on vCenter (one host, four datastores) and a single Proxmox VE 9.2 node
  (LVM-thin and a shared storage): creating on each datastore, from a template on
  another one, Automatic, refusals for lack of space, template builds on another
  datastore, Storage vMotion / *Move disk* followed by a resize and a destroy.
  Datastores local to one host or node of several have only run against a
  simulated API so far.
- A build refused for lack of space (the space is read again when you press
  Build) shows the build page again with the reason, instead of an error page.

### Security

Found by a Claude Security review of 0.2.0 and fixed:

- Windows Server templates no longer keep the OpenSSH host keys made during the
  build, so each clone makes its own (see Upgrading).
- Proxmox VE: a VM with no recorded VMID was found by name across the cluster,
  so its owner could power-cycle, resize or open a console on another VM of the
  same name; portal pages could also show another VM's IP and state. Such a VM
  now only matches one in the backend's pool that vm-portal created.
- An IP address reported by a Proxmox guest is checked before it goes into the
  copyable `ssh user@ip` command.
- Importing a VM's OpenTofu state checks the resource id OpenTofu acts on, not
  only the recorded attribute, so a crafted state can't point at another VM.
- Login limits (per address, per user and name, per user) hold under concurrent
  attempts, and a full throttle table no longer stalls the portal.
- Form posts before sign-in have a size limit.
- Backups: tar headers are size-checked before they're unpacked; a full restore
  no longer lets the backup choose the server an environment-only secret is sent
  to; the passphrase label reflects the passphrase that actually decrypted it;
  before first setup, an anonymous request can't discard a backup someone else
  has opened to restore.
- The browser console is closed during a full restore, so a session from before
  it can't carry over to the restored users.
- Editing a backend described in the environment no longer copies its
  environment-only secret into the database and later backups.
- Re-enabling a disabled admin asks for your password.

### Website

- Windows Server on the website and in the docs, dark-theme screenshots, and a
  narrated getting-started video.

## [0.2.0] - 2026-12-15

Windows Server on Proxmox VE, a dark theme, and a portal that stays quick when a
backend is down.

### Upgrading from 0.1.0

Nothing to do: pull the new image and restart. The database gets one new column
on first start. Backups from 0.1.0 restore into 0.2.0; backups from 0.2.0 don't
restore into 0.1.0.

### Platforms

- Windows Server 2025 on Proxmox VE: a new image definition and a `cloudbase-init`
  guest driver. VMs get an Administrator password (asked for at creation, never
  stored), your SSH keys, Remote Desktop and SSH, and a static IP or DHCP. You
  bring the Windows and virtio-win ISOs and the licences; vm-portal ships no
  Microsoft software or keys. See [docs/windows.md](docs/windows.md). Tested on a
  single Proxmox VE node; static IPs on Windows
  haven't been tried on real hardware yet. Not available on vSphere yet.
- Proxmox VE: the backend page says when the pinned certificate doesn't name the
  address the portal uses. Packer and OpenTofu refuse such a certificate, so builds
  and VM jobs failed with a TLS error; the page now says so before they run, and
  how to fix it on the node.
- Proxmox VE: VMs cloned from a template keep its OS type, machine type and Secure
  Boot setting instead of getting Linux values. Existing VMs aren't changed.

### For users

- Light, dark or automatic (follows your device) theme, chosen on the Account page
  and saved per user.
- A backend that can't be reached no longer slows every page. Its VMs show as
  offline, greyed out; the portal retries it in the background, waiting longer
  between tries (30 seconds up to 5 minutes), and the create form prefers
  backends that are up.

### For admins

- Image parameters can be ISO files (`type: iso`, with a `match` pattern), picked
  per backend from the backend's ISO storage like the installer ISO. The Windows
  image uses one for the virtio-win drivers. See `images/README.md`.
- Builds stop early, with a clear message, when the backend is offline or an ISO
  parameter has no value for it.
- `packer validate` checks ISO parameters with a stand-in when none is chosen, as
  it does for the installer ISO.
- The app calls itself vm-portal everywhere, like the website.

### Security

- The Packer plugins in the image are now checked against their publishers'
  signatures, not only a checksum, like Packer and OpenTofu themselves. The
  vSphere plugin moved from HashiCorp to Broadcom; its signing key is pinned in
  `build/keys/` with where it came from.
- Updated Python dependencies, including pyvmomi.

### Website

- Code blocks inside numbered steps in the documentation render as code blocks.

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

[Unreleased]: https://github.com/johnhenriksson/vm-portal/compare/v0.3.1...HEAD
[0.3.1]: https://github.com/johnhenriksson/vm-portal/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/johnhenriksson/vm-portal/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/johnhenriksson/vm-portal/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/johnhenriksson/vm-portal/releases/tag/v0.1.0
