# Security

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub's
"Report a vulnerability" (Security advisories) on this repository rather than in
a public issue. Include steps to reproduce and the version or commit.

## Threat model in short

vm-portal holds powerful credentials (vCenter accounts, Proxmox VE API tokens) and
runs Terraform/OpenTofu and Packer. Treat it like infrastructure tooling:

- **Admins are fully trusted.** They configure backends, manage users and build
  images. With image editing turned on (Settings → Images) they can also edit
  Packer definitions, which is equivalent to running code inside the portal
  container. Turning it on requires the admin's password and is audited; set
  `ALLOW_IMAGE_EDITING=false` in the environment to make sure it stays off.
- **Users** can create, power, resize and destroy their own VMs, set their
  autostart and notes, and open their consoles. They can't see other users' VMs
  or jobs, settings, images or the audit log, and can't change a VM's owner,
  roll back its state or make the portal forget it.
- Put the portal behind HTTPS (a reverse proxy) and turn on *HTTPS only* under
  Settings → Security (or set `HTTPS_ONLY_COOKIES=true`). The portal only lets
  you turn it on from an HTTPS connection, so it can't lock everyone out; behind
  a proxy, set `FORWARDED_ALLOW_IPS` to the proxy's address so the portal sees
  that the connection is HTTPS. If it ever does lock you out,
  `HTTPS_ONLY_COOKIES=false` in the environment turns it off. Don't expose the
  portal to the internet unless you have to.
- Use a dedicated vCenter account and a dedicated Proxmox API token (never a
  password) with only the permissions in the README. Give a token
  `Datastore.Allocate` only on an ISO storage that holds no VM disks.
- Set up backups (Settings → Backup, see [`docs/backup.md`](docs/backup.md)).
  A backup holds the backends' stored secrets and every user's password hash,
  so keep backups and their passphrases or secret keys as secret as those
  credentials. Scheduled backups are encrypted to age public keys: keep the secret
  keys off the portal's host, so a compromised portal can't read its backups.
  If you copy the raw data volume instead, that copy also holds the encryption
  key (unless `ENCRYPTION_KEY` is set elsewhere) and the Packer build key.
- **Restoring a backup trusts its users and settings.** A full restore replaces
  every account with the backup's. Anyone who has a public key can create a file
  encrypted to it, so only restore backups from your own storage. Admins already
  hold this power, and restoring needs an admin's password (or the setup token
  on a fresh portal) plus the backup's passphrase or secret key.

## What's in place

- Passwords hashed with scrypt; login throttling per IP and per username; a
  one-time setup token for the first admin; sessions revoked when a password,
  role or account status changes.
- CSRF tokens on every form; strict Content Security Policy (no inline scripts);
  `X-Frame-Options: DENY`, `no-store` caching, HSTS behind HTTPS.
- Turning on a sensitive switch (image editing, HTTPS only) needs the admin's
  password, so a stolen session can't quietly do it.
- Secrets encrypted at rest (Fernet) and never sent back to the browser;
  changing a backend's server requires re-entering its secret, and a secret set
  in the environment never goes to another server than the one it was set for.
- TLS is always verified for Proxmox VE: against the system's CAs, or against a
  pinned SHA-256 fingerprint (the portal then gives OpenTofu and Packer exactly
  that certificate as `SSL_CERT_FILE`). Nothing is sent, the token included,
  before the certificate checks out.
- TLS for vCenter is verified against the container's CAs (or a bundle given as
  `SSL_CERT_FILE`, see [vCenter certificate](README.md#vcenter-certificate))
  unless the backend's *Skip TLS certificate verification* is on, which turns it
  off for the portal, OpenTofu and Packer. Keep it off. Installs upgraded from
  before image definitions existed kept it on, and a restored backup can turn it
  on (the restore warns): check each vCenter backend after an upgrade or restore.
- Child processes (OpenTofu, Packer) get a minimal environment, never the
  portal's own secrets, and only the secret of the backend they work on. Saved
  OpenTofu plans (they contain that secret) are written to a 0700 folder and
  deleted as soon as the resize job ends. Job logs never show any backend's secret.
- Browser console: on vSphere the ESXi certificate is pinned to the thumbprint
  from vCenter; on Proxmox the node's certificate is the backend's pinned (or
  trusted) one, and the portal answers the VNC password challenge itself, so
  the browser never gets a ticket or a password. Origin, session and ownership
  checked; session limits.
- Linux VMs: SSH key-only; optional console password stored only as a bcrypt hash;
  cloud-init data marked sensitive and redacted from vCenter after first boot.
  On Proxmox it travels on a seed ISO in the backend's ISO storage, replaced
  after the first boot by a copy without keys, hash or compose file (the VM page
  says when that couldn't happen yet); destroying the VM deletes it. The portal
  only ever deletes its own seed ISOs. Template build keys removed from every
  template.
- Windows VMs (Proxmox VE): Windows takes no password hash, so the Administrator
  password is in plain text on the seed ISO until the VM reports its first boot,
  when the seed is replaced; anyone who can read the ISO storage can read it
  until then (one more reason to keep that storage to the portal). The guest
  script deletes its own copies. The portal never stores the password. Remote
  Desktop (with NLA) and SSH are open; WinRM is off. Templates keep no SSH host
  keys, so each VM makes its own.
- Container: non-root user; tool downloads verified against publishers'
  signatures. The shipped `compose.yaml` drops every Linux capability except
  `NET_RAW` (ping); run it another way and set the same `cap_drop` and `cap_add`.
- Backups always encrypted (age: passphrase or public keys); nothing in them is
  trusted on restore:
  - **Archive:** an allowlist of paths, no links or devices, size and count
    limits, and per-file checksums.
  - **Database:** rows are validated with the UI's own rules and imported into a
    fresh database; a SQLite file from a backup is never opened.
  - **OpenTofu state:** limited to the portal's own module for the state's
    platform. An imported VM's id must match that VM on its backend, in the
    backend's datacenter and folder (or pool), and the VM must be one vm-portal
    created.
  - **Backends:** checked like the Settings page checks them; their secrets are
    re-encrypted with the target's own key, so the encryption key is never in a
    backup.
  - **Afterwards:** a full restore ends every session (new session epoch), even
    with `SECRET_KEY` set in the environment.
  - **Uploads:** an opened backup stays in memory only, bound to the admin's
    session, for 15 minutes. Uploads are size-checked before parsing.
- One portal process per data directory (file lock); the command-line restore
  refuses to run while the portal is up.
- Audit log of logins, settings, user, VM and image changes, backups and restores.
