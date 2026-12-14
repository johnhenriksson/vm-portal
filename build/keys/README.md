# Release signing keys

The Dockerfile verifies downloaded tools and Packer plugins against their publishers'
signed `SHA256SUMS`, using only these keys. HashiCorp's key also signs the Proxmox
plugin; each plugin must be signed by its own publisher's key, not just any key here:

| File | Publisher | Primary key fingerprint | Source |
|---|---|---|---|
| `hashicorp.asc` | HashiCorp (Packer) | `C874 011F 0AB4 0511 0D02 1055 3436 5D94 72D7 468F` | https://www.hashicorp.com/.well-known/pgp-key.txt |
| `opentofu.asc` | OpenTofu | `E3E6 E43D 84CB 852E ADB0 051D 0C0A F313 E5FD 9F80` | https://get.opentofu.org/opentofu.asc |
| `broadcom-packer-plugins.asc` | Broadcom (Packer vSphere plugin) | `35A7 8567 9DBC D9EC 5380 63E5 1417 BA83 3615 A23D` | https://keys.openpgp.org (fingerprint published in the plugin's `docs-site/extra/community/release-verification.md`) |

The build fails if any fingerprint changes. When a publisher rotates its key,
download the new one from the source above, compare the fingerprint with the
publisher's documentation, and update both this table and the Dockerfile.
