# The Proxmox VE source: q35, UEFI, virtio-scsi and virtio-net, as the clone module expects.

source "proxmox-iso" "windows" {
  proxmox_url              = var.proxmox_url
  username                 = var.proxmox_token_id
  token                    = var.proxmox_token_secret
  insecure_skip_tls_verify = false
  node                     = var.proxmox_node
  pool                     = var.proxmox_pool != "" ? var.proxmox_pool : null

  vm_name              = local.vm_name
  template_name        = local.vm_name
  template_description = "Windows Server 2025. Built ${formatdate("YYYY-MM-DD", timestamp())} by vm-portal (image windows-server-2025)"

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
    # Secure Boot with Microsoft's keys (the spike: virtio-win 0.1.302's drivers are signed
    # by Microsoft's hardware compatibility publisher and load). Clones keep it.
    pre_enrolled_keys = var.secure_boot == "true"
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
    vlan_tag = var.proxmox_vlan # "" = untagged
  }

  boot_iso {
    type     = "ide"
    iso_file = var.iso_url
    unmount  = true
  }

  # The admin's virtio-win ISO (drivers + qemu-guest-agent): Setup needs vioscsi to see the
  # disk and NetKVM for the network (autounattend's DriverPaths).
  additional_iso_files {
    type     = "ide"
    iso_file = var.virtio_iso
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
        virtio_os_dir  = local.virtio_os_dir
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

  # Disk first, then the Windows ISO, and nothing else. Without an order OVMF tried the
  # other CDs and network boot (PXE) first and reached the ISO's prompt after the keys
  # below had stopped ("BdsDxe: No bootable option or device was found"). The empty disk
  # fails at once, so the prompt shows within seconds; after Setup's reboots, and in clones,
  # the installed disk boots and the ISO is never asked again.
  boot = "order=scsi0;ide0"

  # OVMF: "Press any key to boot from CD or DVD..." waits a few seconds. Keep pressing space
  # for 35 s. A key also stops the Windows Boot Manager's countdown (the evaluation ISO
  # shows a menu), so finish with Enter, which starts Setup there. Not typing at all would
  # need the ISO rebuilt with its no-prompt loader (efisys_noprompt).
  boot_wait    = "1s"
  boot_command = [join("", [for i in range(70) : "<spacebar><wait500ms>"]), "<wait2s><enter>"]

  # The built-in OpenSSH Server (Windows Server 2025 has it installed, but off), turned on
  # by first-logon.ps1. No WinRM.
  communicator         = "ssh"
  ssh_username         = "Administrator"
  ssh_private_key_file = var.ssh_private_key_file
  ssh_timeout          = "60m" # Setup and the first logon take about 25 min
}
