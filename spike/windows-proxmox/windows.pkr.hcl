# SPIKE, not an image definition yet: Windows Server 2025 template on Proxmox VE.
# Answers the questions in README.md before we build images/windows-server-2025/ and the
# cloudbase-init guest driver. Nothing here ships: Windows media, keys and virtio-win drivers
# are the admin's own (on the Proxmox ISO storage); Cloudbase-Init (Apache-2.0) is downloaded
# by the build VM from its GitHub release and checked against a pinned SHA-256.

packer {
  required_plugins {
    proxmox = {
      source  = "github.com/hashicorp/proxmox"
      version = "~> 1.2"
    }
  }
}

locals {
  vm_name = "${var.template_prefix}-${formatdate("YYYYMMDD-hhmm", timestamp())}"
  # Random per build, only used by Windows Setup and the one automatic logon that installs
  # the drivers, the guest agent and sshd. Packer logs in with an SSH key; cleanup.ps1
  # replaces this password with one that never leaves the VM before sysprep.
  # uuidv4: lowercase, digits and '-' (3 of Windows' 4 complexity classes), and XML-safe.
  build_password = uuidv4()
}

source "proxmox-iso" "windows" {
  proxmox_url              = var.proxmox_url
  username                 = var.proxmox_token_id
  token                    = var.proxmox_token_secret
  insecure_skip_tls_verify = false # pass the PVE CA as SSL_CERT_FILE instead (README)
  node                     = var.proxmox_node
  pool                     = var.proxmox_pool != "" ? var.proxmox_pool : null

  vm_name              = local.vm_name
  template_name        = local.vm_name
  template_description = "Windows Server 2025 (SPIKE). Built ${formatdate("YYYY-MM-DD", timestamp())} by vm-portal spike/windows-proxmox"

  # Proxmox's type for Windows 11 / Server 2022 / 2025.
  os       = "win11"
  machine  = "q35"
  cpu_type = "host" # as the portal's clone module does
  cores    = var.vm_cpu_num
  memory   = var.vm_mem_size

  scsi_controller = "virtio-scsi-single"
  qemu_agent      = true
  cloud_init      = false

  bios = "ovmf"
  efi_config {
    efi_storage_pool = var.proxmox_storage
    efi_type         = "4m"
    # Secure Boot with Microsoft's keys. Open question: do the attestation-signed virtio
    # drivers load on Windows *Server* with Secure Boot on? Try true once false works.
    pre_enrolled_keys = var.secure_boot
  }

  disks {
    type         = "scsi"
    disk_size    = "${ceil(var.vm_disk_size / 1024)}G"
    storage_pool = var.proxmox_storage
    discard      = true
    io_thread    = true
  }

  network_adapters {
    bridge   = var.proxmox_bridge
    model    = "virtio"
    vlan_tag = var.proxmox_vlan
  }

  boot_iso {
    type     = "ide"
    iso_file = var.iso_file
    unmount  = true
  }

  # The admin's virtio-win ISO (drivers + qemu-guest-agent): Setup needs vioscsi to see the
  # disk and NetKVM for the network (autounattend's DriverPaths).
  additional_iso_files {
    type     = "ide"
    iso_file = var.virtio_iso_file
    unmount  = true
  }

  # Our own files. Packer builds this ISO locally (xorriso) and uploads it to the ISO
  # storage for the build only. It holds the random build password (see above).
  additional_iso_files {
    type             = "ide"
    iso_storage_pool = var.proxmox_iso_storage
    unmount          = true
    cd_label         = "PKRSETUP"
    cd_content = {
      "autounattend.xml" = templatefile("${path.root}/files/autounattend.pkrtpl.xml", {
        image_index    = var.image_index
        product_key    = var.product_key
        ui_language    = var.ui_language
        input_locale   = var.input_locale
        user_locale    = var.user_locale
        timezone       = var.timezone
        virtio_os_dir  = var.virtio_os_dir
        build_password = local.build_password
      })
      "build_authorized_keys" = join("\n", var.ssh_authorized_keys)
    }
    cd_files = [
      "${path.root}/scripts/first-logon.ps1",
      "${path.root}/files/cloudbase-init.conf",
      "${path.root}/files/cloudbase-init-unattend.conf",
    ]
  }

  # OVMF: "Press any key to boot from CD or DVD..." waits a few seconds, and when it shows
  # depends on how fast OVMF gets there (a fixed wait missed it). Keep pressing space for
  # 30s. A key also stops the Windows Boot Manager's countdown (the evaluation ISO shows a
  # menu), so finish with Enter, which starts Setup there; once Setup runs, keys do nothing.
  boot_wait    = "1s"
  # Still a race (it missed once in four builds): the real definition should avoid the prompt
  # (the ISO's efisys_noprompt / cdboot_noprompt loader) instead of typing at it. Late keys
  # are not harmless either: Setup's progress screen has Cancel focused.
  boot_command = [join("", [for i in range(70) : "<spacebar><wait500ms>"]), "<wait2s><enter>"]

  # The built-in OpenSSH Server (Windows Server 2025 has it installed, but off), turned on
  # by first-logon.ps1. No WinRM.
  communicator         = "ssh"
  ssh_username         = "Administrator"
  ssh_private_key_file = var.ssh_private_key_file
  ssh_timeout          = "90m"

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
