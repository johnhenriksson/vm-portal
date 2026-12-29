"""Which datastore a new VM's disk goes on: the space rule and the "Automatic" choice.

Platforms report the datastores a backend allows (Platform.datastores); this decides,
the same way on every platform, which of them can take a disk of a given size, and which
one "Automatic" means. A full datastore stops every VM on it, not just the new one, and
thin provisioning lets a datastore promise more than it has; so a disk needs its full size
free plus some room to spare, and the free space is asked afresh when a VM is created.
"""
from __future__ import annotations

import math

from .platforms.base import Datastore

AUTO = "auto"           # the form's value for "Automatic"
SPARE_GB = 5            # at least this much stays free after a new disk ...
SPARE_PERCENT = 5       # ... or this much of the datastore, whichever is more
NEARLY_FULL = 85        # percent used from which a datastore is "nearly full"


def spare_gb(ds: Datastore) -> int:
    return max(SPARE_GB, math.ceil(ds.capacity_gb * SPARE_PERCENT / 100))


def room_gb(ds: Datastore) -> int:
    """The biggest new disk the datastore takes (0 when it takes none)."""
    return max(0, ds.free_gb - spare_gb(ds))


def fits(ds: Datastore, disk_gb: int) -> bool:
    return disk_gb <= room_gb(ds)


def used_after(ds: Datastore, disk_gb: int) -> int:
    """Percent used once a disk of this size is on it."""
    if not ds.capacity_gb:
        return 100
    return min(100, math.ceil(100 * (ds.capacity_gb - ds.free_gb + disk_gb) / ds.capacity_gb))


def most_free(stores: list[Datastore], disk_gb: int) -> Datastore | None:
    """What "Automatic" picks: the datastore with the most free space that takes the disk
    (on a tie, the one listed first: the default before the others)."""
    fitting = [ds for ds in stores if fits(ds, disk_gb)]
    return max(fitting, key=lambda ds: ds.free_gb) if fitting else None


def usage(free_gb: int, capacity_gb: int) -> int:
    """Percent used, 0-100 (0 when the capacity is unknown)."""
    if not capacity_gb:
        return 0
    return max(0, min(100, round(100 * (capacity_gb - free_gb) / capacity_gb)))


def row(name: str, *, free_gb: int | None, capacity_gb: int | None, detail: str, checked: bool,
        default: bool = False, missing: str = "", note: str = "", label: str = "", room: int | None = None,
        disabled: bool = False) -> dict:
    """One datastore in a list of them (settings checklist, create form; the _fields.html
    stores macro): its space and what it is. missing: why it can't be used (it isn't
    there); note: a caveat; room: the biggest disk it takes (the create form greys it out
    for bigger ones); label: shown instead of the name."""
    known = capacity_gb is not None and free_gb is not None
    used = usage(free_gb, capacity_gb) if known else None
    return {"name": name, "label": label or name, "free_gb": free_gb, "capacity_gb": capacity_gb, "used": used,
            "detail": detail, "checked": checked, "default": default, "missing": missing, "note": note,
            "full": used is not None and used >= NEARLY_FULL, "room": room, "disabled": disabled}


def too_small(ds: Datastore, disk_gb: int) -> str:
    return (f"{ds.name} has {ds.free_gb:,} GB free: too little for a {disk_gb:,} GB disk, which needs "
            f"{disk_gb + spare_gb(ds):,} GB (the disk and {spare_gb(ds):,} GB to spare)")


def choose(stores: list[Datastore], choice: str, disk_gb: int, *, default: str, where: str = "",
           noun: str = "datastore") -> Datastore:
    """The datastore a create goes on. choice: AUTO, a datastore's name, or "" for the
    backend's default. stores: the allowed ones as the platform reports them now. noun:
    what the platform calls them (Platform.DATASTORE_LABEL). Raises ValueError with a
    message for the user."""
    at = f" {where}" if where else ""
    if choice == AUTO:
        ds = most_free(stores, disk_gb)
        if ds is None:
            if not stores:
                raise ValueError(f"No {noun}{at} can take VMs right now")
            biggest = max(stores, key=room_gb)
            raise ValueError(f"No {noun}{at} has room for a {disk_gb:,} GB disk: the most a new disk can have "
                             f"is {room_gb(biggest):,} GB, on {biggest.name}")
        return ds
    name = choice or default
    ds = next((d for d in stores if d.name == name), None)
    if ds is None:
        raise ValueError(f"{noun.capitalize()} {name!r} isn't available{at} right now")
    if not fits(ds, disk_gb):
        others = [d.name for d in stores if d is not ds and fits(d, disk_gb)]
        raise ValueError(too_small(ds, disk_gb) + (f". Choose another: {', '.join(others)}" if others else ""))
    return ds


def warning(ds: Datastore, disk_gb: int, noun: str = "datastore") -> str:
    """A note for the job log when the datastore ends up nearly full."""
    after = used_after(ds, disk_gb)
    if after < NEARLY_FULL:
        return ""
    return f"{noun.capitalize()} {ds.name} will be about {after} % full with this disk."
