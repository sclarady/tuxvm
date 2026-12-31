# Tux VM

Run Windows and Linux in a window on your Linux PC. Pick an install disc, click Start, and Tux VM sets up the rest. It uses KVM, the virtualization built into Linux, with QEMU.

**This is a preview.** It has been used on Kubuntu to run Linux Mint 27 and Windows 11. Keep backups of anything important inside a machine.

![Windows 11 running in Tux VM](docs/assets/windows.png)

## Install

1. Download [tuxvm_0.8.1_amd64.deb](docs/downloads/tuxvm_0.8.1_amd64.deb).
2. Double-click it and choose Install, or run this in the folder that holds it:

   ```sh
   sudo apt install ./tuxvm_0.8.1_amd64.deb
   ```

It needs a 64-bit Intel or AMD PC with Ubuntu or Kubuntu 24.04 or newer, or Linux Mint 22 or newer. Virtualization must be turned on in the BIOS/UEFI settings.

## Use

1. Click **New machine** and choose an ISO file. **Download one** opens the official Windows and Linux pages.
2. Click **Start** and install the system as you would on a real PC.
3. Choose **More → Install guest tools** to add copy and paste.

The [User Guide (PDF)](docs/Tux-VM-User-Guide.pdf) explains everything step by step. It is also under **Help → User guide** in the app.

## Good to know

- Closing a machine's window doesn't turn it off. Use **Shut down**.
- Logging out of your PC turns running machines off, so shut them down first.
- The folder `Tux VM Shared` in your home folder appears in new machines as **QEMU filesharing**.
- **New machine → A USB stick** installs from a real USB stick. **More → Start from USB stick** tries one in a machine you already have, for that one start. The machine's own disk is disconnected and the stick is protected from changes, unless you allow them.
- Windows 11 machines have a Secure Boot switch on the **System** tab of Settings. Turn it off to start sticks such as Ventoy.
- Don't run VirtualBox machines at the same time as Tux VM machines.
- For a smoother Linux machine, open the **Display** tab of its Settings and tick **3D acceleration**. It is meant for AMD and Intel graphics, and has been tested with an AMD Radeon RX 580. It isn't available with NVIDIA's own driver.
- Windows machines can't use your graphics card yet, so it isn't suited to 3D games.
- Machines are kept in `~/.local/share/tuxvm`, one folder each. **More → Open machine's folder** and **Show disk file** take you there. Snapshots are stored inside the disk file. Uninstalling Tux VM leaves machines in place.
- **Machine → Import** brings in VirtualBox (`.vbox`, `.vdi`) and VMware (`.vmx`, `.vmdk`) machines, appliances (`.ova`) and Tux VM backups. The original is copied, never changed. Delete VirtualBox snapshots first.
- **More → Save to a file** packs a machine, snapshots included, into one `.tuxvm` file to keep or move to another PC. **More → Make a copy** makes a second machine.
- Video memory and 3D acceleration are on the **Display** tab of Settings. Video memory sets the largest screen size, not speed.
- Tux VM asks GitHub about once a day if there is a new version. The check is like opening a page in a browser and adds nothing about you or your machines. Click **Update now** and it downloads the new version, checks it, asks for your password and installs it. Nothing is installed until you click it. Turn it off with **Help → Tell me about new versions**.
- Windows needs its own license from Microsoft.

## Build from source

Run `packaging/build-deb.sh` to make the .deb in `dist/` (needs `xorriso` and `python3-reportlab`). Run the tests with `python3 -m unittest discover tests` (needs `qemu-utils` and `ovmf`).

### Releasing a new version

Change the number in `tuxvm/__init__.py`, `docs/index.html` and this file, and put the new .deb in `docs/downloads/`. Then publish a GitHub release with a tag like `0.8.1` and the .deb attached. Everyone is told once the release is out. The tests check that the numbers match.

## Contact

Report problems in [Issues](https://github.com/sclarady/tuxvm/issues) or email tuxsync@outlook.com.

## Support

If this app helped you, you can [buy me a coffee on Ko-fi](https://ko-fi.com/sclarady).

## License

Copyright (C) 2026 Shawn M. Clarady. GPL-3.0 or later; see [LICENSE](LICENSE). No warranty.
