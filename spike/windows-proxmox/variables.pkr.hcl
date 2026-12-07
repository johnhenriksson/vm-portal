# Proxmox connection and placement: the same names the portal passes (images/README.md).
variable "proxmox_url" { type = string }
variable "proxmox_token_id" { type = string }
variable "proxmox_token_secret" {
  type      = string
  sensitive = true
}
variable "proxmox_node" { type = string }
variable "proxmox_storage" { type = string }
variable "proxmox_iso_storage" { type = string }
variable "proxmox_bridge" {
  type    = string
  default = "vmbr0"
}
variable "proxmox_pool" {
  type    = string
  default = ""
}
variable "proxmox_vlan" {
  type    = string
  default = ""
}

variable "template_prefix" {
  type    = string
  default = "spike-ws2025"
}
variable "vm_cpu_num" {
  type    = number
  default = 2
}
variable "vm_mem_size" {
  type    = number
  default = 4096
}
variable "vm_disk_size" {
  type        = number
  default     = 40960
  description = "MB. Windows Server 2025 with Desktop Experience needs about 32 GB."
}

variable "iso_file" {
  type        = string
  description = "The admin's Windows Server 2025 ISO on the ISO storage, e.g. local:iso/<file>.iso"
}
variable "virtio_iso_file" {
  type        = string
  description = "The admin's virtio-win ISO on the ISO storage (Proxmox recommends 0.1.302 as of 2026-12)"
}
variable "virtio_os_dir" {
  type        = string
  default     = "2k25"
  description = "The virtio-win folder for this Windows version (2k25, 2k22). Only one: Setup fails with 0x80070103 when it's offered two versions of a driver."
  validation {
    condition     = can(regex("^(2k25|2k22|2k19|w11|w10)$", var.virtio_os_dir))
    error_message = "One of 2k25, 2k22, 2k19, w11, w10."
  }
}
variable "image_index" {
  type        = number
  default     = 2
  description = "Image in install.wim: on the evaluation ISO 1/2 = Standard Core/Desktop, 3/4 = Datacenter Core/Desktop. Check with `dism /Get-WimInfo` for other media."
}
variable "product_key" {
  type        = string
  default     = ""
  sensitive   = true
  description = "Empty for evaluation and volume media. Never commit one."
  validation {
    condition     = var.product_key == "" || can(regex("^[A-Z0-9]{5}(-[A-Z0-9]{5}){4}$", var.product_key))
    error_message = "A product key looks like XXXXX-XXXXX-XXXXX-XXXXX-XXXXX."
  }
}
variable "secure_boot" {
  type    = bool
  default = false
}

variable "ui_language" {
  type        = string
  default     = "en-US"
  description = "Must be a language the ISO has."
  validation {
    condition     = can(regex("^[a-z]{2,3}-[A-Z]{2}$", var.ui_language))
    error_message = "Use a language tag like en-US."
  }
}
variable "input_locale" {
  type        = string
  default     = "en-US"
  description = "Keyboard, e.g. en-US, sv-SE, de-DE."
  validation {
    condition     = can(regex("^[a-z]{2,3}-[A-Z]{2}$", var.input_locale))
    error_message = "Use a locale like sv-SE."
  }
}
variable "user_locale" {
  type    = string
  default = "en-US"
  validation {
    condition     = can(regex("^[a-z]{2,3}-[A-Z]{2}$", var.user_locale))
    error_message = "Use a locale like sv-SE."
  }
}
variable "timezone" {
  type        = string
  default     = "UTC"
  description = "A Windows time zone id (tzutil /l), e.g. W. Europe Standard Time."
  validation {
    condition     = can(regex("^[A-Za-z0-9 .()+-]{1,64}$", var.timezone))
    error_message = "Use a Windows time zone id."
  }
}

variable "ssh_private_key_file" { type = string }
variable "ssh_authorized_keys" {
  type        = list(string)
  description = "Public keys for Administrator during the build (one must match ssh_private_key_file). Removed at the end."
  validation {
    condition     = length(var.ssh_authorized_keys) > 0 && alltrue([for k in var.ssh_authorized_keys : can(regex("^(ssh-(ed25519|rsa)|ecdsa-sha2-nistp(256|384|521)) [A-Za-z0-9+/=]+( [^\\n]*)?$", k))])
    error_message = "Set at least one OpenSSH public key."
  }
}

# Cloudbase-Init (Apache-2.0), downloaded by the build VM from the GitHub release and checked.
variable "cloudbase_init_version" {
  type    = string
  default = "1.1.9"
  validation {
    condition     = can(regex("^[0-9]+\\.[0-9]+\\.[0-9]+$", var.cloudbase_init_version))
    error_message = "A version like 1.1.9."
  }
}
variable "cloudbase_init_sha256" {
  type        = string
  default     = "ffbf80515a7311ed00800276a6af7aab23b41d7acf13e79ce3d2d56844f638f7"
  description = "SHA-256 of CloudbaseInitSetup_<version>_x64.msi (GitHub's asset digest for 1.1.9)."
  validation {
    condition     = can(regex("^[0-9a-f]{64}$", var.cloudbase_init_sha256))
    error_message = "64 lowercase hex digits."
  }
}
