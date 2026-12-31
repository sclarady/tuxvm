#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds the Tux VM User Guide PDF.

Usage: build-guide.py <version> <output.pdf>
Needs python3-reportlab and the DejaVu fonts. Pictures come from docs/guide/.
"""
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parents[1]
PICS = ROOT / "docs" / "guide"
FONTS = Path("/usr/share/fonts/truetype/dejavu")
pdfmetrics.registerFont(TTFont("Body", str(FONTS / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("Body-Bold", str(FONTS / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("Mono", str(FONTS / "DejaVuSansMono.ttf")))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold")

BLUE = colors.HexColor("#1f62c4")
INK = colors.HexColor("#182230")
SOFT = colors.HexColor("#546174")
NOTE_BG = colors.HexColor("#eef4fc")
WEB = "https://sclarady.github.io/tuxvm/"

body = ParagraphStyle("body", fontName="Body", fontSize=11, leading=16, textColor=INK,
                      spaceAfter=7)
small = ParagraphStyle("small", parent=body, fontSize=9.5, leading=13, textColor=SOFT)
h1 = ParagraphStyle("h1", parent=body, fontName="Body-Bold", fontSize=20, leading=25,
                    textColor=INK, spaceBefore=4, spaceAfter=10)
h2 = ParagraphStyle("h2", parent=body, fontName="Body-Bold", fontSize=13.5, leading=18,
                    textColor=BLUE, spaceBefore=10, spaceAfter=5, keepWithNext=1)
step = ParagraphStyle("step", parent=body, leftIndent=18, bulletIndent=2)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=16, bulletIndent=4)
caption = ParagraphStyle("caption", parent=small, alignment=TA_CENTER, spaceBefore=3,
                         spaceAfter=10)
code = ParagraphStyle("code", parent=body, fontName="Mono", fontSize=10, leading=14,
                      backColor=colors.HexColor("#16202e"), textColor=colors.white,
                      borderPadding=(6, 8, 6, 8), leftIndent=8, rightIndent=8,
                      spaceBefore=4, spaceAfter=12)


class Guide(SimpleDocTemplate):
    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph) and flowable.style.name == "h1":
            text = flowable.getPlainText()
            self.notify("TOCEntry", (0, text, self.page))


story = []
P = lambda text, style=body: story.append(Paragraph(text, style))


def steps(*items):
    for n, text in enumerate(items, 1):
        story.append(Paragraph(text, step, bulletText=f"{n}."))


def bullets(*items):
    for text in items:
        story.append(Paragraph(text, bullet, bulletText="•"))


def picture(name, width, text=""):
    path = PICS / name
    from reportlab.lib.utils import ImageReader
    w, h = ImageReader(str(path)).getSize()
    height = width * h / w
    flow = [Image(str(path), width=width, height=height)]
    if text:
        flow.append(Paragraph(text, caption))
    story.append(KeepTogether(flow))


def note(text):
    t = Table([[Paragraph(text, body)]], colWidths=[6.5 * inch])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NOTE_BG),
                           ("LEFTPADDING", (0, 0), (-1, -1), 12),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                           ("TOPPADDING", (0, 0), (-1, -1), 8),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story.append(t)
    story.append(Spacer(1, 8))


def chapter(title):
    story.append(PageBreak())
    story.append(Paragraph(title, h1))


def build(version, out):
    # ---- cover
    story.append(Spacer(1, 0.7 * inch))
    story.append(Image(str(ROOT / "tuxvm" / "tuxvm.png"), width=1.4 * inch, height=1.4 * inch))
    story.append(Spacer(1, 0.25 * inch))
    story.append(Paragraph("Tux VM User Guide", ParagraphStyle(
        "cover", parent=h1, fontSize=30, leading=36, alignment=TA_CENTER)))
    story.append(Paragraph(f"Version {version}", ParagraphStyle(
        "ver", parent=body, fontSize=13, alignment=TA_CENTER, textColor=SOFT)))
    story.append(Spacer(1, 0.3 * inch))
    story.append(Paragraph("Run Windows and Linux in a window on your Linux PC.",
                           ParagraphStyle("tag", parent=body, fontSize=13,
                                          alignment=TA_CENTER)))
    story.append(Spacer(1, 0.35 * inch))
    picture("windows.png", 4.8 * inch)
    story.append(Spacer(1, 0.15 * inch))
    story.append(Paragraph("Developed by Shawn M. Clarady", ParagraphStyle(
        "by", parent=body, alignment=TA_CENTER, fontName="Body-Bold")))

    # ---- contents
    story.append(PageBreak())
    story.append(Paragraph("Contents", h1))
    toc = TableOfContents()
    toc.levelStyles = [ParagraphStyle("toc", parent=body, fontSize=11.5, leading=20)]
    toc.dotsMinLevel = 0
    story.append(toc)

    # ---- about
    chapter("About Tux VM")
    P("Tux VM runs other operating systems, such as Windows 11 or another Linux, inside a "
      "window on your Linux PC. Each one is called a <b>machine</b>. A machine behaves like a "
      "separate computer with its own disk, memory and screen, so nothing you do inside it "
      "can harm your PC.")
    P("Tux VM is a simple front end for KVM, the virtualization built into Linux, and QEMU. "
      "Both are free software kept up by large communities. It was made as a free, simple "
      "replacement for VirtualBox and VMware.")
    cell = ParagraphStyle("cell", parent=body, fontSize=10.5, leading=14, spaceAfter=0)
    rows = [("Developer", "Shawn M. Clarady"), ("Version", version), ("Website", WEB),
            ("Source code", "https://github.com/sclarady/tuxvm"),
            ("Contact", "tuxsync@outlook.com"),
            ("Report a problem", "https://github.com/sclarady/tuxvm/issues"),
            ("License", "GNU General Public License, version 3 or later"),
            ("Support", "Tux VM is free. If it helps you, you can buy the developer a coffee "
                        "at https://ko-fi.com/sclarady")]
    table = Table([[Paragraph(f"<b>{k}</b>", cell), Paragraph(v, cell)] for k, v in rows],
                  colWidths=[1.6 * inch, 4.9 * inch])
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -2), 0.5, colors.HexColor("#cfdae8")),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story.append(Spacer(1, 6))
    story.append(table)
    story.append(Spacer(1, 12))
    P("Tux VM is provided with no warranty. Keep backups of anything important inside your "
      "machines. Windows needs its own license from Microsoft; Tux VM doesn't include "
      "Windows.", small)
    P("Built on KVM, QEMU, SPICE, virt-viewer, EDK II (UEFI firmware) and swtpm.", small)

    # ---- before you start
    chapter("Before you start")
    story.append(Paragraph("What you need", h2))
    bullets("A 64-bit Intel or AMD PC. Tux VM doesn't run on ARM computers.",
            "Ubuntu or Kubuntu 24.04 or newer, or Linux Mint 22 or newer.",
            "Virtualization turned on in your PC's BIOS or UEFI settings. On most PCs it "
            "already is. If Tux VM says it's turned off, see <b>Problems and fixes</b>.",
            "Enough memory to share: 8 GB or more is comfortable. A machine uses the memory "
            "you give it only while it's running.",
            "Free disk space: about 25 GB for a Linux machine, or 64 GB for Windows 11.",
            "An install disc (ISO file) for the system you want to run.")
    story.append(Paragraph("Install Tux VM", h2))
    steps(f"Download the <b>.deb</b> file from {WEB}",
          "Double-click it and choose <b>Install</b>. You'll be asked for your password.",
          "Open <b>Tux VM</b> from your application menu.")
    P("If you prefer the terminal, run this in the folder that holds the file:")
    story.append(Paragraph(f"sudo apt install ./tuxvm_{version}_amd64.deb", code))
    story.append(Paragraph("Update Tux VM", h2))
    P("About once a day, Tux VM asks GitHub whether there's a newer version. When there is, "
      "a bar appears at the top of the window. Click <b>Update now</b>. Tux VM downloads "
      "the new version, checks it, asks for your password and installs it, then offers to restart. Your machines are kept. The check adds nothing about you "
      "or your machines, and you can turn it off with <b>Help → Tell me about new "
      "versions</b>. <b>Help → Check for a new version</b> checks straight away.")
    story.append(Paragraph("Remove Tux VM", h2))
    story.append(Paragraph("sudo apt remove tuxvm", code))
    P("Your machines stay in your home folder. Delete them in Tux VM first if you want the "
      "space back.")

    # ---- first machine
    chapter("Your first machine")
    picture("welcome.png", 4.0 * inch, "Tux VM the first time you open it")
    story.append(Paragraph("Get an install disc", h2))
    P("Click <b>New machine</b>, then <b>Download one</b>. It opens the official download "
      "pages for Windows 11, Windows 10, Linux Mint, Kubuntu and Ubuntu. Download the 64-bit "
      "(x64 or amd64) version.")
    story.append(Paragraph("Create the machine", h2))
    steps("Click <b>New machine</b>.",
          "Click <b>Browse</b> and choose the ISO file you downloaded. Tux VM works out which "
          "system it is and fills in the rest to suit your PC.",
          "Change the name if you like. You can leave the other details as they are.",
          "Click <b>Create</b>.")
    picture("new.png", 5.6 * inch, "The New virtual machine window")
    P("The disk only takes up space as the machine fills it. <b>Keep the disk in</b> lets you "
      "put it on another drive.", small)
    story.append(Paragraph("Install the system", h2))
    steps("Click <b>Start</b>. The machine opens in its own window.",
          "Install the system as you would on a real PC. For Windows, Tux VM presses the "
          "“press any key” prompt for you.",
          "When it's installed, add the guest tools (next chapter) for copy and paste.")
    note("<b>Windows 11 without a product key:</b> choose “I don't have a product key” "
         "during setup. You'll need a license to keep using it. Tux VM sets up the Secure "
         "Boot and security chip (TPM) Windows 11 asks for, so no workarounds are needed.")

    # ---- everyday use
    chapter("Everyday use")
    picture("main-real.png", 5.6 * inch, "The main window with two machines")
    story.append(Paragraph("Starting and stopping", h2))
    bullets("<b>Start</b> turns the machine on and opens its window.",
            "<b>Open window</b> brings back the window of a running machine. Closing a "
            "machine's window doesn't turn the machine off.",
            "<b>Shut down</b> asks the system inside to shut down properly, like pressing a "
            "PC's power button.",
            "<b>More → Force off</b> turns it off at once, like pulling the plug. Use it only "
            "if a machine stops responding.",
            "<b>More → Pause</b> freezes the machine; <b>Resume</b> carries on.",
            "Logging out of your PC turns running machines off, so shut them down first.")
    story.append(Paragraph("The machine's window", h2))
    bullets("The full-screen button at the top makes the machine fill your monitor. Move the "
            "mouse to the top edge to bring the bar back.",
            "To use a USB stick or other USB device in the machine, open the window's menu "
            "and choose <b>USB device selection</b>.",
            "<b>More → Insert a disc</b> puts an ISO file in the machine's drive, even while "
            "it's running.")
    picture("more.png", 2.2 * inch, "The More menu")

    # ---- USB stick
    chapter("USB sticks")
    P("Tux VM can start a machine from a real USB stick, such as one made with Ventoy or a "
      "single-system install stick.")
    story.append(Paragraph("Install from a stick", h2))
    steps("Plug in the stick, click <b>New machine</b> and choose <b>A USB stick</b>.",
          "Choose the stick, and set <b>System</b> to what you're installing.",
          "Click <b>Create and start</b>. Your PC may ask for your password.",
          "Install as you would on a real PC. When the installer restarts the machine, it "
          "carries on from the machine's own disk.")
    picture("new-usb.png", 4.0 * inch, "A new machine from a USB stick")
    story.append(Paragraph("Try a stick in a machine you already have", h2))
    steps("Shut the machine down and plug in the stick.",
          "Choose <b>More → Start from USB stick</b>.",
          "Choose the stick and click <b>Start from this stick</b>.")
    picture("usb.png", 4.3 * inch, "Choosing a USB stick")
    story.append(Paragraph("What's protected", h2))
    bullets("<b>The machine's disk</b> is disconnected, so an installer on the stick can't "
            "harm the system on it. Tick <b>Let it use this machine's disk</b> to connect it. "
            "Tux VM then offers to take a snapshot first.",
            "<b>The stick</b> can't be changed. Tick <b>Let the machine change what's on the "
            "stick</b> only if its system needs to save files to it.",
            "<b>Your PC's drives</b> never appear. Only USB drives are listed, and never one "
            "your PC is running from.")
    story.append(Paragraph("Good to know", h2))
    bullets("Your PC lets go of the stick while the machine uses it. Don't unplug it until the "
            "machine is off. To use it on your PC again, open it in your file manager, or "
            "unplug it and plug it back in.",
            "It's for one start only. To go back to the machine's own disk, shut down and "
            "click <b>Start</b>.",
            "Windows can't be installed in a Linux machine, because its setup can't see that "
            "kind of disk. Make a new machine with <b>System</b> set to Windows.",
            "<b>Secure Boot:</b> Windows 11 machines made from an ISO have it on, and refuse "
            "many sticks. Turn it off on the <b>System</b> tab of <b>Settings</b>. Machines "
            "made from a stick start with it off.")
    P("A stick that works here can still behave differently on a real PC, so try it there too "
      "before relying on it.", small)

    # ---- guest tools
    chapter("Guest tools: copy, paste and more")
    P("Guest tools are a small helper installed inside each machine. They let you copy and "
      "paste text between the machine and your PC, drag files from your PC into the machine, "
      "and make the machine's screen resize with its window. Install them once per machine, "
      "after its system is installed. Tux VM reminds you if a machine doesn't have them, and "
      "shows <b>Guest tools: connected</b> when they're working.")
    story.append(Paragraph("Linux machines", h2))
    steps("With the machine running and online, choose <b>More → Install guest tools</b>.",
          "Inside the machine, open the <b>Tux VM Tools</b> disc and double-click "
          "<b>tuxvm-guest-tools.deb</b> to install it.",
          "Restart the machine.")
    P("This works for Mint, Ubuntu, Debian and similar systems. On others, install the "
      "package <b>spice-vdagent</b> instead. Copy and paste works in the regular (X11) "
      "session; it may not work in a Wayland session.", small)
    story.append(Paragraph("Windows machines", h2))
    steps("Choose <b>More → Install guest tools</b> and click <b>Download</b>. It's a free "
          "disc file from the Fedora project.",
          "Come back to Tux VM, choose <b>More → Install guest tools</b> again and click "
          "<b>Insert the disc</b>.",
          "In Windows, open the disc in File Explorer and run <b>virtio-win-guest-tools</b>.")
    note("Dragging files only works from your PC into the machine. To get files out, use the "
         "shared folder.")

    # ---- shared folder
    chapter("Sharing files")
    P("Every new machine shares the folder <b>Tux VM Shared</b> in your home folder. Nothing "
      "needs installing inside the machine.")
    bullets("<b>Inside the machine:</b> open the file manager and look for <b>QEMU "
            "filesharing</b>, listed like a plugged-in phone. In Windows it's under "
            "<b>This PC</b>.",
            "<b>On your PC:</b> choose <b>More → Open shared folder</b>.",
            "Copy a file out before editing it, then copy it back, as you would with a "
            "phone.",
            "To share a different folder, shut the machine down and choose one on the "
            "<b>General</b> tab of <b>Settings</b>.")

    # ---- settings
    chapter("Settings")
    P("Shut the machine down, then click <b>Settings</b>. Changes apply the next time it "
      "starts.")
    story.append(Paragraph("General", h2))
    P("The machine's name, whether it can reach the internet, whether it starts from the "
      "install disc next time, and its shared folder.")
    picture("set-general.png", 4.3 * inch)
    story.append(Paragraph("System", h2))
    P("Memory, processor cores and disk size. Give a machine no more than about half your "
      "PC's memory if you'll run two at once. A disk can grow but not shrink; afterwards, "
      "extend the partition inside the machine to use the new space. Windows 11 machines also "
      "have a <b>Secure Boot</b> switch here. If Windows in the machine uses BitLocker, have "
      "its recovery key ready before changing it.")
    picture("set-system.png", 4.3 * inch)
    story.append(Paragraph("Display", h2))
    bullets("<b>Video memory</b> (Windows and older systems) decides the largest screen size "
            "the machine can show, from Full HD up to 5K. More doesn't make it faster. Linux "
            "machines set it automatically.",
            "<b>3D acceleration</b> (Linux machines) uses your PC's graphics card to make the "
            "desktop, windows and video much smoother. It works with AMD and Intel graphics, "
            "and has been tested with an AMD Radeon RX 580. It isn't available with NVIDIA's "
            "own driver, or for Windows machines yet. If the machine's window stays black, "
            "use <b>More → Force off</b> and untick it.")
    picture("set-display.png", 4.3 * inch)
    story.append(Paragraph("Storage", h2))
    P("Shows where the machine's folder and disk file are, with buttons to open them.")
    picture("set-storage.png", 4.3 * inch)

    # ---- snapshots
    chapter("Snapshots")
    P("A snapshot saves the machine exactly as it is, so you can go back if something "
      "breaks. Take one before installing updates or trying something risky.")
    steps("Shut the machine down and click <b>Snapshots</b>.",
          "Click <b>Take snapshot</b> and give it a name.",
          "To go back, choose a snapshot and click <b>Go back to this</b>. Anything changed "
          "since then is lost, unless you take another snapshot first.")
    picture("snapshots.png", 4.4 * inch, "The Snapshots window")
    note("Snapshots are stored inside the machine's disk file, so they aren't a backup: if "
         "the disk is lost, so are its snapshots. Delete ones you no longer need to get space "
         "back. For a real backup, use <b>Save to a file</b>.")

    # ---- import
    chapter("Importing from VirtualBox and VMware")
    P("<b>Machine → Import</b>, or <b>Import from VirtualBox or VMware</b> on the welcome "
      "screen, brings existing machines into Tux VM. It copies them and never changes the "
      "originals.")
    story.append(Paragraph("What you can import", h2))
    bullets("<b>VirtualBox machines:</b> the machine's <b>.vbox</b> file, usually in the "
            "<b>VirtualBox VMs</b> folder in your home folder.",
            "<b>VMware machines:</b> the machine's <b>.vmx</b> file.",
            "<b>Appliances</b> exported from either: <b>.ova</b> or <b>.ovf</b>.",
            "<b>A disk on its own:</b> .vdi, .vmdk, .vhd, .vhdx, .qcow2 or .img. Choose the "
            "system type yourself, since a disk doesn't say what's on it.",
            "<b>Tux VM backups:</b> .tuxvm files.")
    story.append(Paragraph("Import a machine", h2))
    steps("Shut the machine down in VirtualBox or VMware and close that program.",
          "In Tux VM, choose <b>Machine → Import</b> and pick the machine's file.",
          "Check the details. Tux VM reads the memory, cores and system from the machine, but "
          "suggests less memory if it was set to most of your PC's.",
          "Click <b>Import</b>. Large machines take a few minutes.",
          "Start it. Inside the machine, uninstall the VirtualBox Guest Additions or VMware "
          "Tools, then add Tux VM's guest tools.",
          "Once you're happy with it, delete the original in VirtualBox or VMware to get the "
          "space back.")
    picture("import.png", 5.0 * inch, "Importing a VirtualBox machine")
    note("<b>Snapshots:</b> machines with VirtualBox snapshots can't be imported yet. Delete "
         "the snapshots in VirtualBox first; that keeps the machine as it is now. "
         "<b>Windows</b> may ask to be activated again after moving.")

    # ---- backups
    chapter("Backups and copies")
    story.append(Paragraph("Save a machine to a file", h2))
    P("Shut the machine down and choose <b>More → Save to a file</b>. Tux VM packs the whole "
      "machine, snapshots included, into one <b>.tuxvm</b> file. Keep it on another drive, "
      "or take it to another PC.")
    story.append(Paragraph("Bring a machine back", h2))
    P("Choose <b>Machine → Import</b> and pick the .tuxvm file. This works on any PC with "
      "Tux VM, for example after reinstalling Linux. Windows may ask to be activated again on "
      "a different PC.")
    story.append(Paragraph("Make a copy", h2))
    P("<b>More → Make a copy</b> makes a second, separate machine on the same PC. It's handy "
      "for trying something risky without touching the original.")
    note("A backup file holds everything inside the machine, including saved passwords and "
         "documents. Keep it somewhere safe.")

    # ---- where things are
    chapter("Where your machines are stored")
    P("Each machine has its own folder in <b>~/.local/share/tuxvm/machines</b>. The folders "
      "have short code names, so use the buttons rather than looking for them by name:")
    bullets("<b>More → Open machine's folder</b> opens the machine's folder.",
            "<b>More → Show disk file</b> opens the folder holding the disk, with the disk "
            "selected.",
            "The <b>Storage</b> tab of <b>Settings</b> shows both locations.")
    P("Inside a machine's folder:")
    bullets("<b>disk.qcow2</b> is the machine's hard drive and its snapshots. It's by far the "
            "largest file. It lives elsewhere only if you chose another drive when creating "
            "the machine.",
            "<b>snapshots</b> holds a small folder for each snapshot, named after it, with "
            "settings that go with it.",
            "<b>machine.json</b>, <b>firmware.fd</b> and <b>tpm</b> hold the machine's "
            "settings, start-up firmware and security chip.")
    P("The <b>.local</b> folder is hidden. In Dolphin press <b>Ctrl+H</b> to see it.", small)

    # ---- problems
    chapter("Problems and fixes")
    problems = [
        ("Tux VM says virtualization is turned off",
         "Restart your PC and open its BIOS or UEFI settings (often by pressing Delete, F2 or "
         "F10 as it starts). Turn on <b>Intel VT-x</b>, <b>AMD-V</b> or <b>SVM Mode</b>, "
         "save, and start Linux again."),
        ("Tux VM says my account isn't allowed to run machines",
         "Click <b>Fix it</b> when Tux VM offers, enter your password, then restart your PC."),
        ("“Another virtual machine program is using the processor”",
         "VirtualBox is running a machine. Shut it down there, then try again. You can keep "
         "both programs installed, but don't run machines in both at once."),
        ("“There isn't enough free memory”",
         "Close some programs, or give the machine less memory on the <b>System</b> tab of "
         "Settings."),
        ("The machine's window is black with 3D acceleration on",
         "Choose <b>More → Force off</b>, untick <b>3D acceleration</b> on the Display tab "
         "and start it again."),
        ("Copy and paste doesn't work",
         "Install the guest tools and restart the machine. In a Linux machine, log in to the "
         "regular (X11) session rather than Wayland."),
        ("Everything feels slow",
         "Give the machine more memory or cores in Settings. For Linux machines, turn on 3D "
         "acceleration. Close Tux VM's main window while you work in the machine."),
        ("A machine won't turn off",
         "Use <b>More → Force off</b>. If it still shows as running, restart your PC."),
        ("An imported machine doesn't start",
         "Tell the developer what's on its screen, with the system it runs, using the "
         "contact details below."),
    ]
    for question, answer in problems:
        story.append(KeepTogether([Paragraph(question, h2), Paragraph(answer, body)]))
    story.append(KeepTogether([Paragraph("Getting help", h2), Paragraph(
        "Report problems at <b>https://github.com/sclarady/tuxvm/issues</b> or email "
        "<b>tuxsync@outlook.com</b>. Include the exact message you see and what you were "
        "doing.", body)]))

    def footer(canvas, doc):
        if doc.page == 1:
            return
        canvas.saveState()
        canvas.setFont("Body", 9)
        canvas.setFillColor(SOFT)
        canvas.drawString(inch, 0.6 * inch, f"Tux VM {version} User Guide")
        canvas.drawRightString(letter[0] - inch, 0.6 * inch, str(doc.page))
        canvas.restoreState()

    doc = Guide(str(out), pagesize=letter, leftMargin=inch, rightMargin=inch,
                topMargin=0.9 * inch, bottomMargin=0.9 * inch,
                title="Tux VM User Guide", author="Shawn M. Clarady",
                subject=f"Tux VM {version}", creator="Tux VM")
    doc.multiBuild(story, onLaterPages=footer)


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
