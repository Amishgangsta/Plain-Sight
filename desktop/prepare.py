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
"""Put together what the desktop app carries for one platform: python desktop/prepare.py linux-x64|win-x64|mac-x64|mac-arm64

Downloads fixed versions, checks each against its SHA-256, and unpacks into desktop/stage/<platform>/.
Works on any computer: nothing downloaded is run."""
import functools, hashlib, os, shutil, struct, sys, tarfile, tempfile, urllib.parse, urllib.request, zipfile
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parent
cache = here / "cache"
PB = "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-{}-install_only_stripped.tar.gz"
PYPI = "https://files.pythonhosted.org/packages/"
ZIG = ("https://ziglang.org/download/0.13.0/zig-linux-x86_64-0.13.0.tar.xz", "d45312e61ebcc48032b77bc4cf7fd6915c11fa16e4aad116b66c9468211230ea")
# platform: (Python, its SHA-256, libclang 18.1.1, its SHA-256, header folders: name -> folder in Zig's lib/libc/include)
PLATFORMS = {
    "linux-x64": (PB.format("x86_64-unknown-linux-gnu"), "482ab7e324d42b0701f9ae88a8a86e9591b84a9a89d69e91d760796474609aad",
                  PYPI + "1d/fc/716c1e62e512ef1c160e7984a73a5fc7df45166f2ff3f254e71c58076f7c/libclang-18.1.1-py2.py3-none-manylinux2010_x86_64.whl",
                  "c533091d8a3bbf7460a00cb6c1a71da93bffe148f172c7d03b1c31fbf8aa2a0b",
                  {"linux-x86_64": "x86_64-linux-musl", "linux": "generic-musl", "kernel-x86": "x86-linux-any", "kernel": "any-linux-any"}),
    "win-x64": (PB.format("x86_64-pc-windows-msvc"), "51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da",
                  PYPI + "0b/2d/3f480b1e1d31eb3d6de5e3ef641954e5c67430d5ac93b7fa7e07589576c7/libclang-18.1.1-py2.py3-none-win_amd64.whl",
                  "4dd2d3b82fab35e2bf9ca717d7b63ac990a3519c7e312f19fa8e86dcc712f7fb", {"windows": "any-windows-any"}),
    "mac-x64": (PB.format("x86_64-apple-darwin"), "c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995",
                   PYPI + "e2/e5/fc61bbded91a8830ccce94c5294ecd6e88e496cc85f6704bf350c0634b70/libclang-18.1.1-py2.py3-none-macosx_10_9_x86_64.whl",
                   "6f14c3f194704e5d09769108f03185fce7acaf1d1ae4bbb2f30a72c2400cb7c5", {"macos": "any-macos-any"}),
    "mac-arm64": (PB.format("aarch64-apple-darwin"), "608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255",
                     PYPI + "db/ed/1df62b44db2583375f6a8a5e2ca5432bbdc3edb477942b9b7c848c720055/libclang-18.1.1-py2.py3-none-macosx_11_0_arm64.whl",
                     "83ce5045d101b669ac38e6da8e58765f12da2d3aafb3b9b98d88b286a60964d8", {"macos": "any-macos-any"}),
}
# The parsers of the other languages: (file on PyPI, its SHA-256) of the parsing library, the pack that holds most
# parsers, C#, YAML and Visual Basic. The pack for macOS holds both kinds of Mac.
MAC_PACK = ("e9/38/aec1f450ae5c4796de8345442f297fcf8912c7d2e00a66d3236ff0f825ed/tree_sitter_language_pack-0.13.0-cp310-abi3-macosx_10_15_universal2.whl",
            "0e7eae812b40a2dc8a12eb2f5c55e130eb892706a0bee06215dd76affeb00d07")
PARSERS = {
    "linux-x64": [
        ("39/d1/b95f545e9fc5001b8a78636ef942a4e4e536580caa6a99e73dd0a02e87aa/tree_sitter-0.25.2-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl",
         "b43a9e4c89d4d0839de27cd4d6902d33396de700e9ff4c5ab7631f277a85ead9"),
        ("72/9d/644db031047ab1a70fc5cb6a79a4d4067080fac628375b2320752d2d7b58/tree_sitter_language_pack-0.13.0-cp310-abi3-manylinux2014_x86_64.whl",
         "0d4f261fce387ae040dae7e4d1c1aca63d84c88320afcc0961c123bec0be8377"),
        ("af/9f/ccdbf657d56536331f8b9f4730904e4342773b1042ef024b4734ed39025f/tree_sitter_c_sharp-0.25.0-cp310-abi3-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl",
         "5953bf3a8f39a968a61a387c0df8cf64bbd808ef8d4728d51d860be78a444dc4"),
        ("72/92/c4b896c90d08deb8308fadbad2210fdcc4c66c44ab4292eac4e80acb4b61/tree_sitter_yaml-0.7.2-cp310-abi3-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl",
         "f1a5c60c98b6c4c037aae023569f020d0c489fad8dc26fdfd5510363c9c29a41"),
        ("cd/69/d089c1f8e12ce743d41546650ca9a479bf99ea0eb74652ccd8939b198a4b/tree_sitter_vb_dotnet-0.3.0-cp310-abi3-manylinux_2_5_x86_64.manylinux1_x86_64.manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
         "7d2a2c6670c9f5917b3606e8a44045d1b508fc3258ede9f31a9b3a75f704dc99")],
    "win-x64": [
        ("46/f2/5f654994f36d10c64d50a192239599fcae46677491c8dd53e7579c35a3e3/tree_sitter-0.25.2-cp312-cp312-win_amd64.whl",
         "6d0302550bbe4620a5dc7649517c4409d74ef18558276ce758419cf09e578897"),
        ("97/59/2287f07723c063475d6657babed0d5569f4b499e393ab51354d529c3e7b5/tree_sitter_language_pack-0.13.0-cp310-abi3-win_amd64.whl",
         "1cdbc88a03dacd47bec69e56cc20c48eace1fbb6f01371e89c3ee6a2e8f34db1"),
        ("24/07/de6b4a5eeffba208e3cfcfe6b7456c8d6acc1c212e3a78e8c8a3360c9c30/tree_sitter_c_sharp-0.25.0-cp310-abi3-win_amd64.whl",
         "efcbb4f871a9b9ef26e73d7bd45adc5d292c288eb5b706175e9bef9fb5a4a33f"),
        ("4a/d6/8d1e1ace03db3b02e64e91daf21d1347941d1bbecc606a5473a1a605250d/tree_sitter_yaml-0.7.2-cp310-abi3-win_amd64.whl",
         "7587b5ca00fc4f9a548eff649697a3b395370b2304b399ceefa2087d8a6c9186"),
        ("c2/19/4edabceed5aaa9f0390bae115bd7a68f8e3b4fbe3c893c1e79bf060ec0a1/tree_sitter_vb_dotnet-0.3.0-cp310-abi3-win_amd64.whl",
         "f5615797aa1c5d98f1906eeda5ad3a78667069bd51b78ddf143118aaff57801e")],
    "mac-x64": [
        ("3c/9e/20c2a00a862f1c2897a436b17edb774e831b22218083b459d0d081c9db33/tree_sitter-0.25.2-cp312-cp312-macosx_10_13_x86_64.whl",
         "ddabfff809ffc983fc9963455ba1cecc90295803e06e140a4c83e94c1fa3d960"),
        MAC_PACK,
        ("00/74/cbbd8e022b202a204680298767b03ac4626923ce24a1749da152e60983e6/tree_sitter_c_sharp-0.25.0-cp310-abi3-macosx_10_9_x86_64.whl",
         "c69f5c7edbb2382da8a5671a67a8a0ccc6dfd99c43eae1b6ba540cabcbc5dcd9"),
        ("38/29/c0b8dbff302c49ff4284666ffb6f2f21145006843bb4c3a9a85d0ec0b7ae/tree_sitter_yaml-0.7.2-cp310-abi3-macosx_10_9_x86_64.whl",
         "7e269ddcfcab8edb14fbb1f1d34eed1e1e26888f78f94eedfe7cc98c60f8bc9f"),
        # Its project offers none for Intel Macs: build-vb-mac.sh made this one.
        ("prebuilt/vb_dotnet-mac-x64.abi3.so", "f3f1e0d5865189c5847475b52e8699b82b396226fd5efa65407316175e5cb5d3")],
    "mac-arm64": [
        ("ef/04/8512e2062e652a1016e840ce36ba1cc33258b0dcc4e500d8089b4054afec/tree_sitter-0.25.2-cp312-cp312-macosx_11_0_arm64.whl",
         "c0c0ab5f94938a23fe81928a21cc0fac44143133ccc4eb7eeb1b92f84748331c"),
        MAC_PACK,
        ("68/c3/023af071db43606de3e00e5a19cf018b45c48eb4d53d96f5116f7fd912cb/tree_sitter_c_sharp-0.25.0-cp310-abi3-macosx_11_0_arm64.whl",
         "54ed60ae729fa2d8e25165425f5af05461d7406dcb9684c7c14cee124414ffc8"),
        ("18/0d/15a5add06b3932b5e4ce5f5e8e179197097decfe82a0ef000952c8b98216/tree_sitter_yaml-0.7.2-cp310-abi3-macosx_11_0_arm64.whl",
         "0807b7966e23ddf7dddc4545216e28b5a58cdadedcecca86b8d8c74271a07870"),
        ("68/22/d209d8bce9148d50e17190b8c3fb7909fa51d65ed41a83efb7d99f4aa180/tree_sitter_vb_dotnet-0.3.0-cp310-abi3-macosx_11_0_arm64.whl",
         "ad7dcf05170b429a07f05f78a2f0f5d3d46fc6174b8a7c90eec7cbfb980fca76")],
}
# The parsers taken from the pack; it holds 170. grammars.py finds them by these names.
FROM_PACK = ("asm", "bash", "c", "cobol", "css", "dart", "go", "html", "java", "kotlin", "llvm", "lua", "matlab", "objc", "php", "powershell",
             "python", "r", "ruby", "rust", "smali", "swift", "toml", "tsx", "typescript", "wat", "xml")
# The pack's own Swift parser misreads "try!" and "#" on Windows: build-swift-win.sh made this one.
INSTEAD = {("win-x64", "swift"): ("prebuilt/swift-win-x64.pyd", "5ae22fd0d8819e57e6f025f20d8fab9dd5bbd7b7ec194d014b1438b9ec3d903e")}
READER = ["VERSION", "answers.py", "analyze.py", "analyze_code.py", "analyze_har.py", "analyze_js.mjs", "analyze_json.py", "app.py", "assistant_api.py", "blocks.py",
          "build_settings.py", "filetypes.py", "grammars.py", "languages.py", "phrases.py", "platforms.py", "purpose.py", "index.html", "ui.js", "links.js", "grammar.js", "i18n.js", "messages_ui.js",
          "messages_code.js", "messages_data.js", "demo", "rules", "vendor"]
# Parts of Python the reader never uses.
UNUSED = {"test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "pydoc_data", "site-packages"}


def fetch(url, digest):
    cache.mkdir(exist_ok=True)
    file = cache / url.rsplit("/", 1)[1]
    if not file.is_file():
        print("downloading", file.name)
        part = file.with_suffix(".part")
        with urllib.request.urlopen(url) as src, open(part, "wb") as out:
            shutil.copyfileobj(src, out)
        part.replace(file)
    with open(file, "rb") as f:
        found = hashlib.file_digest(f, "sha256").hexdigest()
    if found != digest:
        file.unlink()
        sys.exit(f"{file.name}: SHA-256 does not match ({found})")
    return file


def replace_tree(dest, fill):
    """Build a new folder, then put it at dest. If the old folder cannot be removed, it is left untouched."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="." + dest.name + "-", dir=dest.parent))
    try:
        fill(tmp)
        if dest.exists():
            shutil.rmtree(dest)
        os.rename(tmp, dest)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return dest


@functools.cache
def zig():
    """Unpacked afresh each time, so the headers are always those of the checked download."""
    def fill(tmp):
        with tarfile.open(fetch(*ZIG)) as t:
            t.extractall(tmp, filter="data")
    dest = replace_tree(cache / "zig-unpack", fill)
    folders = [p for p in dest.iterdir() if p.is_dir()]
    if len(folders) != 1:
        shutil.rmtree(dest)
        raise RuntimeError("The header archive did not unpack to one folder.")
    return folders[0]


def one_mac(data, name):
    """The part for one kind of Mac out of a program file made for both. Each part carries its own signature."""
    if data[:4] != b"\xca\xfe\xba\xbe":
        return data
    wanted = {"mac-x64": 0x01000007, "mac-arm64": 0x0100000C}[name]
    for i in range(struct.unpack(">I", data[4:8])[0]):
        kind, _, start, size, _ = struct.unpack(">5I", data[8 + i * 20 : 28 + i * 20])
        if kind == wanted:
            return data[start : start + size]
    sys.exit(f"no part for {name}")


def prebuilt(file, digest):
    data = (here / file).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        sys.exit(f"{file}: SHA-256 does not match")
    return data


def add_parsers(name, site):
    """The parsing library, and one file per language in plainsight_grammars/."""
    library, pack, *single = PARSERS[name]
    with zipfile.ZipFile(fetch(PYPI + library[0], library[1])) as z:
        for info in z.infolist():
            if info.filename.startswith("tree_sitter/") and not info.is_dir() and not info.filename.endswith((".pyi", ".typed")):
                to = site / info.filename
                to.parent.mkdir(parents=True, exist_ok=True)
                to.write_bytes(z.read(info))
    grammars = site / "plainsight_grammars"
    grammars.mkdir()
    end = ".pyd" if name.startswith("win") else ".abi3.so"
    with zipfile.ZipFile(fetch(PYPI + pack[0], pack[1])) as z:
        for grammar in FROM_PACK:
            own = INSTEAD.get((name, grammar))
            data = prebuilt(*own) if own else z.read(f"tree_sitter_language_pack/bindings/{grammar}{end}")
            (grammars / (grammar + end)).write_bytes(one_mac(data, name) if name.startswith("mac") else data)
    for grammar, (file, digest) in zip(("c_sharp", "yaml", "vb_dotnet"), single, strict=True):
        if file.startswith("prebuilt/"):
            data = prebuilt(file, digest)
        else:
            with zipfile.ZipFile(fetch(PYPI + file, digest)) as z:
                data = z.read(f"tree_sitter_{grammar}/_binding{end}")
        (grammars / (grammar + end)).write_bytes(data)


def prepare(name):
    python, python_sum, clang, clang_sum, headers = PLATFORMS[name]
    stage = here / "stage" / name

    def build(folder):
        with tarfile.open(fetch(python, python_sum)) as t:
            t.extractall(folder, filter="data")
        home = folder / "python"
        lib = home / "Lib" if name.startswith("win") else home / "lib" / "python3.12"
        for unused in UNUSED:
            shutil.rmtree(lib / unused, ignore_errors=True)
        for extra in ("include", "share", "tcl", "libs", "Scripts"):
            shutil.rmtree(home / extra, ignore_errors=True)
        for pattern in ("DLLs/_test*", "DLLs/tcl86t.dll", "DLLs/tk86t.dll", "DLLs/_tkinter.pyd", "lib/tcl*", "lib/tk*", "lib/itcl*", "lib/thread*",
                        "lib/libtcl*", "lib/libtk*", "lib/pkgconfig", "lib/python3.12/config-3.12*", "lib/python3.12/lib-dynload/_test*",
                        "lib/python3.12/lib-dynload/_tkinter*", "bin/pip*", "bin/idle*", "bin/2to3*", "bin/pydoc*", "bin/python*-config"):
            for p in home.glob(pattern):
                shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()

        licences = folder / "licenses"
        licences.mkdir()
        site = lib / "site-packages"
        with zipfile.ZipFile(fetch(clang, clang_sum)) as z:
            for info in z.infolist():
                if "/platlib/clang/" in info.filename and not info.is_dir():
                    to = site / "clang" / info.filename.split("/platlib/clang/")[1]
                    to.parent.mkdir(parents=True, exist_ok=True)
                    to.write_bytes(z.read(info))
                elif info.filename.endswith("LICENSE.TXT"):
                    (licences / "libclang.txt").write_bytes(z.read(info))

        if not (licences / "libclang.txt").is_file():
            sys.exit("libclang came without its licence")
        add_parsers(name, site)

        reader = folder / "reader"
        reader.mkdir()
        for item in READER:
            if (root / item).is_dir():
                # Python's own leftovers name folders of the computer that made them.
                shutil.copytree(root / item, reader / item, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy2(root / item, reader / item)

        source = zig()
        headers_dir = reader / "headers"
        (headers_dir / "site").mkdir(parents=True)
        # libc++ gets this one file from its own build; the reader never runs the code, so it can be empty.
        (headers_dir / "site" / "__assertion_handler").write_text("#define _LIBCPP_ASSERTION_HANDLER(message) ((void)0)\n")
        shutil.copytree(source / "lib/libcxx/include", headers_dir / "libcxx")
        shutil.copytree(source / "lib/include", headers_dir / "clang")
        for to, origin in headers.items():
            shutil.copytree(source / "lib/libc/include" / origin, headers_dir / to)

        shutil.copy2(next(p for p in (home / "LICENSE.txt", lib / "LICENSE.txt") if p.is_file()), licences / "python.txt")
        for file, origin in {"zig.txt": "LICENSE", "libcxx.txt": "lib/libcxx/LICENSE.TXT",
                             **({"mingw-w64.txt": "lib/libc/mingw/COPYING"} if "windows" in headers else {}),
                             **({"musl.txt": "lib/libc/musl/COPYRIGHT"} if "linux" in headers else {})}.items():
            shutil.copy2(source / origin, licences / file)
        shutil.copy2(root / "LICENSE", licences / "plainsight.txt")
        shutil.copy2(root / "vendor/acorn/LICENSE", licences / "acorn.txt")
        shutil.copy2(root / "vendor/grammars/LICENSES.txt", licences / "parsers.txt")
        shutil.copy2(here / "THIRD-PARTY.md", licences / "THIRD-PARTY.md")

        for p in folder.rglob("*"):
            if p.is_file() and str(root).encode() in p.read_bytes():
                sys.exit(f"{p.relative_to(folder)} names a folder of this computer")

    replace_tree(stage, build)
    print("ready:", stage)


if __name__ == "__main__":
    if not sys.argv[1:] or any(a not in PLATFORMS for a in sys.argv[1:]):
        sys.exit("usage: python desktop/prepare.py " + " | ".join(PLATFORMS))
    for a in sys.argv[1:]:
        prepare(a)
