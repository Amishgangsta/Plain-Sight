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
"""Makes the small updates out of finished packages, and the signed list PlainSight reads. Never publishes.

  python3 make_updates.py linux     PlainSight-<version>-Update-Linux.run, for the Debian package and the AppImage
  python3 make_updates.py windows   PlainSight-<version>-Update-Windows.exe
  python3 make_updates.py sign      update.json, signed with the key only the publisher has
  python3 make_updates.py verify    checks all three against the packages

The public packages an update starts from are in cache/bases/<version>/, exactly as published."""
import argparse, base64, functools, hashlib, importlib.util, io, json, lzma, os, re, shutil, struct, subprocess, sys, tarfile, tempfile, uuid, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE = json.loads((HERE / "package.json").read_text())
VERSION = PACKAGE["version"]
RELEASE = HERE / "release"
BASES = HERE / "cache" / "bases"
LINUX = f"PlainSight-{VERSION}-Update-Linux.run"
WINDOWS = f"PlainSight-{VERSION}-Update-Windows.exe"
KEY = Path(os.environ.get("PLAINSIGHT_SIGNING_KEY") or Path.home() / ".config/plainsight-signing/update-key.pem")
# electron-builder names the registry entries of an app after this.
WINDOWS_KEY = str(uuid.uuid5(uuid.UUID("50e065bc-3134-11e6-9bab-38c9862bdaf3"), PACKAGE["build"]["appId"]))
NSIS = Path.home() / ".cache/electron-builder/nsis"
PROGRAM = "PlainSight.exe"
DEB, IMAGE, SETUP = "PlainSight-*-amd64.deb", "PlainSight-*-x86_64.AppImage", "PlainSight-Setup-*.exe"
# Every version people may have. After a release, its version is added here.
PUBLIC = {DEB: ("1.3.0", "1.4.0", "1.5.0"), IMAGE: ("1.3.0", "1.4.0", "1.5.0"), SETUP: ("1.3.0", "1.5.0")}
# Exchanged last: they tell which version a copy is.
LAST = ["resources/reader/VERSION", "resources/app.asar"]

spec = importlib.util.spec_from_file_location("plainsight_update", HERE / "update/__main__.py")
engine = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(engine)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def order(version):
    return tuple(map(int, version.split(".")))


def bases(pattern):
    found = {p.parent.name: p for p in BASES.glob("*/" + pattern) if order(p.parent.name) < order(VERSION)}
    if missing := [v for v in PUBLIC[pattern] if v not in found]:
        sys.exit(f"Public packages {pattern} of {missing} are not in {BASES}")
    for version, p in found.items():
        sums = dict(reversed(line.split(None, 1)) for line in (p.parent / "SHA256SUMS.txt").read_text().splitlines())
        if sums.get(p.name) != engine.digest(p):
            sys.exit(f"{p} is not the published file")
    return dict(sorted(found.items(), key=lambda i: order(i[0])))


@functools.lru_cache(maxsize=2)
def chunks(path):
    """The file in pieces cut by content (electron-builder's own tool): [(checksum, start, size)]."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "map"
        tool = HERE / "node_modules/app-builder-bin/linux/x64/app-builder"
        subprocess.run([tool, "blockmap", "--input", path, "--output", out, "--compression", "deflate"], check=True, stdout=subprocess.DEVNULL)
        import zlib
        file = json.loads(zlib.decompress(out.read_bytes(), -15))["files"][0]
    at, found = 0, []
    for check, size in zip(file["checksums"], file["sizes"], strict=True):
        found.append((check, at, size))
        at += size
    if at != Path(path).stat().st_size:
        sys.exit(f"Unexpected block map of {path}")
    return found


def difference(old, new, parts, known):
    """Steps that make `new` out of `old` and the parts. Pieces the update already holds are used again."""
    where = {c: (start, size) for c, start, size in chunks(old)}
    steps = []
    with open(new, "rb") as n, open(old, "rb") as o:
        for check, start, size in chunks(new):
            n.seek(start)
            data = n.read(size)
            at = where.get(check)
            if at and at[1] == size:
                o.seek(at[0])
                if o.read(size) != data:
                    at = None
            else:
                at = None
            if at:
                step = [1, at[0], size]
            else:
                if check not in known:
                    known[check] = len(parts)
                    parts += data
                step = [0, known[check], size]
            if steps and steps[-1][0] == step[0] and steps[-1][1] + steps[-1][2] == step[1]:
                steps[-1][2] += size
            else:
                steps.append(step)
    return steps


def ar(control, data_size):
    """The start of a .deb whose data archive follows, and what comes after it."""
    def member(name, size):
        return f"{name:<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{size:<10}`\n".encode()
    head = b"!<arch>\n" + member("debian-binary", 4) + b"2.0\n" + member("control.tar", len(control)) + control + b"\n" * (len(control) % 2)
    return head + member("data.tar", data_size), b"\n" * (data_size % 2)


def deb_update(new, olds):
    def tar(deb, what):
        return subprocess.check_output(["dpkg-deb", what, deb])

    def files(data):
        return [m for m in tarfile.open(fileobj=io.BytesIO(data)) if m.isfile()]

    def content(data, m):
        return data[m.offset_data:m.offset_data + m.size]

    everywhere = None
    for old in olds.values():
        data = tar(old, "--fsys-tarfile")
        have = {(m.name, sha(content(data, m))) for m in files(data)}
        everywhere = have if everywhere is None else everywhere & have
    data = tar(new, "--fsys-tarfile")
    head, tail = ar(tar(new, "--ctrl-tarfile"), len(data))
    parts, plan, at = bytearray(), [], 0

    def literal(block):
        if block:
            plan.append(["new", len(parts), len(block)])
            parts.extend(block)

    literal(head)
    for m in files(data):
        found = sha(content(data, m))
        # Some systems leave out documentation, so it always comes with the update.
        if m.size > 2000 and (m.name, found) in everywhere and not m.name.startswith("./usr/share/doc/"):
            literal(data[at:m.offset_data])
            plan.append(["keep", m.name.lstrip("."), m.size, found])
            at = m.offset_data + m.size
    literal(data[at:] + tail)
    h, size = hashlib.sha256(), 0
    fields = {m.name: content(data, m) for m in files(data)}
    source = io.BytesIO(bytes(parts))
    for step in plan:
        block = bytes(parts[step[1]:step[1] + step[2]]) if step[0] == "new" else fields["." + step[1]]
        h.update(block)
        size += len(block)
    del source
    return {"from": list(olds), "plan": plan, "sha256": h.hexdigest(), "size": size}, bytes(parts)


def image_update(new, olds):
    parts, known, about = bytearray(), {}, {}
    for version, old in olds.items():
        steps = difference(old, new, parts, known)
        about[version] = {"size": old.stat().st_size, "sha256": engine.digest(old), "steps": steps}
    return {"from": about, "sha256": engine.digest(new), "size": new.stat().st_size}, bytes(parts)


def unpack_setup(setup, folder):
    """The program files inside a Windows installer, as they are after installing."""
    seven = next((s for s in ("7z", "7zz", "7za") if shutil.which(s)), None) or sys.exit("Missing build tool: 7z")
    inner = folder / "inner"
    subprocess.run([seven, "x", "-y", f"-o{inner}", setup, "$PLUGINSDIR/app-64.7z"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([seven, "x", "-y", f"-o{folder / 'app'}", inner / "$PLUGINSDIR/app-64.7z"], check=True, stdout=subprocess.DEVNULL)
    shutil.rmtree(inner)
    return folder / "app"


def tree(root):
    return {p.relative_to(root).as_posix(): p for p in sorted(root.rglob("*")) if p.is_file()}


def windows_update(new, olds):
    parts, known = bytearray(), {}
    with tempfile.TemporaryDirectory(dir=RELEASE) as tmp:
        now = tree(unpack_setup(new, Path(tmp) / "new"))
        before = {v: tree(unpack_setup(p, Path(tmp) / v)) for v, p in olds.items()}
        sums = {n: engine.digest(p) for n, p in now.items()}
        old_sums = {v: {n: engine.digest(p) for n, p in files.items()} for v, files in before.items()}
        same, changed, removed = {}, {}, {}
        for name, p in now.items():
            states = {v: s.get(name, "") for v, s in old_sums.items()}
            if set(states.values()) == {sums[name]}:
                same[name] = sums[name]
                continue
            ways = {}
            for version, state in states.items():
                if state in ways or state == sums[name]:
                    continue
                if state and p.stat().st_size > 100_000:
                    ways[state] = difference(before[version][name], p, parts, known)
                else:
                    data = p.read_bytes()
                    if sha(data) not in known:
                        known[sha(data)] = len(parts)
                        parts += data
                    ways[state] = [[0, known[sha(data)], len(data)]]
            changed[name] = {"sha256": sums[name], "size": p.stat().st_size, "from": ways}
        for version, s in old_sums.items():
            for name, found in s.items():
                if name not in now:
                    removed.setdefault(name, [])
                    if found not in removed[name]:
                        removed[name].append(found)
    about = {"from": list(olds), "program": PROGRAM, "key": WINDOWS_KEY, "last": LAST, "same": same, "changed": changed, "removed": removed}
    return about, bytes(parts)


def words():
    """The engine's texts in every language, taken from the page's own catalogue."""
    source = (HERE / "update/__main__.py").read_text()
    codes = re.findall(r"'?([\w-]+)'?:'", re.search(r"const languages=\{(.*?)\}", (HERE.parent / "i18n.js").read_text()).group(1))
    rows = {}
    for line in (HERE.parent / "messages_ui.js").read_text().splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) == len(codes) and json.dumps(cells[0], ensure_ascii=False) in source:
            rows[cells[0]] = cells
    used = set(re.findall(r'^[A-Z]+ = "([^"]+)"$', source, re.M)) | set(re.findall(r'\bt\("([^"]+)"', source))
    missing = {u for u in used if not u.startswith(("http", "."))} - set(rows)
    if missing:
        sys.exit(f"Texts without translations: {sorted(missing)}")
    return {"codes": codes, "rows": rows}


def archive(path, sections, start=b""):
    header = {"version": VERSION}
    with open(path, "wb") as f:
        f.write(start)
        with zipfile.ZipFile(f, "w") as z:
            def add(name, data):
                z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data)
            for kind, (about, parts) in sections.items():
                header[kind] = {**about, "parts": sha(parts)}
                add(kind + ".xz", lzma.compress(parts, preset=9))
            add("__main__.py", (HERE / "update/__main__.py").read_bytes())
            add("messages.json", json.dumps(words(), ensure_ascii=False).encode())
            z.writestr(zipfile.ZipInfo("header.json", (2026, 1, 1, 0, 0, 0)), json.dumps(header), zipfile.ZIP_DEFLATED)


def finished(name):
    """A file out of the finished release: from release/, or from the checked Linux folder in it."""
    for p in (RELEASE / f"linux-{VERSION}" / name, RELEASE / name):
        if p.is_file():
            return p
    sys.exit(f"Build this first: {name}")


def linux():
    deb = deb_update(finished(DEB.replace("*", VERSION)), bases(DEB))
    image = image_update(finished(IMAGE.replace("*", VERSION)), bases(IMAGE))
    out = RELEASE / LINUX
    archive(out, {"deb": deb, "appimage": image}, (HERE / "update/linux.sh").read_text().replace("@VERSION@", VERSION).encode())
    out.chmod(0o755)
    print(out, f"{out.stat().st_size / 1e6:.1f} MB")


def icon(path):
    """The program's pictures as one Windows icon."""
    pictures = [(HERE / f"build/icons/{s}x{s}.png").read_bytes() for s in (16, 32, 64, 128, 256)]
    at, head = 6 + 16 * len(pictures), struct.pack("<3H", 0, 1, len(pictures))
    for s, p in zip((16, 32, 64, 128, 0), pictures):
        head += struct.pack("<4B2H2I", s, s, 0, 0, 1, 32, len(p), at)
        at += len(p)
    path.write_bytes(head + b"".join(pictures))


def windows():
    about, parts = windows_update(finished(SETUP.replace("*", VERSION)), bases(SETUP))
    out = RELEASE / WINDOWS
    with tempfile.TemporaryDirectory(dir=RELEASE) as tmp:
        archive(Path(tmp) / "update.zip", {"windows": (about, parts)})
        # The update runs with the Python inside PlainSight. Only when that Python changes is a copy of it used.
        copy = any(n.startswith("resources/python/") for n in [*about["changed"], *about["removed"]])
        icon(Path(tmp) / "icon.ico")
        maker = NSIS / "nsis-3.0.4.1-nsis-3.0.4.1"
        subprocess.run([maker / "linux/makensis", "-V2", "-WX", "-INPUTCHARSET", "UTF8", f"-DVERSION={VERSION}", f"-DKEY={WINDOWS_KEY}",
                        f"-DPAYLOAD={tmp}/update.zip", f"-DOUT={out}", f"-DICON={tmp}/icon.ico", *(["-DCOPY_PYTHON"] if copy else []),
                        HERE / "update/windows.nsi"], check=True, env={**os.environ, "NSISDIR": str(maker)})
    print(out, f"{out.stat().st_size / 1e6:.1f} MB, {len(about['changed'])} files changed, {len(about['removed'])} removed" + (", with its own Python copy" if copy else ""))


def opened(name, folder):
    """The finished update file as the engine reads it; the Windows one is taken out of its program first."""
    p = RELEASE / name
    if not p.is_file():
        sys.exit(f"Build this first: {name}")
    if name == WINDOWS:
        subprocess.run(["7z", "x", "-y", f"-o{folder}", p, "update.zip", "-r"], check=True, stdout=subprocess.DEVNULL)
        p = next(Path(folder).rglob("update.zip"))
    update = engine.Update(p)
    if update.version != VERSION:
        sys.exit(f"{name} is for {update.version}")
    return update


def listing():
    updates = {}
    with tempfile.TemporaryDirectory() as tmp:
        for system, name, kinds in (("linux", LINUX, ("deb", "appimage")), ("windows", WINDOWS, ("windows",))):
            header = opened(name, tmp).header
            versions = [v for v in header[kinds[0]]["from"] if all(v in header[k]["from"] for k in kinds)]
            p = RELEASE / name
            updates[system] = {"name": name, "size": p.stat().st_size, "sha256": engine.digest(p), "from": versions}
    return json.dumps({"program": "PlainSight", "version": VERSION, "updates": updates}, indent=1)


def same_app(folder, what):
    """The program inside a package must be this version and know this key."""
    asar = (folder / "resources/app.asar").read_bytes()
    for wanted in (f'"version": "{VERSION}"', f'"updateKey": "{PACKAGE["updateKey"]}"'):
        if wanted.encode() not in asar:
            sys.exit(f"{what} does not hold {wanted}")
    if (folder / "resources/reader/VERSION").read_text().strip() != VERSION:
        sys.exit(f"The reader in {what} is another version")


def rebuilt():
    """Do what every person's computer will do, with every public version, and compare with the full packages."""
    quiet = lambda step: None
    with tempfile.TemporaryDirectory(dir=RELEASE) as tmp:
        tmp = Path(tmp)
        update, deb, image, setup = opened(LINUX, tmp), *(finished(p.replace("*", VERSION)) for p in (DEB, IMAGE, SETUP))
        # The rebuilt package is not compressed, so its files and its control part (scripts, needs) are compared, not the file itself.
        def both(package):
            return [sha(subprocess.check_output(["dpkg-deb", part, package])) for part in ("--fsys-tarfile", "--ctrl-tarfile")]

        full = both(deb)
        subprocess.run(["dpkg-deb", "-x", deb, tmp / "deb"], check=True)
        same_app(tmp / "deb/opt/PlainSight", deb.name)
        for version, old in bases(DEB).items():
            subprocess.run(["dpkg-deb", "-x", old, tmp / version], check=True)
            with open(tmp / "new.deb", "wb") as out:
                out.writelines(engine.package(update.header["deb"]["plan"], update.parts("deb"), tmp / version))
            if engine.digest(tmp / "new.deb") != update.header["deb"]["sha256"] or both(tmp / "new.deb") != full:
                sys.exit(f"The Debian update from {version} does not make the full package")
            print(f"Debian {version} -> {VERSION}: the same as the full package")
            shutil.rmtree(tmp / version)
        for version, old in bases(IMAGE).items():
            shutil.copy2(old, tmp / old.name)
            place = Path(engine.update_appimage(update, quiet, tmp / old.name))
            if engine.digest(place) != engine.digest(image):
                sys.exit(f"The AppImage update from {version} does not make the full AppImage")
            print(f"AppImage {version} -> {VERSION}: the same as the full AppImage")
            place.unlink()
        update, now = opened(WINDOWS, tmp), unpack_setup(setup, tmp / "windows")
        same_app(now, setup.name)
        wanted = {n: engine.digest(p) for n, p in tree(now).items()}
        for version, old in bases(SETUP).items():
            copy = unpack_setup(old, tmp / ("windows" + version))
            engine.update_folder(update, quiet, copy)
            if {n: engine.digest(p) for n, p in tree(copy).items()} != wanted:
                sys.exit(f"The Windows update from {version} does not make the full program")
            print(f"Windows {version} -> {VERSION}: the same as the full program")


def openssl(*args, data=b""):
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "text").write_bytes(data)
        return subprocess.run(["openssl", *args, "-in", Path(tmp) / "text"], capture_output=True, check=True).stdout


def sign():
    if not KEY.is_file():
        sys.exit(f"The signing key is missing: {KEY}")
    public = subprocess.check_output(["openssl", "pkey", "-in", KEY, "-pubout", "-outform", "DER"])
    if base64.b64encode(public).decode() != PACKAGE["updateKey"]:
        sys.exit("This key does not belong to the PlainSight in this folder")
    text = listing()
    signature = openssl("pkeyutl", "-sign", "-rawin", "-inkey", KEY, data=text.encode())
    (RELEASE / "update.json").write_text(json.dumps({"list": text, "signature": base64.b64encode(signature).decode()}, indent=1) + "\n")
    print(RELEASE / "update.json")


def verify():
    signed = json.loads((RELEASE / "update.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "key").write_bytes(base64.b64decode(PACKAGE["updateKey"]))
        (Path(tmp) / "signature").write_bytes(base64.b64decode(signed["signature"]))
        openssl("pkeyutl", "-verify", "-rawin", "-pubin", "-keyform", "DER", "-inkey", Path(tmp) / "key", "-sigfile", Path(tmp) / "signature", data=signed["list"].encode())
    if signed["list"] != listing():
        sys.exit("The signed list does not describe these updates")
    rebuilt()
    print("Updates and signature verified")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("command", choices=["linux", "windows", "sign", "verify"])
    globals()[cli.parse_args().command]()
