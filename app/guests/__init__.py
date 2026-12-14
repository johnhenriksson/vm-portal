"""Guest drivers: how a VM cloned from a template gets configured.

The image manifest's `guest:` names the driver. A driver turns a VMRequest into the
Terraform variables for the clone (the seed's metadata and user-data) and says which
create-VM options it supports.
"""
from typing import Callable, Protocol

from .cloudbaseinit import CloudbaseInit
from .cloudinit import CloudInit


class GuestDriver(Protocol):
    name: str
    label: str
    supports_static_ip: bool
    supports_console_password: bool
    supports_compose: bool
    needs_admin_password: bool      # the create form asks for an Administrator password
    needs_mac: bool                 # the platform must give the VM a known MAC (VMRequest.mac)
    max_name: int                   # longest VM name (Windows: 15, the NetBIOS limit)
    platforms: tuple[str, ...] | None   # backend types it works on; None: all
    login_user: str | None          # fixed login user, or None: the image definition's
    # A file in the guest that is there once the seed has been read (None: the guest agent
    # answering is enough). The seed with the secrets is replaced only then.
    seed_used_path: str | None

    def tfvars(self, req) -> dict[str, str]:
        """`metadata` and `userdata` for the clone."""
        ...

    def clean_userdata(self) -> str:
        """The user-data the seed keeps after the first boot."""
        ...

    def first_boot(self, read: Callable[[str], str | None]):
        """The first boot's outcome (firstboot.Result) from files in the guest, or None yet."""
        ...


DRIVERS: dict[str, GuestDriver] = {d.name: d for d in (CloudInit(), CloudbaseInit())}
DEFAULT = "cloud-init"  # for templates that don't come from an image definition


def get(name: str | None) -> GuestDriver:
    return DRIVERS[name or DEFAULT]


def of_vm(vm: dict) -> GuestDriver:
    """The driver a recorded VM was made with (from its image; cloud-init for others)."""
    from .. import images
    img = images.get(vm["image_id"]) if vm.get("image_id") else None
    return get(img.manifest.guest if img and img.usable else None)


def works_on(driver: GuestDriver, platform: str) -> bool:
    return driver.platforms is None or platform in driver.platforms
