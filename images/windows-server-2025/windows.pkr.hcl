# Windows Server 2025 (Standard or Datacenter, with Desktop Experience) for vm-portal's
# cloudbase-init guest driver. Proxmox VE only for now (proxmox.pkr.hcl); vSphere needs its
# own spike (VMware Tools, Cloudbase-Init's guestinfo service).
#
# Nothing Microsoft's or Red Hat's ships here: the Windows ISO, its licence and the
# virtio-win ISO are the admin's own, on the Proxmox ISO storage. Cloudbase-Init
# (Apache-2.0) is downloaded by the build VM from its GitHub release and checked against
# the SHA-256 pinned in variables.pkr.hcl.

packer {
  required_plugins {
    proxmox = {
      source  = "github.com/hashicorp/proxmox"
      version = "~> 1.2"
    }
  }
}

locals {
  vm_name = var.vm_name != "" ? var.vm_name : "${var.template_prefix}-${formatdate("YYYYMMDD-hhmm", timestamp())}"
  # Random per build, only used by Windows Setup and the one automatic logon that installs
  # the drivers, the guest agent and sshd. Packer logs in with the portal's SSH key;
  # cleanup.ps1 replaces this password with one that never leaves the VM before sysprep.
  # uuidv4: lowercase, digits and '-' (3 of Windows' 4 complexity classes), and XML-safe.
  build_password = uuidv4()
  # The virtio-win folder for this Windows version. Only one: offered two versions of a
  # driver, Setup stops with 0x80070103.
  virtio_os_dir = "2k25"
}

build {
  sources = ["source.proxmox-iso.windows"]

  provisioner "powershell" {
    environment_vars = [
      "CBI_VERSION=${var.cloudbase_init_version}",
      "CBI_SHA256=${var.cloudbase_init_sha256}",
    ]
    scripts = [
      "${path.root}/scripts/install-cloudbase-init.ps1",
      "${path.root}/scripts/harden.ps1",
    ]
  }

  # Last: removes the build key, resets the build password and generalizes. The Proxmox
  # builder has no shutdown command: it shuts the VM down through the API afterwards.
  provisioner "powershell" {
    scripts = [
      "${path.root}/scripts/cleanup.ps1",
      "${path.root}/scripts/sysprep.ps1",
    ]
  }
}
