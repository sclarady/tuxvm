# SPDX-License-Identifier: GPL-3.0-or-later
"""Finds USB drives and opens one for a machine to start from. Contains no GUI code.

The drive is opened by UDisks, the service file managers use, which asks for the
password itself. Tux VM never runs as root and never changes the drive's permissions.
"""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from . import core

SYSTEM = ("/boot", "/home", "/usr", "/var", "/opt", "/srv", "/etc", "/snap")
WAIT = 5 * 60 * 1000                                    # time to type a password, in ms


@dataclass(frozen=True)
class Drive:
    path: str
    label: str
    size: int
    serial: str = ""
    locked: bool = False                                # has its write-protect switch on
    mounts: list = field(default_factory=list, compare=False)

    @property
    def size_text(self):
        if self.size >= 10 ** 12:
            return f"{self.size / 10 ** 12:.1f} TB"
        gb = self.size / 10 ** 9
        return f"{gb:.0f} GB" if gb >= 1 else f"{self.size / 10 ** 6:.0f} MB"


def _mounts(entry):
    found = [(entry["path"], m) for m in entry.get("mountpoints") or [] if m]
    for child in entry.get("children") or []:
        found += _mounts(child)
    return found


def _system(place):
    return (place == "/" or place.startswith("[")
            or any(place == s or place.startswith(s + "/") for s in SYSTEM))


def drives():
    """USB drives that are plugged in. Never internal drives, or one Linux runs from."""
    # NAME is what makes lsblk put each partition inside its drive.
    out = core.run_tool(["lsblk", "--json", "--bytes", "--output",
                         "NAME,PATH,TYPE,TRAN,SIZE,VENDOR,MODEL,SERIAL,RO,MOUNTPOINTS"])
    devices = json.loads(out)["blockdevices"]
    if any(d["type"] == "part" for d in devices):       # can't tell what's in use, so stop
        raise core.VMError("Couldn't tell which drives are in use on this PC.")
    found = []
    for d in devices:
        mounts = _mounts(d)
        if (d["type"] != "disk" or d["tran"] != "usb" or not d["size"]
                or any(_system(place) for _, place in mounts)):
            continue
        words = f"{d['vendor'] or ''} {d['model'] or ''}".replace("_", " ").split()
        found.append(Drive(d["path"], " ".join(words) or "USB drive", int(d["size"]),
                           d["serial"] or "", bool(d["ro"]), mounts))
    return found


def open_drive(drive, write, needed):
    """Release the drive from this PC and open it. Returns a file descriptor.

    needed: files the machine uses, which must not be on the drive.
    """
    now = next((d for d in drives() if d == drive), None)
    if not now:
        raise core.VMError(f"{drive.label} isn't plugged in any more. Plug it in and choose "
                           "it again.")
    for _, place in now.mounts:
        for f in filter(None, needed):
            if Path(os.path.realpath(f)).is_relative_to(os.path.realpath(place)):
                raise core.VMError(f"This machine uses a file on that drive, so it can't "
                                   f"start from it:\n{f}")
    for part in dict.fromkeys(part for part, _ in now.mounts):
        _call(part, "Filesystem", "Unmount", [{}])
    # O_EXCL: refused if anything still uses the drive, and this PC can't open the drive
    # again until the machine is off.
    reply = _call(now.path, "Block", "OpenDevice",
                  ["rw" if write else "r", {"flags": os.O_EXCL}])
    return _take(reply)


def _take(reply):
    return os.dup(reply[0].fileDescriptor())


def _call(device, interface, method, arguments):
    from PyQt6.QtDBus import QDBus, QDBusConnection, QDBusMessage
    service = "org.freedesktop.UDisks2"
    # /dev/mapper names are links to the real device, which is what UDisks calls it.
    node = os.path.basename(os.path.realpath(device))
    message = QDBusMessage.createMethodCall(
        service, f"/org/freedesktop/UDisks2/block_devices/{node}", f"{service}.{interface}",
        method)
    message.setArguments(arguments)
    reply = QDBusConnection.systemBus().call(message, QDBus.CallMode.Block, WAIT)
    if reply.type() == QDBusMessage.MessageType.ErrorMessage:
        raise core.VMError(_explain(reply.errorName(), reply.errorMessage()))
    return reply.arguments()


def _explain(name, message):
    low = f"{name} {message}".lower()
    if "dismissed" in low:
        return "The password wasn't entered, so the machine wasn't started."
    if "notauthorized" in low:
        return "Permission to use the USB drive wasn't given, so the machine wasn't started."
    if "busy" in low:
        return ("Something on this PC is still using the USB drive. Close any files or "
                "folders open from it, eject it in your file manager, then try again "
                "without unplugging it.")
    if "read-only" in low:
        return "This USB drive can't be changed. Start again with changes turned off."
    if "serviceunknown" in low or "disconnected" in low:
        return "The “udisks2” service isn't running. Reinstall Tux VM to fix this."
    return f"Couldn't open the USB drive.\n\n{message}"
