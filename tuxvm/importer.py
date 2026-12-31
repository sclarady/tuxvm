# SPDX-License-Identifier: GPL-3.0-or-later
"""Brings machines in from VirtualBox, VMware, appliances, loose disks and Tux VM backups.

The original files are only read, never changed.
"""
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

from . import core

GB = core.GB
DISK_FORMATS = {".vdi": "vdi", ".vmdk": "vmdk", ".vhd": "vpc", ".vhdx": "vhdx",
                ".qcow2": "qcow2", ".img": "raw", ".raw": "raw"}
PICK_FILTER = ("Machines and disks (*.vbox *.vmx *.ova *.ovf *.tuxvm *.vdi *.vmdk *.vhd "
               "*.vhdx *.qcow2 *.img);;All files (*)")
ESP = "28732ac11ff8d211ba4b00a0c93ec93b"          # EFI system partition, as stored on disk


class Found(dict):
    """What a file turned out to hold. Keys: kind, source, name, os, memory_mb, cpus,
    firmware ('uefi', 'bios' or None for "work it out"), disk, disk_format, member,
    size, notes, problem."""


def local(tag):
    return tag.rsplit("}", 1)[-1]


def attr(element, name):
    for key, value in element.attrib.items():
        if local(key) == name:
            return value
    return None


def guess_os(*texts):
    text = " ".join(t for t in texts if t).lower()
    if "libernt" in text:
        return "libernt"
    if re.search(r"win(dows)?[ _-]?11", text):
        return "win11"
    if re.search(r"win(dows)?[ _-]?(10|9|8|81|2016|2019|2022)", text):
        return "win10"
    if "win" in text:
        return "other"
    return "linux"


def disk_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def running_in(names):
    """True when VirtualBox or VMware seems to have this machine open right now."""
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            line = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        if re.search(r"VirtualBoxVM|VBoxHeadless|vmware-vmx", line) and \
                any(n and n in line for n in names):
            return True
    return False


# ---------------------------------------------------------------- reading each kind

def read_vbox(path):
    root = ET.parse(path).getroot()
    machine = next(e for e in root.iter() if local(e.tag) == "Machine")
    folder = Path(path).parent
    disks, children = {}, set()
    for e in machine.iter():
        if local(e.tag) == "HardDisk":
            disks[e.get("uuid")] = e
            for child in e:
                if local(child.tag) == "HardDisk":
                    children.add(child.get("uuid"))
    attached = None
    for e in machine.iter():
        if local(e.tag) == "AttachedDevice" and e.get("type") == "HardDisk":
            image = next((i for i in e if local(i.tag) == "Image"), None)
            if image is not None:
                attached = image.get("uuid")
                break
    find = {local(e.tag): e for e in machine.iter()}
    memory = int(find["Memory"].get("RAMSize", 0)) if "Memory" in find else 0
    cpus = int(find["CPU"].get("count", 1)) if "CPU" in find else 1
    firmware = "uefi" if "EFI" in (find["Firmware"].get("type", "") if "Firmware" in find
                                   else "") else "bios"
    found = Found(kind="VirtualBox", source=str(path), name=machine.get("name"),
                  os=guess_os(machine.get("OSType")), memory_mb=memory, cpus=cpus,
                  firmware=firmware, notes=[], problem="")
    if attached is None or attached not in disks:
        found["problem"] = "This machine has no hard disk to import."
        return found
    disk = disks[attached]
    if attached in children or "Snapshot" in find:
        found["problem"] = ("This machine has snapshots in VirtualBox. Tux VM can't read "
                            "those yet. In VirtualBox, delete its snapshots (this keeps the "
                            "machine as it is now), then import it again.")
    location = folder / disk.get("location", "")
    found.update(disk=str(location), disk_format=disk.get("format", "VDI").lower(),
                 size=disk_size(location))
    if found["disk_format"] not in ("vdi", "vmdk", "vhd", "vpc"):
        found["problem"] = f"Tux VM can't read {found['disk_format'].upper()} disks yet."
    if found["disk_format"] == "vhd":
        found["disk_format"] = "vpc"
    if running_in([machine.get("name"), machine.get("uuid", "").strip("{}")]):
        found["problem"] = "This machine is running in VirtualBox. Shut it down there first."
    found["notes"].append("Inside the machine, uninstall the VirtualBox Guest Additions, then "
                          "add Tux VM's guest tools.")
    return found


def read_vmx(path):
    keys = {}
    for line in Path(path).read_text(errors="replace").splitlines():
        m = re.match(r'\s*([\w:.]+)\s*=\s*"(.*)"\s*$', line)
        if m:
            keys[m.group(1).lower()] = m.group(2)
    disk = None
    for key in sorted(keys):
        m = re.fullmatch(r"((?:scsi|sata|nvme|ide)\d+:\d+)\.filename", key)
        if m and keys[key].lower().endswith(".vmdk") and \
                keys.get(m.group(1) + ".devicetype", "disk") != "cdrom-image":
            disk = keys[key]
            break
    found = Found(kind="VMware", source=str(path), name=keys.get("displayname") or
                  Path(path).stem, os=guess_os(keys.get("guestos")),
                  memory_mb=int(keys.get("memsize", "0") or 0),
                  cpus=int(keys.get("numvcpus", "1") or 1),
                  firmware="uefi" if keys.get("firmware") == "efi" else "bios",
                  notes=["Inside the machine, uninstall VMware Tools, then add Tux VM's "
                         "guest tools."], problem="")
    if not disk:
        found["problem"] = "This machine has no hard disk to import."
        return found
    location = Path(path).parent / disk
    found.update(disk=str(location), disk_format="vmdk", size=sum(
        disk_size(p) for p in location.parent.glob(location.stem + "*.vmdk")))
    if running_in([str(path)]):
        found["problem"] = "This machine is running in VMware. Shut it down there first."
    return found


def read_ovf(text, source, kind):
    root = ET.fromstring(text)
    found = Found(kind=kind, source=str(source), name=None, os="linux", memory_mb=0, cpus=1,
                  firmware="bios", notes=[], problem="")
    files, disk_file = {}, None
    os_hint = []
    for e in root.iter():
        tag = local(e.tag)
        if tag == "File":
            files[attr(e, "id")] = attr(e, "href")
        elif tag == "Disk" and disk_file is None:
            disk_file = attr(e, "fileRef")
        elif tag == "VirtualSystem" and found["name"] is None:
            found["name"] = attr(e, "id")
        elif tag == "Name" and found["name"] is None and e.text:
            found["name"] = e.text.strip()
        elif tag == "OperatingSystemSection":
            os_hint += [attr(e, "osType") or "", " ".join(e.itertext())]
        elif tag == "OSType" and e.text:
            os_hint.append(e.text)
        elif tag == "Firmware" and "EFI" in (e.get("type") or ""):
            found["firmware"] = "uefi"
        elif tag == "Config" and attr(e, "key") == "firmware" and attr(e, "value") == "efi":
            found["firmware"] = "uefi"
        elif tag == "Item":
            values = {local(c.tag): (c.text or "").strip() for c in e}
            amount = values.get("VirtualQuantity", "")
            if values.get("ResourceType") == "3" and amount.isdigit():
                found["cpus"] = int(amount)
            elif values.get("ResourceType") == "4" and amount.isdigit():
                unit = values.get("AllocationUnits", "byte * 2^20").replace(" ", "").lower()
                found["memory_mb"] = int(amount) * (1024 if "2^30" in unit or "giga" in unit
                                                    else 1)
    found["os"] = guess_os(*os_hint)
    href = files.get(disk_file)
    if not href:
        found["problem"] = "This appliance has no hard disk to import."
    found["member"] = href
    found["notes"].append("Inside the machine, uninstall the VirtualBox Guest Additions or "
                          "VMware Tools, then add Tux VM's guest tools.")
    return found


def read_ova(path):
    with tarfile.open(path) as tar:
        names = tar.getnames()
        ovf = next((n for n in names if n.lower().endswith(".ovf")), None)
        if not ovf:
            raise core.VMError("This doesn't look like an appliance (.ova): it has no .ovf "
                               "description inside.")
        found = read_ovf(tar.extractfile(ovf).read(), path, "appliance")
        member = found.get("member")
        if member and member in names:
            found.update(size=tar.getmember(member).size, disk_format="vmdk")
        elif member:
            found["problem"] = "The appliance's disk is missing from the file."
    return found


def read_ovf_file(path):
    found = read_ovf(Path(path).read_bytes(), path, "appliance")
    if found.get("member"):
        disk = Path(path).parent / found.pop("member")
        found.update(disk=str(disk), disk_format="vmdk", size=disk_size(disk))
    return found


def read_backup(path):
    with tarfile.open(path) as tar:
        try:
            info = json.loads(tar.extractfile("tuxvm-backup.json").read())
            cfg = info["machine"]
            size = sum(m.size for m in tar.getmembers())
        except (KeyError, ValueError, AttributeError, TypeError) as e:
            raise core.VMError("This isn't a Tux VM backup, or it's damaged.") from e
    return Found(kind="backup", source=str(path), name=cfg.get("name") or Path(path).stem,
                 os=cfg.get("os", "linux"), memory_mb=cfg.get("memory_mb", 0),
                 cpus=cfg.get("cpus", 1), firmware=None, size=size, notes=[], problem="")


def read_disk(path):
    fmt = DISK_FORMATS[Path(path).suffix.lower()]
    name = Path(path).stem.replace("_", " ").replace("-", " ").strip() or "Imported machine"
    return Found(kind="disk", source=str(path), name=name, os=guess_os(Path(path).name),
                 memory_mb=0, cpus=0, firmware=None, disk=str(path), disk_format=fmt,
                 size=disk_size(path), notes=["Check the system type below: a disk on its "
                                              "own doesn't say what's on it."], problem="")


def inspect(path):
    """Work out what a chosen file holds. Raises VMError if it isn't something we read."""
    suffix = Path(path).suffix.lower()
    readers = {".vbox": read_vbox, ".vmx": read_vmx, ".ova": read_ova, ".ovf": read_ovf_file,
               ".tuxvm": read_backup}
    try:
        if suffix in readers:
            found = readers[suffix](path)
        elif suffix in DISK_FORMATS:
            found = read_disk(path)
        else:
            raise core.VMError("Tux VM can't import this kind of file. Choose a VirtualBox "
                               "machine (.vbox), a VMware machine (.vmx), an appliance (.ova), "
                               "a disk (.vdi, .vmdk) or a Tux VM backup (.tuxvm).")
    except (OSError, ET.ParseError, tarfile.TarError, StopIteration, ValueError) as e:
        raise core.VMError(f"Couldn't read that file: {e}") from e
    found["name"] = (found.get("name") or Path(path).stem).strip()
    if found.get("disk") and not os.path.exists(found["disk"]) and not found["problem"]:
        found["problem"] = f"The machine's disk file is missing:\n{found['disk']}"
    return found


# ---------------------------------------------------------------- start-up method

def detect_firmware(disk):
    """'uefi' if the disk is set up to start the modern way, otherwise 'bios'."""
    with tempfile.TemporaryDirectory() as tmp:
        head = Path(tmp) / "head"
        try:
            subprocess.run(["qemu-img", "dd", "-U", "-f", "qcow2", "-O", "raw", "bs=512",
                            "count=34", f"if={disk}", f"of={head}"],
                           capture_output=True, timeout=30)
            out = head.read_bytes()
        except (OSError, subprocess.TimeoutExpired):
            return "bios"
    if len(out) < 34 * 512 or out[512:520] != b"EFI PART":
        return "bios"                                   # old-style partition table
    start = int.from_bytes(out[512 + 72:512 + 80], "little")
    if start != 2:
        return "uefi"                                   # unusual, but GPT means UEFI
    entries = out[1024:34 * 512]
    for i in range(0, len(entries), 128):
        if entries[i:i + 16].hex() == ESP:
            return "uefi"
    return "bios"                                       # GPT started by BIOS (bios_grub)


# ---------------------------------------------------------------- doing the import

def space_needed(found):
    size = found.get("size") or 0
    return size * 2 if found["kind"] == "appliance" and found.get("member") else size


def convert(src, fmt, dst, progress=None, cancelled=None):
    proc = subprocess.Popen(["qemu-img", "convert", "-p", "-f", fmt, "-O", "qcow2", str(src),
                             str(dst)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, bufsize=1)
    piece = ""
    try:
        while True:
            ch = proc.stdout.read(1)
            if not ch:
                break
            if ch in "\r\n":
                m = re.search(r"\(([\d.]+)/100%\)", piece)
                if m and progress:
                    progress(float(m.group(1)) / 100)
                piece = ""
            else:
                piece += ch
            if cancelled and cancelled():
                proc.kill()
                raise core.Cancelled()
        if proc.wait():
            raise core.VMError("Couldn't convert the disk: "
                               + (proc.stderr.read().strip() or "unknown error"))
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()


def run_import(found, name, os_type, memory_mb, cpus, progress=None, cancelled=None):
    """Make a new Tux VM machine from what inspect() found. Returns the Machine."""
    if found["problem"]:
        raise core.VMError(found["problem"])
    here = core.data_dir()
    while not here.exists():                            # first machine: folder not made yet
        here = here.parent
    free = shutil.disk_usage(here).free
    if space_needed(found) > free:
        raise core.VMError(f"There isn't enough free space. This needs about "
                           f"{space_needed(found) / GB:.0f} GB, and {free / GB:.0f} GB is free.")
    if found["kind"] == "backup":
        return open_backup(found, name, memory_mb, cpus, progress, cancelled)
    core.data_dir().mkdir(parents=True, exist_ok=True)
    folder = core.new_machine_folder()
    try:
        disk = folder / "disk.qcow2"
        source = found.get("disk")
        if found["kind"] == "appliance" and found.get("member"):
            # The disk is packed inside the .ova: unpack it first (counts as half).
            with tarfile.open(found["source"]) as tar:
                member = tar.getmember(found["member"])
                source = folder / "unpacked.vmdk"
                with tar.extractfile(member) as fin, open(source, "wb") as fout:
                    done = 0
                    while chunk := fin.read(16 * 1024 * 1024):
                        if cancelled and cancelled():
                            raise core.Cancelled()
                        fout.write(chunk)
                        done += len(chunk)
                        if progress:
                            progress(done / max(member.size, 1) / 2)
            half = (lambda f: progress(0.5 + f / 2)) if progress else None
            convert(source, "vmdk", disk, half, cancelled)
            Path(source).unlink()
        else:
            convert(source, found["disk_format"], disk, progress, cancelled)
        firmware = found["firmware"] or detect_firmware(disk)
        cfg = dict(core.Machine.DEFAULTS, name=core.free_name(name), os=os_type,
                   memory_mb=memory_mb, cpus=cpus, disk=str(disk),
                   bios=firmware != "uefi", compat_disk=True,
                   shared_folder=str(core.default_share()))
        (folder / "machine.json").write_text(json.dumps(cfg, indent=2))
        vm = core.Machine(folder)
        if vm.uefi:
            vm._fresh_firmware()
        return vm
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def open_backup(found, name, memory_mb, cpus, progress=None, cancelled=None):
    folder = core.new_machine_folder()
    try:
        with tarfile.open(found["source"]) as tar:
            info = json.loads(tar.extractfile("tuxvm-backup.json").read())
            members = [m for m in tar.getmembers() if m.name != "tuxvm-backup.json"]
            total = sum(m.size for m in members) or 1
            done = 0
            for m in members:
                parts = PurePosixPath(m.name).parts
                if m.name.startswith("/") or ".." in parts or not (m.isfile() or m.isdir()):
                    raise core.VMError("This backup contains something unexpected and "
                                       "wasn't opened.")
                target = folder.joinpath(*parts)
                if m.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(m) as fin, open(target, "wb") as fout:
                    while chunk := fin.read(16 * 1024 * 1024):
                        if cancelled and cancelled():
                            raise core.Cancelled()
                        fout.write(chunk)
                        done += len(chunk)
                        if progress:
                            progress(done / total)
        if not (folder / "disk.qcow2").exists():
            raise core.VMError("This backup has no disk in it.")
        cfg = dict(core.Machine.DEFAULTS)
        cfg.update({k: v for k, v in info["machine"].items() if k in cfg})
        cfg.update(name=core.free_name(name), memory_mb=memory_mb, cpus=cpus,
                   disk=str(folder / "disk.qcow2"), graphics_on=False, boot_disc=False)
        (folder / "machine.json").write_text(json.dumps(cfg, indent=2))
        return core.Machine(folder)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
