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
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import linux_release as release


class LinuxReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.image = self.folder / release.IMAGE
        self.image.write_bytes(bytes(range(256)) * 128)
        self.meta = self.folder / release.FILES[1]
        subprocess.run(["zsyncmake", "-u", f"{release.BASE}/{release.IMAGE}",
                        "-o", self.meta, release.IMAGE], cwd=self.folder, check=True)

    def test_valid_pair(self):
        release.verify_zsync(self.folder)

    def test_invalid_block_data_and_wrong_address(self):
        data = self.meta.read_bytes()
        header = data.split(b"\n\n")[0]
        for bad in (header + b"\n\n", data[:-1], data[:-7],
                    data[:-1] + bytes([data[-1] ^ 1]),
                    data.replace(b"github.com", b"example.org")):
            with self.subTest(size=len(bad)):
                self.meta.write_bytes(bad)
                with self.assertRaises(ValueError):
                    release.verify_zsync(self.folder)

    def test_menu_entry_does_not_list_folders(self):
        program = "/opt/PlainSight/plainsight"
        menu = f"[Desktop Entry]\nName=PlainSight\nExec={program} %U\n"
        release.verify_launcher(menu, program)
        hidden = menu + "NoDisplay=true\nMimeType=inode/directory;\nInitialPreference=0\n"
        for bad in (menu + "MimeType=inode/directory;\n", hidden, menu + "NoDisplay=true\n",
                    menu.replace("%U", "%U %F"), menu.replace("%U", "/tmp/other %U")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                release.verify_launcher(bad, program)
        self.assertNotIn("deb", release.PACKAGE["build"])

    def test_menu_entry_never_switches_the_sandbox_off(self):
        for program in ("AppRun", "/opt/PlainSight/plainsight"):
            menu = f"[Desktop Entry]\nName=PlainSight\nExec={program} %U\n"
            release.verify_launcher(menu, program)
            for bad in (menu.replace("%U", "--no-sandbox %U"),
                        menu + f"\n[Desktop Action new]\nExec={program} --no-sandbox\n"):
                with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "sandbox"):
                    release.verify_launcher(bad, program)
        # Without this, electron-builder writes --no-sandbox into the AppImage's menu entry.
        self.assertEqual(release.PACKAGE["build"]["appImage"]["executableArgs"], [])

    def test_stale_image(self):
        self.image.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            release.verify_zsync(self.folder)

    def test_missing_deb_never_creates_a_release(self):
        output = self.folder / "output"
        with patch.object(release, "RELEASE", output):
            with self.assertRaises(FileNotFoundError):
                release.stage(self.folder)
        self.assertEqual(list(output.iterdir()), [])

    def test_failed_verification_preserves_other_builds(self):
        output = self.folder / "output"
        output.mkdir()
        sentinel = output / "prior"
        sentinel.write_text("previous")
        (self.folder / release.DEB).write_bytes(b"bad")
        self.meta.write_bytes(b"truncated")
        with patch.object(release, "RELEASE", output):
            with self.assertRaises(ValueError):
                release.stage(self.folder)
        self.assertEqual(list(output.iterdir()), [sentinel])
        self.assertEqual(sentinel.read_text(), "previous")


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/bash\n" + text)
    path.chmod(0o755)


class AppRunTests(unittest.TestCase):
    """Runs the launcher itself, with stand-ins for the program, the namespace test and the message window."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.app, self.tools = self.folder / "app dir", self.folder / "tools"
        self.app.mkdir()
        shutil.copy(release.APPRUN, self.app / "AppRun")
        script(self.app / "plainsight", """printf '%s\\n' "$@" > "$SEEN/arguments"
echo "${ELECTRON_DISABLE_SANDBOX-unset}" > "$SEEN/variable"
[ -z "${SIGNAL:-}" ] || kill -"$SIGNAL" $$
exit "${CODE:-0}"
""")
        script(self.tools / "unshare", 'exit "${NAMESPACES:-0}"\n')
        for name in ("zenity", "kdialog"):
            script(self.tools / name, 'echo "$@" >> "$SEEN/window"\n')

    def run_app(self, *arguments, **variables):
        for name in ("arguments", "variable", "window"):
            (self.folder / name).unlink(missing_ok=True)
        env = {"PATH": f"{self.tools}:{os.environ['PATH']}", "SEEN": str(self.folder), **variables}
        return subprocess.run([self.app / "AppRun", *arguments], env=env, capture_output=True, text=True,
                              timeout=30)

    def passed(self):
        return (self.folder / "arguments").read_text().splitlines()

    def test_never_adds_or_passes_on_no_sandbox(self):
        wanted = ["--json", "a folder/é 漢.py", "", "*", "--remote-debugging-port=1"]
        asked = ["--no-sandbox", *wanted, "-no-sandbox", "--no-sandbox=1"]
        for namespaces in ("0", "1", "127"):
            for arguments, expected in ((wanted, wanted), (asked, wanted), (["--no-sandbox"], [""])):
                with self.subTest(namespaces=namespaces, arguments=arguments):
                    result = self.run_app(*arguments, NAMESPACES=namespaces, ELECTRON_DISABLE_SANDBOX="1")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    # The stand-in prints one empty line when it gets nothing.
                    self.assertEqual(self.passed(), expected)
                    self.assertEqual((self.folder / "variable").read_text(), "unset\n")

    def test_unsupported_system_stops_and_says_why(self):
        for signal in ("ILL", "TRAP", "ABRT", "SEGV"):
            with self.subTest(signal=signal):
                result = self.run_app("file.py", NAMESPACES="1", SIGNAL=signal)
                self.assertGreater(result.returncode, 128)
                self.assertIn("error: PlainSight stopped.", result.stderr)
                self.assertIn("security sandbox", (self.folder / "window").read_text())
                # Started once, with the sandbox: no second try without it.
                self.assertEqual(self.passed(), ["file.py"])
        result = self.run_app(NAMESPACES="1", SIGNAL="TRAP", PLAINSIGHT_QUIET="1")
        self.assertIn("error: ", result.stderr)
        self.assertFalse((self.folder / "window").exists())

    def test_other_endings_keep_their_code_and_add_nothing(self):
        for variables, code in (({"NAMESPACES": "1", "CODE": "1"}, 1), ({"NAMESPACES": "1"}, 0),
                                ({"NAMESPACES": "1", "SIGNAL": "TERM"}, 143), ({"CODE": "3"}, 3)):
            with self.subTest(variables=variables):
                result = self.run_app(**variables)
                self.assertEqual(result.returncode, code)
                self.assertNotIn("error: ", result.stderr)
                self.assertFalse((self.folder / "window").exists())


class AppImageTests(unittest.TestCase):
    """A small image laid out like electron-builder's, with a shell script in place of the AppImage runtime."""

    ENTRY = "[Desktop Entry]\nName=PlainSight\nExec=AppRun %U\n" + "".join(
        f"X-AppImage-{key}={value}\n" for key, value in release.ENTRY.items())

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def image(self, entry=ENTRY):
        root, packed = self.folder / "built", self.folder / "packed"
        script(root / "AppRun", 'exec "$APPDIR/plainsight" --no-sandbox "$@"\n')
        script(root / "plainsight", "exit 0\n")
        (root / "plainsight.desktop").write_text(entry)
        (root / "usr").mkdir()
        (root / "usr" / "data").write_bytes(bytes(range(256)) * 1024)
        (root / ".DirIcon").symlink_to("usr/data")
        subprocess.run(["mksquashfs", root, packed, "-comp", "gzip", "-all-root", "-quiet", "-no-progress"],
                       check=True)
        runtime = '#!/bin/sh\n[ "$1" = --appimage-offset ] && echo {:06}\nexit 0\n'
        runtime = runtime.format(len(runtime.format(0)))
        image = self.folder / release.IMAGE
        image.write_bytes(runtime.encode() + packed.read_bytes())
        image.chmod(0o755)
        return image, runtime.encode()

    def test_launcher_is_replaced_and_the_rest_kept(self):
        image, runtime = self.image()
        with self.assertRaisesRegex(ValueError, "AppRun"):
            release.verify_desktop(image, release.ENTRY)
        with patch.object(release, "append_blockmap") as blockmap:
            release.keep_sandbox(image)
        blockmap.assert_called_once_with(image)
        release.verify_desktop(image, release.ENTRY)
        self.assertTrue(image.read_bytes().startswith(runtime))
        self.assertTrue(os.access(image, os.X_OK))
        after = self.folder / "after"
        subprocess.run(["unsquashfs", "-no-progress", "-o", str(len(runtime)), "-d", after, image],
                       stdout=subprocess.DEVNULL, check=True)
        before = self.folder / "built"
        self.assertEqual(sorted(p.relative_to(after) for p in after.rglob("*")),
                         sorted(p.relative_to(before) for p in before.rglob("*")))
        for name in ("plainsight", "plainsight.desktop", "usr/data"):
            self.assertEqual((after / name).read_bytes(), (before / name).read_bytes())
            self.assertEqual((after / name).stat().st_mode, (before / name).stat().st_mode)
        self.assertEqual(os.readlink(after / ".DirIcon"), "usr/data")
        self.assertEqual((after / "AppRun").stat().st_mode & 0o777, 0o755)

    def test_unsafe_menu_entry_is_refused_in_a_built_image(self):
        image, _ = self.image(self.ENTRY.replace("AppRun %U", "AppRun --no-sandbox %U"))
        with patch.object(release, "append_blockmap"):
            release.keep_sandbox(image)
        with self.assertRaisesRegex(ValueError, "sandbox"):
            release.verify_desktop(image, release.ENTRY)
