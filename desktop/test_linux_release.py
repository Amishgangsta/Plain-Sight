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
from pathlib import Path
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
