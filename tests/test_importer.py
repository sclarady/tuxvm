"""Tests for importing machines. They build small disks with qemu-img."""
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tuxvm import core, importer  # noqa: E402

VBOX = """<?xml version="1.0"?>
<VirtualBox xmlns="http://www.virtualbox.org/" version="1.19-linux">
  <Machine uuid="{{m}}" name="{name}" OSType="{ostype}">
    <MediaRegistry><HardDisks>
      <HardDisk uuid="{{d1}}" location="disk.vdi" format="VDI">{child}</HardDisk>
    </HardDisks></MediaRegistry>
    <Hardware><CPU count="3"/><Memory RAMSize="19095"/>{firmware}</Hardware>
    <StorageControllers><StorageController name="SATA" type="AHCI">
      <AttachedDevice type="HardDisk" port="0" device="0"><Image uuid="{{{disk}}}"/></AttachedDevice>
    </StorageController></StorageControllers>
  </Machine>
</VirtualBox>"""


class ImportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        os.environ["XDG_DATA_HOME"] = str(self.root / "data")
        subprocess.run(["qemu-img", "create", "-q", "-f", "vdi", str(self.root / "disk.vdi"),
                        "64M"], check=True)

    def vbox(self, firmware="", child="", disk="d1", ostype="Ubuntu22_64"):
        path = self.root / "Mint.vbox"
        path.write_text(VBOX.format(name="Linux Mint 2", ostype=ostype, firmware=firmware,
                                    child=child, disk=disk))
        return path

    def test_reads_virtualbox_machine(self):
        found = importer.inspect(self.vbox())
        self.assertEqual((found["kind"], found["name"], found["os"], found["memory_mb"],
                          found["cpus"], found["firmware"], found["problem"]),
                         ("VirtualBox", "Linux Mint 2", "linux", 19095, 3, "bios", ""))
        efi = importer.inspect(self.vbox('<Firmware type="EFI"/>', ostype="Windows11_64"))
        self.assertEqual((efi["firmware"], efi["os"]), ("uefi", "win11"))

    def test_refuses_snapshots(self):
        found = importer.inspect(self.vbox(child='<HardDisk uuid="{d2}" location="x.vdi"/>',
                                           disk="d2"))
        self.assertIn("snapshots", found["problem"])
        with self.assertRaises(core.VMError):
            importer.run_import(found, "x", "linux", 1024, 1)

    def test_import_keeps_original_and_bios(self):
        before = (self.root / "disk.vdi").read_bytes()
        found = importer.inspect(self.vbox())
        vm = importer.run_import(found, found["name"], "linux", 1024, 1)
        self.assertTrue(vm.cfg["bios"])
        self.assertFalse(vm.uefi)
        self.assertIn("ide-hd,id=hd,drive=disk0", " ".join(vm.command()))   # SATA, as before
        self.assertNotIn("pflash", " ".join(vm.command()))
        self.assertEqual((self.root / "disk.vdi").read_bytes(), before)
        again = importer.run_import(importer.inspect(self.vbox()), "Linux Mint 2", "linux",
                                    1024, 1)
        self.assertEqual(again.name, "Linux Mint 2 (2)")

    def test_cancel_leaves_nothing(self):
        found = importer.inspect(self.vbox())
        with self.assertRaises(core.Cancelled):
            importer.run_import(found, "x", "linux", 1024, 1, None, lambda: True)
        self.assertEqual(core.all_machines(), [])

    def test_backup_round_trip(self):
        vm = importer.run_import(importer.inspect(self.vbox()), "One", "linux", 1024, 1)
        vm.take_snapshot("Saved")
        vm.save_to_file(self.root / "one.tuxvm")
        found = importer.inspect(self.root / "one.tuxvm")
        self.assertEqual(found["kind"], "backup")
        back = importer.run_import(found, "One", found["os"], 2048, 2)
        self.assertEqual((back.name, back.cfg["memory_mb"], back.cfg["bios"]),
                         ("One (2)", 2048, True))
        back.restore_snapshot(back.cfg["snapshots"][0]["tag"])

    def test_backup_with_unsafe_paths_is_refused(self):
        bad = self.root / "bad.tuxvm"
        with tarfile.open(bad, "w") as tar:
            for name, data in (("tuxvm-backup.json", b'{"machine": {"name": "x"}}'),
                               ("../escape", b"x")):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, __import__("io").BytesIO(data))
        with self.assertRaises(core.VMError):
            importer.run_import(importer.inspect(bad), "x", "linux", 1024, 1)
        self.assertFalse((self.root / "data" / "tuxvm" / "escape").exists())

    def test_copy_is_separate(self):
        vm = importer.run_import(importer.inspect(self.vbox()), "One", "linux", 1024, 1)
        copy = vm.duplicate("One")
        self.assertEqual(copy.name, "One (2)")
        self.assertNotEqual(copy.disk, vm.disk)
        self.assertTrue(copy.disk.exists())

    def test_guesses_systems(self):
        for text, kind in (("Windows11_64", "win11"), ("windows9-64", "win10"),
                           ("Windows10_64", "win10"), ("Windows7_64", "other"),
                           ("Ubuntu22_64", "linux"), ("Oracle_64", "linux")):
            self.assertEqual(importer.guess_os(text), kind, text)


if __name__ == "__main__":
    unittest.main()
