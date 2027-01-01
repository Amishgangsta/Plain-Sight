# ============================================================
# ORIGINAL SOFTWARE
#
# Creator: Randy Vickers
# Software Architect: Randy Vickers
# Copyright (c) 2026 Randy Vickers
#
# License: MIT (see the LICENSE file)
# PlainSight is distributed under the MIT License, permitting use,
# modification, redistribution, and commercial application, subject to
# preservation of the original copyright and license notices.
# ============================================================
"""Build or verify a Linux-only release locally. Never publish."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
PACKAGE = json.loads((HERE / "package.json").read_text())
VERSION = PACKAGE["version"]
HOME = PACKAGE["homepage"]
BASE = f"{HOME}/releases/download/v{VERSION}"
RELEASE = HERE / "release"
APPRUN = HERE / "AppRun"
UPDATE = "gh-releases-zsync|Amishgangsta|Plain-Sight|latest|PlainSight-*-x86_64.AppImage.zsync"
IMAGE = f"PlainSight-{VERSION}-x86_64.AppImage"
DEB = f"PlainSight-{VERSION}-amd64.deb"
FILES = (IMAGE, IMAGE + ".zsync", DEB)
ENTRY = {"Homepage": HOME, "Name": "PlainSight", "Version": VERSION,
         "Arch": "x86_64", "UpdateURL": HOME}
# electron-builder replaces its default list when custom dependencies are supplied.
DEPENDS = ("libgtk-3-0", "libnotify4", "libnss3", "libxss1", "libxtst6", "xdg-utils",
           "libatspi2.0-0", "libuuid1", "libsecret-1-0", "libasound2t64 | libasound2 (>= 1.0.17)", "libgbm1")
# Where a desktop names no program for folders, the first entry listed for them opens every folder. One entry
# that lists folders becomes that program when it is the only one, whatever its preference. No PlainSight package
# lists folders. A person picks PlainSight from the full list of programs.
FOLDERS = "inode/directory"


def digest(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def append_blockmap(image):
    subprocess.run(["node", "-e", """
        require('app-builder-lib/out/targets/differentialUpdateInfoBuilder')
          .appendBlockmap(process.argv[1]).catch(e => {console.error(e); process.exit(1)})
    """, image], cwd=HERE, check=True)


def keep_sandbox(image):
    """Put PlainSight's AppRun in place of electron-builder's, which can switch the sandbox off and has no setting
    against it. The runtime stays byte for byte; the files are packed again as electron-builder packed them."""
    offset = subprocess.check_output([image, "--appimage-offset"], text=True).strip()
    about = subprocess.check_output(["unsquashfs", "-s", "-o", offset, image], text=True)
    compression = re.search(r"^Compression (\w+)", about, re.MULTILINE)[1]
    with tempfile.TemporaryDirectory(dir=image.parent) as tmp:
        root, packed = Path(tmp) / "root", Path(tmp) / "squashfs"
        subprocess.run(["unsquashfs", "-no-progress", "-o", offset, "-d", root, image],
                       stdout=subprocess.DEVNULL, check=True)
        (root / "AppRun").unlink()
        shutil.copyfile(APPRUN, root / "AppRun")
        (root / "AppRun").chmod(0o755)
        subprocess.run(["mksquashfs", root, packed, "-comp", compression, "-all-root", "-noappend",
                        "-no-progress", "-quiet", "-no-xattrs", "-no-fragments"], check=True)
        with image.open("r+b") as stream, packed.open("rb") as files:
            stream.seek(int(offset))
            stream.truncate()
            shutil.copyfileobj(files, stream)
    append_blockmap(image)


def embed(image):
    """Keep the SquashFS intact and replace the Electron block map after editing."""
    sections = subprocess.check_output(["readelf", "-SW", image], text=True)
    match = re.search(r"\.upd_info\s+PROGBITS\s+\w+\s+([\da-fA-F]+)\s+([\da-fA-F]+)", sections)
    if not match:
        raise ValueError("Expected an AppImage runtime with an .upd_info section")
    offset, size = (int(field, 16) for field in match.groups())
    if not 0 < offset < 1024 * 1024 or not len(UPDATE) < size <= 4096:
        raise ValueError("Unexpected AppImage update section")
    with image.open("r+b") as stream:
        stream.seek(-4, os.SEEK_END)
        length = int.from_bytes(stream.read(4), "big")
        start = stream.seek(-4 - length, os.SEEK_END)
        blockmap = json.loads(zlib.decompress(stream.read(length), -15))
        if len(blockmap["files"]) != 1 or sum(blockmap["files"][0]["sizes"]) != start:
            raise ValueError("Unexpected Electron block map")
        stream.seek(offset)
        if offset + size >= start or stream.read(size) != bytes(size):
            raise ValueError("Refusing to overwrite existing update information")
        stream.seek(offset)
        stream.write(UPDATE.encode().ljust(size, b"\0"))
        stream.truncate(start)
    append_blockmap(image)
    if subprocess.check_output([image, "--appimage-updateinformation"], text=True).strip() != UPDATE:
        raise ValueError("AppImage update information did not round-trip")


def verify_desktop(image, entry):
    offset = subprocess.check_output([image, "--appimage-offset"], text=True).strip()
    desktop = subprocess.check_output(
        ["unsquashfs", "-o", offset, "-cat", image, "plainsight.desktop"], text=True)
    for key, value in entry.items():
        prefix = f"X-AppImage-{key}="
        if [line for line in desktop.splitlines() if line.startswith(prefix)] != [prefix + value]:
            raise ValueError(f"Missing or incorrect AppImage metadata: {key}")
    verify_launcher(desktop, "AppRun")
    launcher = subprocess.check_output(["unsquashfs", "-o", offset, "-cat", image, "AppRun"])
    if launcher != APPRUN.read_bytes():
        raise ValueError("The AppImage does not start through PlainSight's AppRun, so it could switch the sandbox off")


def verify_launcher(desktop, program):
    """The entry must pass one chosen folder on, keep the sandbox on, and must not list folders."""
    if "no-sandbox" in desktop:
        raise ValueError("The menu entry switches the sandbox off")
    main = desktop.partition("[Desktop Entry]")[2].partition("\n[")[0]
    fields = {}
    for line in main.splitlines():
        key, separator, value = line.partition("=")
        if separator and not line.startswith("#"):
            fields.setdefault(key.strip(), []).append(value.strip())
    types = [kind for line in fields.get("MimeType", []) for kind in line.split(";")]
    if FOLDERS in types:
        raise ValueError("The menu entry lists folders, so PlainSight could take them over from the file manager")
    if fields.get("NoDisplay") == ["true"]:
        raise ValueError("The menu entry must stay in the menu")
    commands = fields.get("Exec", [])
    words = commands[0].split() if len(commands) == 1 else []
    codes = [word for word in words if word in ("%f", "%F", "%u", "%U")]
    # The app reads the first item that is not an option, so the field comes once, right after the program.
    if len(words) != 2 or words[0].strip('"') != program or codes != words[1:]:
        raise ValueError(f"The menu entry does not pass one folder to PlainSight: {commands}")


def deb_desktops(deb):
    """The entries inside the Debian package by name, read without unpacking it to disk."""
    found = {}
    with subprocess.Popen(["dpkg-deb", "--fsys-tarfile", deb], stdout=subprocess.PIPE) as archive:
        with tarfile.open(fileobj=archive.stdout, mode="r|") as files:
            for item in files:
                if item.isfile() and re.fullmatch(r"(\./)?usr/share/applications/[^/]+\.desktop", item.name):
                    found[Path(item.name).name] = files.extractfile(item).read().decode()
        archive.stdout.read()
    if archive.returncode or set(found) != {"plainsight.desktop"}:
        raise ValueError(f"Unexpected entries in the Debian package: {sorted(found)}")
    return found


def builder_command(folder):
    return [HERE / "node_modules/.bin/electron-builder", "--linux", "--x64",
            "--publish", "never", f"-c.directories.output={folder}",
            "-c.appImage.desktop.entry.StartupWMClass=plainsight",
            *(f"-c.appImage.desktop.entry.X-AppImage-{k}={v}" for k, v in ENTRY.items()),
            *(f"-c.deb.depends={item}" for item in DEPENDS)]


def build():
    for tool in ("readelf", "zsyncmake", "node", "unsquashfs", "mksquashfs"):
        if not shutil.which(tool):
            raise SystemExit(f"Missing build tool: {tool}")
    subprocess.run(["python3", "prepare.py", "linux-x64"], cwd=HERE, check=True)
    RELEASE.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RELEASE) as temp:
        folder = Path(temp)
        subprocess.run(builder_command(folder), cwd=HERE, check=True)
        image = folder / IMAGE
        keep_sandbox(image)
        embed(image)
        subprocess.run(["zsyncmake", "-u", f"{BASE}/{IMAGE}", "-o", IMAGE + ".zsync", IMAGE],
                       cwd=folder, check=True)
        stage(folder)


def verify_zsync(folder):
    """Check every block against the actual image, allowing a different file mtime."""
    with tempfile.TemporaryDirectory() as tmp:
        expected = Path(tmp) / "reference.zsync"
        subprocess.run(["zsyncmake", "-u", f"{BASE}/{IMAGE}", "-o", expected, IMAGE],
                       cwd=folder, check=True)

        def parts(path):
            header, separator, data = path.read_bytes().partition(b"\n\n")
            if not separator or not data:
                raise ValueError("Missing zsync block data")
            return [line for line in header.splitlines() if not line.startswith(b"MTime: ")], data

        if parts(expected) != parts(folder / FILES[1]):
            raise ValueError("Invalid zsync header or block data")


def manifest(folder):
    """Check locally built artifacts before creating the three Linux checksums."""
    for name in FILES:
        if not (folder / name).is_file():
            raise FileNotFoundError(name)
    verify_zsync(folder)
    image = folder / IMAGE
    if subprocess.check_output([image, "--appimage-updateinformation"], text=True).strip() != UPDATE:
        raise ValueError("Wrong AppImage update address")
    verify_desktop(image, ENTRY)
    deb = folder / DEB
    for field, expected in (("Package", "plainsight"), ("Architecture", "amd64"), ("Version", VERSION)):
        if subprocess.check_output(["dpkg-deb", "-f", deb, field], text=True).strip() != expected:
            raise ValueError(f"Unexpected Debian {field}")
    deps = subprocess.check_output(["dpkg-deb", "-f", deb, "Depends"], text=True)
    if not set(DEPENDS).issubset(item.strip() for item in deps.split(",")):
        raise ValueError("Missing Debian dependencies")
    subprocess.run(["dpkg-deb", "--contents", deb], stdout=subprocess.DEVNULL, check=True)
    entries = deb_desktops(deb)
    verify_launcher(entries["plainsight.desktop"], "/opt/PlainSight/plainsight")
    return "".join(f"{digest(folder / name)}  {name}\n" for name in sorted(FILES))


def stage(source):
    destination = RELEASE / f"linux-{VERSION}"
    RELEASE.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RELEASE) as tmp:
        folder = Path(tmp)
        for name in FILES:
            shutil.copy2(source / name, folder / name)
        (folder / "SHA256SUMS.txt").write_text(manifest(folder))
        folder.rename(destination)
    print(f"Verified Linux release in {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "stage", "verify"])
    args = parser.parse_args()
    if not re.fullmatch(r"\d+\.\d+\.\d+", VERSION) or HOME != "https://github.com/Amishgangsta/Plain-Sight":
        parser.error("Expected a stable version and PlainSight's public repository")
    target = RELEASE / f"linux-{VERSION}"
    if args.command == "verify":
        if {p.name for p in target.iterdir()} != {*FILES, "SHA256SUMS.txt"}:
            parser.error("Unexpected Linux release file list")
        if (target / "SHA256SUMS.txt").read_text() != manifest(target):
            parser.error("Checksums differ from the staged files")
        print("Linux package metadata, update data and checksums verified")
    elif target.exists():
        parser.error(f"Move the previous build out of {target} first")
    elif args.command == "stage":
        stage(RELEASE)
    else:
        build()
