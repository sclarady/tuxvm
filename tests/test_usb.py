"""Tests for starting a machine from a USB stick. No real stick is touched."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tuxvm import core, usb  # noqa: E402


def disk(name, tran="usb", size=32 * 10 ** 9, mounts=(), **kw):
    return dict({"path": f"/dev/{name}", "type": "disk", "tran": tran, "size": size,
                 "vendor": "SanDisk ", "model": "Ultra", "serial": "S" + name, "ro": False,
                 "mountpoints": [None],
                 "children": [{"path": f"/dev/{name}1", "type": "part",
                               "mountpoints": list(mounts) or [None]}]}, **kw)


def listing(*disks):
    return mock.patch.object(core, "run_tool",
                             return_value=json.dumps({"blockdevices": list(disks)}))


class UsbTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["XDG_DATA_HOME"] = self.tmp.name
        self.vm = core.Machine.create("One", "linux", 1024, 1, 8)

    def test_only_usb_drives_are_offered(self):
        with listing(disk("sda", "sata"), disk("nvme0n1", "nvme"), disk("sdb"),
                     disk("sdc", size=0), disk("sdd", None), disk("sr0", type="rom")):
            self.assertEqual([d.path for d in usb.drives()], ["/dev/sdb"])

    def test_a_usb_drive_linux_runs_from_is_never_offered(self):
        for place in ("/", "/home", "/boot/efi", "[SWAP]", "/var/lib"):
            with listing(disk("sdb", mounts=[place])):
                self.assertEqual(usb.drives(), [], place)

    def test_partitions_that_arent_inside_their_drive_stop_everything(self):
        d = disk("sdb", mounts=["/"])
        with listing(dict(d, children=[]), *d["children"]):
            self.assertRaises(core.VMError, usb.drives)

    def test_the_real_lsblk_puts_partitions_inside_drives(self):
        for d in usb.drives():                          # must not raise on this computer
            self.assertFalse(any(usb._system(place) for _, place in d.mounts))

    def test_system_inside_an_encrypted_partition_is_found(self):
        d = disk("sdb")
        d["children"][0]["children"] = [{"path": "/dev/mapper/x", "type": "crypt",
                                         "mountpoints": ["/"]}]
        with listing(d):
            self.assertEqual(usb.drives(), [])

    def test_name_and_size_are_readable(self):
        with listing(disk("sdb", mounts=["/media/shawn/VENTOY"])):
            d = usb.drives()[0]
        self.assertEqual(d.label, "SanDisk Ultra")
        self.assertEqual(d.size_text, "32 GB")
        self.assertEqual(d.mounts, [("/dev/sdb1", "/media/shawn/VENTOY")])

    def test_a_swapped_stick_is_refused(self):
        with listing(disk("sdb")):
            picked = usb.drives()[0]
        with listing(disk("sdb", serial="another")), mock.patch.object(usb, "_call") as call:
            with self.assertRaises(core.VMError):
                usb.open_drive(picked, False, [])
            call.assert_not_called()

    def test_a_stick_holding_the_machine_is_refused(self):
        with listing(disk("sdb", mounts=["/media/shawn/KEY"])):
            picked = usb.drives()[0]
            with mock.patch.object(usb, "_call") as call:
                with self.assertRaisesRegex(core.VMError, "KEY"):
                    usb.open_drive(picked, False, ["/media/shawn/KEY/vm/disk.qcow2"])
                call.assert_not_called()

    def test_unmounts_before_opening(self):
        with listing(disk("sdb", mounts=["/media/shawn/KEY"])), \
                mock.patch.object(usb, "_call") as call, \
                mock.patch.object(usb, "_take", return_value=9):
            self.assertEqual(usb.open_drive(usb.drives()[0], False, []), 9)
        self.assertEqual([(c.args[0], c.args[2]) for c in call.call_args_list],
                         [("/dev/sdb1", "Unmount"), ("/dev/sdb", "OpenDevice")])
        self.assertEqual(call.call_args_list[1].args[3], ["r", {"flags": os.O_EXCL}])

    def test_command_starts_from_the_stick_and_protects_it(self):
        plain = " ".join(self.vm.command())
        self.assertNotIn("fdset", plain)
        cmd = self.vm.command(stick=(7, False, False))
        node = json.loads(next(a for a in cmd if "/dev/fdset/" in a))
        self.assertTrue(node["read-only"] and node["file"]["read-only"])
        self.assertTrue(any(a.startswith("usb-storage") and a.endswith("bootindex=0")
                            for a in cmd))
        cmd = self.vm.command(stick=(7, True, False))
        node = json.loads(next(a for a in cmd if "/dev/fdset/" in a))
        self.assertFalse(node["read-only"] or node["file"]["read-only"])

    def test_one_start_only_and_nothing_left_open(self):
        with listing(disk("sdb")):
            picked = usb.drives()[0]
        seen = []

        def launch(card, stick=None):
            seen.append(stick)
            return ""
        with mock.patch.object(core, "host_problem", return_value=None), \
                mock.patch.object(self.vm, "_launch", launch):
            fd = os.open("/dev/null", os.O_RDONLY)
            with mock.patch.object(usb, "open_drive", return_value=fd):
                self.vm.start((picked, False, False))
            self.assertEqual(seen, [(fd, False, False)])
            self.assertRaises(OSError, os.fstat, fd)
            self.assertIn("SanDisk Ultra", self.vm.cfg["usb_on"])
            self.vm.start()
        self.assertIsNone(seen[1])
        self.assertEqual(self.vm.cfg["usb_on"], "")

    def boot_order(self, vm, stick):
        order = {}
        for a in vm.command(stick=stick):
            if "bootindex=" in a:
                order[a.split(",")[0]] = int(a.rsplit("bootindex=", 1)[1].split(",")[0])
        return sorted(order, key=order.get)

    def test_the_machines_own_disk_is_left_out(self):
        win = core.Machine.create("W", "win11", 4096, 2, 64)
        for vm in (self.vm, win):
            cmd = " ".join(vm.command(stick=(7, False, False)))
            self.assertNotIn(str(vm.disk), cmd)
            self.assertNotIn(str(vm.dir / "firmware"), cmd)
            self.assertIn("usb-firmware.fd", cmd)
            self.assertIn(str(vm.disk), " ".join(vm.command(stick=(7, False, True))))
            self.assertIn(str(vm.disk), " ".join(vm.command()))

    def test_an_installer_can_restart_into_the_disk_it_filled(self):
        self.assertEqual(self.boot_order(self.vm, (7, False, True))[:2],
                         ["virtio-blk-pci", "usb-storage"])
        with mock.patch.object(core.Machine, "looks_empty", return_value=False):
            self.assertEqual(self.boot_order(self.vm, (7, False, True))[0], "usb-storage")

    def test_bios_starts_the_stick_then_the_disk_it_filled(self):
        self.vm.cfg["bios"] = True
        self.assertEqual(self.boot_order(self.vm, (7, False, True))[0], "usb-storage")
        self.vm.cfg["usb_first"] = True
        with mock.patch.object(core, "qmp") as qmp:
            self.vm.prefer_disk()
            qmp.assert_not_called()                     # nothing installed yet
            with mock.patch.object(core.Machine, "looks_empty", return_value=False):
                self.vm.prefer_disk()
                self.vm.prefer_disk()
            self.assertEqual(qmp.call_count, 1)

    def test_a_disc_on_the_stick_doesnt_get_in_the_way(self):
        disc = Path(self.tmp.name) / "x.iso"
        disc.write_text("x")
        self.vm.cfg["cdrom"] = str(disc)
        self.assertIn(str(disc), " ".join(self.vm.command()))
        self.assertNotIn(str(disc), " ".join(self.vm.command(stick=(7, False, False))))

    def test_secure_boot_can_be_turned_off_and_back_on(self):
        win = core.Machine.create("W", "win11", 4096, 2, 64)
        on = win.firmware.read_bytes()
        win.cfg["secure_boot"] = False
        self.assertFalse(win.firmware.exists())
        win._fresh_firmware()
        self.assertNotEqual(win.firmware.read_bytes(), on)
        tag = (win.take_snapshot("a"), win.cfg["snapshots"][0]["tag"])[1]
        win.firmware.write_bytes(b"changed")
        win.restore_snapshot(tag)
        self.assertNotEqual(win.firmware.read_bytes(), b"changed")
        win.cfg["secure_boot"] = True
        self.assertEqual(win.firmware.read_bytes(), on)

    def test_libernt_gets_hardware_it_has_drivers_for(self):
        disc = Path(self.tmp.name) / "LiberNT.iso"
        disc.write_bytes(bytes(16 * 2048) + b"\x01CD001\x01" + bytes(2041))
        self.assertEqual(core.inspect_iso(disc)["os"], "libernt")
        vm = core.Machine.create("L", "libernt", 2048, 2, 16)
        cmd = " ".join(vm.command())
        self.assertTrue(vm.uefi)
        self.assertIn("ide-hd", cmd)
        self.assertIn("e1000e", cmd)
        self.assertNotIn("virtio-blk", cmd)

    def test_no_keys_are_pressed_in_the_sticks_menu(self):
        win = core.Machine.create("W", "win10", 1024, 1, 8, iso="/x.iso")
        self.assertTrue(win.wants_key_press())
        win.cfg["usb_on"] = "SanDisk"
        self.assertFalse(win.wants_key_press())


if __name__ == "__main__":
    unittest.main()
