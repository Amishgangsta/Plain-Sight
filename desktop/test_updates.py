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
"""The update program on small made-up copies: what it changes, what it refuses, and that a failure leaves the copy as it was."""
import contextlib, errno, importlib.util, io, json, lzma, os, shutil, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


make = load("make_updates", "make_updates.py")
engine = make.engine
sha = make.sha
quiet = lambda step: None
real_replace, real_link, real_open, real_digest = os.replace, os.link, os.open, engine.digest
NAMELESS = getattr(os, "O_TMPFILE", None)


def no_nameless_files():
    """As on FAT, exFAT and most network disks."""
    def refuse(path, flags, *a, **k):
        if flags & NAMELESS == NAMELESS:
            raise OSError(errno.EOPNOTSUPP, "Operation not supported")
        return real_open(path, flags, *a, **k)
    return mock.patch.object(engine.os, "open", refuse)


def update_file(folder, kind, about, parts, broken=False):
    path = Path(folder) / "update.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("header.json", json.dumps({"version": "2.0.0", kind: {**about, "parts": "0" * 64 if broken else sha(parts)}}))
        z.writestr("messages.json", json.dumps(make.words()))
        z.writestr(kind + ".xz", lzma.compress(parts))
    return engine.Update(path)


class Folder(unittest.TestCase):
    """Windows: files exchanged in a folder."""
    OLD = {"PlainSight.exe": b"program one", "keep.dll": b"same", "resources/app.asar": b"app one", "resources/reader/VERSION": b"1.0.0",
           "resources/reader/gone/a.py": b"old rule"}
    NEW = {"PlainSight.exe": b"program two", "keep.dll": b"same", "resources/app.asar": b"app two", "resources/reader/VERSION": b"2.0.0",
           "resources/reader/new.py": b"new rule"}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "Plain Sight é 漢"
        for name, data in self.OLD.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_bytes(data)
        (self.root / "Uninstall PlainSight.exe").write_bytes(b"made by the installer")
        parts = b"program two" + b"app two" + b"2.0.0" + b"new rule"
        # The program: "program " comes out of the old file, "two" out of the update.
        ways = {"PlainSight.exe": {sha(b"program one"): [[1, 0, 8], [0, 8, 3]]}, "resources/app.asar": {sha(b"app one"): [[0, 11, 7]]},
                "resources/reader/VERSION": {sha(b"1.0.0"): [[0, 18, 5]]}, "resources/reader/new.py": {"": [[0, 23, 8]]}}
        self.about = {"program": "PlainSight.exe", "key": "x", "last": make.LAST, "same": {"keep.dll": sha(b"same")},
                      "changed": {n: {"sha256": sha(self.NEW[n]), "size": len(self.NEW[n]), "from": w} for n, w in ways.items()},
                      "removed": {"resources/reader/gone/a.py": [sha(b"old rule")]}}
        self.update = update_file(self.tmp.name, "windows", self.about, parts)

    def files(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and p.name != "Uninstall PlainSight.exe"}

    def run_it(self):
        return engine.update_folder(self.update, quiet, self.root)

    def theirs(self, name):
        """Another program puts its own file there, in one step."""
        with open(self.root / "mine", "wb") as f:
            f.write(b"made by somebody")
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        real_replace(self.root / "mine", self.root / name)

    def stays(self, name, text):
        """The update stops, that file is left alone and all the others are the old ones."""
        with self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual((e.exception.text, self.files()), (text, {**self.OLD, name: b"made by somebody"}))

    def test_changes_only_what_differs(self):
        self.run_it()
        self.assertEqual(self.files(), self.NEW)
        self.assertFalse((self.root / "resources/reader/gone").exists())
        self.assertTrue((self.root / "Uninstall PlainSight.exe").exists())
        with self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual(e.exception.text, engine.CURRENT)

    def test_only_the_old_installer_itself_is_removed(self):
        for others in ([], ["somebody's.txt"]):
            place = Path(self.tmp.name) / f"local{len(others)}"
            folder = place / "plainsight-updater"
            folder.mkdir(parents=True)
            for name in ["installer.exe", "package.7z", *others]:
                (folder / name).write_bytes(b"x")
            with self.subTest(others), mock.patch.dict(os.environ, {"LOCALAPPDATA": str(place)}):
                engine.forget_installer()
                self.assertEqual([p.name for p in place.rglob("*") if p.is_file()], others)
                self.assertEqual(folder.exists(), bool(others))

    def test_retry_when_only_a_removal_remains(self):
        self.run_it()
        name = "resources/reader/gone/a.py"
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self.OLD[name])
        self.run_it()
        self.assertEqual(self.files(), self.NEW)

    def test_unknown_copies_stay_as_they_are(self):
        for name in ("PlainSight.exe", "keep.dll", "resources/reader/gone/a.py"):
            with self.subTest(name):
                was = (self.root / name).read_bytes()
                (self.root / name).write_bytes(b"changed by somebody")
                before = self.files()
                with self.assertRaises(engine.Stop) as e:
                    self.run_it()
                self.assertEqual((e.exception.text, self.files()), (engine.UNKNOWN, before))
                (self.root / name).write_bytes(was)
        (self.root / "keep.dll").unlink()
        with self.assertRaises(engine.Stop):
            self.run_it()

    @contextlib.contextmanager
    def exchange_fault(self, fault):
        # Windows installs additions with rename (no overwrite). Include those
        # moves in the same interruption sequence as replacements.
        rename = os.rename

        def move(a, b):
            if self.root / engine.WORK / "new" in Path(a).parents:
                return fault(a, b)
            return rename(a, b)

        with mock.patch.object(engine.os, "rename", move), mock.patch.object(engine.os, "replace", fault):
            yield

    def test_every_failure_puts_the_old_version_back(self):
        """Each exchange step fails once, as when another program holds the file."""
        real = os.replace
        for failing in range(1, 5):
            count = 0

            def replace(a, b):
                nonlocal count
                count += 1
                if count == failing:
                    raise PermissionError("held")
                return real(a, b)

            with self.subTest(failing), self.exchange_fault(replace):
                with self.assertRaises(engine.Stop) as e:
                    self.run_it()
                self.assertEqual((e.exception.text, self.files()), (engine.OPEN, self.OLD))
        self.run_it()
        self.assertEqual(self.files(), self.NEW)

    def test_power_loss_at_every_step_is_repaired_by_running_it_again(self):
        real = os.replace
        for last in range(4):
            self.setUp()
            count = 0

            def replace(a, b):
                nonlocal count
                count += 1
                if count > last:
                    raise KeyboardInterrupt
                return real(a, b)

            with self.subTest(last), self.exchange_fault(replace):
                with self.assertRaises(KeyboardInterrupt):
                    self.run_it()
                # Nothing is missing at any moment, and the copy still says it is the old version.
                self.assertLessEqual(set(self.OLD) - {"resources/reader/gone/a.py"}, set(self.files()))
                self.assertEqual((self.root / "resources/app.asar").read_bytes(), b"app one")
            self.run_it()
            self.assertEqual(self.files(), self.NEW)

    def test_interrupted_cleanup_cannot_undo_a_completed_install(self):
        remove = shutil.rmtree

        def interrupt(folder, **kwargs):
            old = Path(folder) / "old"
            if old.exists():
                remove(old)
                raise KeyboardInterrupt
            return remove(folder, **kwargs)

        with mock.patch.object(engine.shutil, "rmtree", interrupt), self.assertRaises(KeyboardInterrupt):
            self.run_it()
        with mock.patch.object(engine, "room", side_effect=engine.Stop(engine.FAILED)), self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual(e.exception.text, engine.CURRENT)
        for name, data in self.NEW.items():
            self.assertEqual((self.root / name).read_bytes(), data)

    def test_a_recovery_that_fails_keeps_the_old_files(self):
        """Power is lost in the middle; at the next try another program holds a file; the try after that works."""
        real, count = os.replace, 0

        def lost(a, b):
            nonlocal count
            count += 1
            if count > 2:
                raise KeyboardInterrupt
            return real(a, b)

        with self.exchange_fault(lost), self.assertRaises(KeyboardInterrupt):
            self.run_it()

        def held(a, b):
            raise PermissionError("held")

        aside = self.root / engine.WORK / "old"
        kept = {p: p.read_bytes() for p in aside.rglob("*") if p.is_file()}
        self.assertTrue(kept)
        with mock.patch.object(engine.os, "replace", held), self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual((e.exception.text, {p: p.read_bytes() for p in aside.rglob("*") if p.is_file()}), (engine.OPEN, kept))
        self.run_it()
        self.assertEqual(self.files(), self.NEW)

    def test_a_copy_cut_short_does_not_spoil_the_recovery(self):
        """The disk has no second names, and power is lost while the second file is copied aside."""
        real, count = shutil.copy2, 0

        def cut(a, b):
            nonlocal count
            count += 1
            if count == 2:
                Path(b).write_bytes(Path(a).read_bytes()[:1])
                raise KeyboardInterrupt
            return real(a, b)

        with mock.patch.object(engine.os, "link", mock.Mock(side_effect=OSError)):
            with mock.patch.object(engine.shutil, "copy2", cut), self.assertRaises(KeyboardInterrupt):
                self.run_it()
            self.run_it()
        self.assertEqual(self.files(), self.NEW)

    def test_a_failure_while_undoing_keeps_the_old_files(self):
        real, count = os.replace, 0

        def failing(a, b):
            nonlocal count
            count += 1
            if count > 2:
                raise OSError("disk trouble")
            return real(a, b)

        with self.exchange_fault(failing), self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual(e.exception.text, engine.FAILED)
        self.run_it()
        self.assertEqual(self.files(), self.NEW)

    def test_files_of_another_kind_in_the_recovery_folder_are_never_used(self):
        before = self.files()
        for plan in ("{}", "[]", '{"keep.dll": 1}', *(json.dumps({"keep.dll": p}) for p in (sha(b"planted"), [sha(b"same"), ""], [sha(b"planted"), sha(b"same")]))):
            with self.subTest(plan):
                planted = self.root / engine.WORK / "old/keep.dll"
                planted.parent.mkdir(parents=True, exist_ok=True)
                planted.write_bytes(b"planted")
                (self.root / engine.WORK / "plan.json").write_text(plan)
                with self.assertRaises(engine.Stop) as e:
                    self.run_it()
                self.assertEqual(e.exception.text, engine.UNKNOWN)
                self.assertEqual({n: d for n, d in self.files().items() if engine.WORK not in n}, before)

    def test_without_a_plan_nothing_is_put_back(self):
        """Left when clearing up was interrupted. It is not used, and it does not stand in the way of the next update."""
        for name in ("keep.dll", "PlainSight.exe"):
            left = self.root / engine.WORK / "old" / name
            left.parent.mkdir(parents=True, exist_ok=True)
            left.write_bytes(b"left behind")
        self.run_it()
        self.assertEqual(self.files(), self.NEW)

    def test_a_lost_plan_does_not_cost_the_old_files_while_undoing(self):
        real = os.replace

        def trouble(a, b):
            if Path(b) == self.root / "resources/app.asar":
                (self.root / engine.WORK / "plan.json").unlink()
                raise OSError("disk trouble")
            return real(a, b)

        with self.exchange_fault(trouble), self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual(e.exception.text, engine.FAILED)
        self.assertEqual((self.root / engine.WORK / "old/PlainSight.exe").read_bytes(), self.OLD["PlainSight.exe"])
        self.run_it()
        self.assertEqual(self.files(), self.NEW)

    @contextlib.contextmanager
    def held_open(self, name):
        """As on Windows while a virus scanner reads a file: it can't be moved or deleted, and no folder it is in can be renamed."""
        held = self.root / engine.WORK / "old" / name
        remove = shutil.rmtree

        def unless_held(real):
            def move(a, b):
                if held.exists() and (held in (Path(a), Path(b)) or Path(a) in held.parents):
                    raise PermissionError("in use")
                return real(a, b)
            return move

        def clear(folder, **kwargs):
            data = held.read_bytes() if held.exists() and Path(folder) in held.parents else None
            remove(folder, **kwargs)
            if data is not None:
                held.parent.mkdir(parents=True)
                held.write_bytes(data)

        with mock.patch.object(engine.os, "rename", unless_held(os.rename)), mock.patch.object(engine.os, "replace", unless_held(os.replace)), \
                mock.patch.object(engine.shutil, "rmtree", clear):
            yield

    def newer(self):
        """The update after this one, which knows both versions, and what it makes."""
        new, parts, changed = {n: b"three " + n.encode() for n in self.about["changed"]}, b"", {}
        for name, data in new.items():
            a, steps = self.about["changed"][name], [[0, len(parts), len(data)]]
            parts += data
            changed[name] = {"sha256": sha(data), "size": len(data), "from": {h: steps for h in (*a["from"], a["sha256"])}}
        return update_file(self.tmp.name, "windows", {**self.about, "changed": changed}, parts), {"keep.dll": b"same", **new}

    def test_an_open_old_file_cannot_undo_a_finished_update(self):
        with self.held_open("resources/app.asar"):
            self.run_it()
            left = {engine.WORK + "/old/resources/app.asar": self.OLD["resources/app.asar"]}
            self.assertEqual(self.files(), {**self.NEW, **left})
            with self.assertRaises(engine.Stop) as e:
                self.run_it()
            self.assertEqual((e.exception.text, self.files()), (engine.CURRENT, {**self.NEW, **left}))
            # The next update does not mix with what is still in use.
            update, new = self.newer()
            with self.assertRaises(engine.Stop) as e:
                engine.update_folder(update, quiet, self.root)
            self.assertEqual((e.exception.text, self.files()), (engine.OPEN, {**self.NEW, **left}))
        engine.update_folder(update, quiet, self.root)
        self.assertEqual(self.files(), new)

    def test_a_newer_update_repairs_an_unfinished_one(self):
        real = os.replace
        for last in range(4):
            self.setUp()
            count = 0

            def lost(a, b):
                nonlocal count
                count += 1
                if count > last:
                    raise KeyboardInterrupt
                return real(a, b)

            with self.subTest(last):
                with self.exchange_fault(lost), self.assertRaises(KeyboardInterrupt):
                    self.run_it()
                update, new = self.newer()
                engine.update_folder(update, quiet, self.root)
                self.assertEqual(self.files(), new)

    def test_a_file_changed_after_an_interrupted_update_is_never_overwritten(self):
        """Power is lost after some files were exchanged; then somebody replaces one of them."""
        real, count = os.replace, 0

        def lost(a, b):
            nonlocal count
            count += 1
            if count > 2:
                raise KeyboardInterrupt
            return real(a, b)

        with self.exchange_fault(lost), self.assertRaises(KeyboardInterrupt):
            self.run_it()
        aside = self.root / engine.WORK / "old"
        name = next(p.relative_to(aside).as_posix() for p in sorted(aside.rglob("*")) if p.is_file())
        unfinished = (self.root / name).read_bytes() if (self.root / name).exists() else None
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_bytes(b"repaired by somebody")
        before = self.files()
        with self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual((e.exception.text, self.files()), (engine.UNKNOWN, before))
        # With the unfinished update's own file there again, it can be repaired.
        (self.root / name).unlink() if unfinished is None else (self.root / name).write_bytes(unfinished)
        self.run_it()
        self.assertEqual(self.files(), self.NEW)

    def test_failed_replace_never_claims_someone_elses_file(self):
        real = os.replace
        for name in ("PlainSight.exe", "resources/reader/new.py"):
            with self.subTest(name=name):
                self.setUp()
                target = self.root / name

                def conflict(a, b):
                    if Path(a) == self.root / engine.WORK / "new" / name:
                        other = self.root / "repair"
                        other.write_bytes(b"independent repair")
                        real(other, target)
                        raise PermissionError("replacement denied")
                    return real(a, b)

                with self.exchange_fault(conflict), self.assertRaises(engine.Stop):
                    self.run_it()
                self.assertEqual(target.read_bytes(), b"independent repair")

    def interrupt_after_addition(self):
        real = os.replace
        name = "resources/reader/new.py"

        def interrupt(a, b):
            real(a, b)
            if Path(b) == self.root / name:
                raise KeyboardInterrupt

        with self.exchange_fault(interrupt), self.assertRaises(KeyboardInterrupt):
            self.run_it()
        return self.root / name

    def test_changed_addition_stops_before_any_recovery(self):
        target = self.interrupt_after_addition()
        target.write_bytes(b"independent repair")
        before = self.files()
        with self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual(e.exception.text, engine.UNKNOWN)
        self.assertEqual(self.files(), before)
        target.unlink()
        self.run_it()
        self.assertEqual(self.files(), self.NEW)

    def test_recovery_removes_an_intact_addition_even_if_retry_cannot_start(self):
        self.interrupt_after_addition()
        with mock.patch.object(engine, "room", side_effect=engine.Stop(engine.SPACE)), self.assertRaises(engine.Stop):
            self.run_it()
        self.assertEqual(self.files(), self.OLD)

    def test_addition_only_plan_has_no_backup_folder(self):
        name = "resources/reader/new.py"
        target = self.root / name
        target.write_bytes(self.NEW[name])
        work = self.root / engine.WORK
        work.mkdir()
        (work / "plan.json").write_text(json.dumps({name: ["", sha(self.NEW[name])]}))
        engine.put_back(self.root, work, self.about)
        self.assertEqual(self.files(), self.OLD)

    def test_recovery_checks_both_hashes_against_the_release(self):
        target = self.interrupt_after_addition()
        target.write_bytes(b"other")
        record = self.root / engine.WORK / "plan.json"
        plan = json.loads(record.read_text())
        plan["resources/reader/new.py"] = ["", sha(b"other")]
        record.write_text(json.dumps(plan))
        before = self.files()
        with self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual((e.exception.text, self.files()), (engine.UNKNOWN, before))

    def test_addition_not_yet_installed_is_left_alone(self):
        name = "resources/reader/new.py"
        target = self.root / name
        target.write_bytes(self.NEW[name])
        work = self.root / engine.WORK
        staged = work / "new" / name
        staged.parent.mkdir(parents=True)
        staged.write_bytes(self.NEW[name])
        (work / "plan.json").write_text(json.dumps({name: ["", sha(self.NEW[name])]}))
        engine.put_back(self.root, work, self.about)
        self.assertEqual(target.read_bytes(), self.NEW[name])

    def test_a_new_file_that_went_bad_is_taken_back(self):
        """Disk trouble: what this very update wrote is wrong, though nobody has touched it."""
        real = os.replace

        def spoiled(a, b):
            real(a, b)
            if Path(b) == self.root / "PlainSight.exe" and Path(a).parts[-2] == "new":
                was = os.stat(b)
                Path(b).write_bytes(b"program bad")
                os.utime(b, ns=(was.st_atime_ns, was.st_mtime_ns))

        with self.exchange_fault(spoiled), self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual((e.exception.text, self.files()), (engine.FAILED, self.OLD))

    def test_a_file_changed_while_the_update_runs_is_never_overwritten(self):
        """After the check, before its exchange: theirs stays, the others go back."""
        real = engine.keep
        for name in (n for n in self.OLD if n != "keep.dll"):
            self.setUp()

            def keep(file, aside, part):
                if file == self.root / name:
                    file.write_bytes(b"changed by somebody")
                real(file, aside, part)

            with self.subTest(name), mock.patch.object(engine, "keep", keep):
                with self.assertRaises(engine.Stop) as e:
                    self.run_it()
                self.assertEqual((e.exception.text, self.files()), (engine.FAILED, {**self.OLD, name: b"changed by somebody"}))

    def test_undoing_leaves_files_somebody_made_meanwhile(self):
        """One update added, one it removed: then somebody puts their own file there, and a later step fails."""
        for name in ("resources/reader/new.py", "resources/reader/gone/a.py"):
            self.setUp()

            def replace(a, b):
                if Path(b) == self.root / "resources/app.asar" and Path(a).parts[-3] == "new":
                    self.theirs(name)
                    raise OSError("disk trouble")
                return real_replace(a, b)

            with self.subTest(name), self.exchange_fault(replace):
                self.stays(name, engine.FAILED)

    def test_a_file_replaced_while_its_copy_is_checked_is_never_overwritten(self):
        for name in (n for n in self.OLD if n != "keep.dll"):
            self.setUp()

            def digest(path):
                if path == self.root / engine.WORK / "old" / name:
                    self.theirs(name)
                return real_digest(path)

            with self.subTest(name), mock.patch.object(engine, "digest", digest):
                self.stays(name, engine.FAILED)

    def test_a_file_replaced_after_its_exchange_stays(self):
        """The last look at all new files finds it: only what the update itself has written goes back."""
        for name in ("PlainSight.exe", "resources/reader/VERSION", "resources/reader/new.py"):
            self.setUp()

            def digest(path):
                if path == self.root / name and (self.root / engine.WORK / "plan.json").exists():
                    self.theirs(name)
                return real_digest(path)

            with self.subTest(name), mock.patch.object(engine, "digest", digest):
                self.stays(name, engine.FAILED)

    def test_recovery_leaves_files_somebody_replaces_meanwhile(self):
        """All files were exchanged when the power went. The first one is being put back when somebody replaces another."""
        unlink = os.unlink

        def lost(path, **k):
            if Path(path).name == "plan.json":
                raise KeyboardInterrupt
            return unlink(path, **k)

        for name in ("resources/app.asar", "resources/reader/VERSION", "resources/reader/new.py", "resources/reader/gone/a.py"):
            self.setUp()
            with mock.patch.object(engine.os, "unlink", lost), self.assertRaises(KeyboardInterrupt):
                self.run_it()
            done = []

            def replace(a, b):
                if not done:
                    done.append(b)
                    self.theirs(name)
                return real_replace(a, b)

            with self.subTest(name), mock.patch.object(engine.os, "replace", replace):
                self.stays(name, engine.UNKNOWN)

    def test_a_changed_backup_is_never_restored(self):
        """Neither by the immediate rollback nor by the next start."""
        name = "PlainSight.exe"
        work = self.root / engine.WORK
        backup = work / "old" / name

        def trouble(a, b):
            if Path(b) == self.root / "resources/app.asar":
                backup.write_bytes(b"unrelated")
                raise OSError("disk trouble")
            return real_replace(a, b)

        with self.exchange_fault(trouble), self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual(e.exception.text, engine.FAILED)
        self.assertEqual(((self.root / name).read_bytes(), backup.read_bytes()), (self.NEW[name], b"unrelated"))
        self.assertTrue((work / "plan.json").exists())
        before = self.files()
        with self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual((e.exception.text, self.files()), (engine.UNKNOWN, before))

    def test_a_backup_replaced_while_the_target_is_checked_is_never_restored(self):
        name = "PlainSight.exe"
        for restart in (False, True):
            self.setUp()
            target, work = self.root / name, self.root / engine.WORK
            backup, armed = work / "old" / name, []

            def trouble(a, b):
                if Path(b) == self.root / "resources/app.asar":
                    if restart:
                        raise KeyboardInterrupt
                    # Another mark with the same bytes makes the rollback read the target.
                    os.utime(target, ns=(1, 1))
                    armed.append(True)
                    raise OSError("disk trouble")
                return real_replace(a, b)

            def digest(path):
                found = real_digest(path)
                if armed and path == target:
                    armed.clear()
                    (self.root / "mine").write_bytes(b"unrelated")
                    real_replace(self.root / "mine", backup)
                return found

            with self.subTest(restart=restart), mock.patch.object(engine, "digest", digest):
                with self.exchange_fault(trouble), self.assertRaises(KeyboardInterrupt if restart else engine.Stop) as e:
                    self.run_it()
                if restart:
                    armed.append(True)
                    with self.assertRaises(engine.Stop) as e:
                        self.run_it()
                self.assertEqual(e.exception.text, engine.UNKNOWN if restart else engine.FAILED)
                self.assertFalse(armed)
                self.assertEqual((target.read_bytes(), backup.read_bytes()), (self.NEW[name], b"unrelated"))
                self.assertTrue((work / "plan.json").exists())

    def test_an_original_changed_before_its_failed_exchange_does_not_stop_the_rollback(self):
        """Its backup is a second name of the same file, so it changes too, but it is not needed."""
        name = "resources/app.asar"

        def trouble(a, b):
            if Path(b) == self.root / name:
                (self.root / name).write_bytes(b"made by somebody")
                raise OSError("disk trouble")
            return real_replace(a, b)

        with self.exchange_fault(trouble):
            self.stays(name, engine.FAILED)

    def test_interrupted_rollback_cleanup_never_claims_a_later_file(self):
        name = "resources/reader/new.py"
        work, remove = self.root / engine.WORK, shutil.rmtree

        def held(a, b):
            raise PermissionError("held")

        def interrupt(folder, **kwargs):
            staged = Path(folder) / "new"
            if staged.exists():
                remove(staged)
                raise KeyboardInterrupt
            return remove(folder, **kwargs)

        with self.exchange_fault(held), mock.patch.object(engine.shutil, "rmtree", interrupt), self.assertRaises(KeyboardInterrupt):
            self.run_it()
        self.assertTrue(work.exists())
        self.assertFalse((work / "plan.json").exists())
        (self.root / name).write_bytes(self.NEW[name])
        engine.put_back(self.root, work, self.about)
        self.assertEqual(self.files(), {**self.OLD, name: self.NEW[name]})

    def test_two_updates_at_once(self):
        with engine.alone(self.root / (engine.WORK + ".lock"), made_here=True), self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual((e.exception.text, self.files()), (engine.BUSY, self.OLD))
        self.run_it()
        self.assertEqual(self.files(), self.NEW)

    def test_damaged_update_and_full_disk(self):
        before = self.files()
        broken = update_file(self.tmp.name, "windows", self.about, b"x", broken=True)
        with self.assertRaises(engine.Stop) as e:
            engine.update_folder(broken, quiet, self.root)
        self.assertEqual((e.exception.text, self.files()), (engine.DAMAGED, before))
        self.setUp()
        with mock.patch.object(engine.shutil, "disk_usage", lambda p: mock.Mock(free=10)), self.assertRaises(engine.Stop) as e:
            self.run_it()
        self.assertEqual((e.exception.text, self.files()), (engine.SPACE, before))


class Image(unittest.TestCase):
    """AppImage: one file replaced in one step."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / "My Programs"
        self.folder.mkdir()
        self.old, self.new = b"A" * 5000 + b"one", b"A" * 5000 + b"two!"
        self.path = self.folder / "PlainSight-1.0.0-x86_64.AppImage"
        self.path.write_bytes(self.old)
        self.path.chmod(0o750)
        about = {"sha256": sha(self.new), "size": len(self.new), "from": {"1.0.0": {"size": len(self.old), "sha256": sha(self.old), "steps": [[1, 0, 5000], [0, 0, 4]]}}}
        self.update = update_file(self.tmp.name, "appimage", about, b"two!")
        self.home = mock.patch.dict(os.environ, {"HOME": self.tmp.name, "XDG_DATA_HOME": self.tmp.name + "/data", "XDG_CONFIG_HOME": self.tmp.name + "/config"})
        self.home.start()
        self.addCleanup(self.home.stop)

    def test_one_file_with_the_new_name(self):
        place = Path(engine.update_appimage(self.update, quiet, self.path))
        self.assertEqual([p.name for p in self.folder.iterdir()], ["PlainSight-2.0.0-x86_64.AppImage"])
        self.assertEqual((place.read_bytes(), place.stat().st_mode & 0o777), (self.new, 0o750))

    def test_a_menu_entry_keeps_working(self):
        entry = Path(self.tmp.name) / "data/applications/ps.desktop"
        entry.parent.mkdir(parents=True)
        entry.write_text(f"[Desktop Entry]\nExec={self.path} %U\n")
        self.assertEqual(engine.update_appimage(self.update, quiet, self.path), str(self.path))
        self.assertEqual(self.path.read_bytes(), self.new)

    def test_a_link_keeps_working(self):
        link = Path(self.tmp.name) / "plainsight"
        link.symlink_to(self.path)
        engine.update_appimage(self.update, quiet, link)
        self.assertEqual(link.read_bytes(), self.new)

    def test_a_file_put_in_its_place_meanwhile_stays(self):
        def theirs(*_):
            (self.folder / "mine").write_bytes(b"made by somebody")
            real_replace(self.folder / "mine", self.path)

        def link(a, b, **k):
            real_link(a, b, **k)
            theirs()

        with self.subTest("before the exchange"), mock.patch.object(engine.os, "fsync", theirs):
            with self.assertRaises(engine.Stop) as e:
                engine.update_appimage(self.update, quiet, self.path)
            self.assertEqual((e.exception.text, self.path.read_bytes()), (engine.FAILED, b"made by somebody"))
            self.assertEqual([p.name for p in self.folder.iterdir()], [self.path.name])
        self.path.write_bytes(self.old)
        with self.subTest("before the old one goes"), mock.patch.object(engine.os, "link", link):
            place = Path(engine.update_appimage(self.update, quiet, self.path))
            self.assertEqual((place.read_bytes(), self.path.read_bytes()), (self.new, b"made by somebody"))

    def test_files_with_similar_names_stay(self):
        """A name proves nothing: only the file this very update has made is ever removed."""
        for name in (".plainsight-update-notes.md", ".plainsight-update-abc_1234"):
            (self.folder / name).write_bytes(b"made by somebody")
        place = Path(engine.update_appimage(self.update, quiet, self.path))
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()},
                         {place.name: self.new, ".plainsight-update-notes.md": b"made by somebody", ".plainsight-update-abc_1234": b"made by somebody"})

    def test_two_updates_in_one_folder(self):
        """The other one runs from start to end while this one writes, after it was checked, and right before the exchange."""
        real_mark = engine.mark
        for moment in ("writing", "checked", "exchange"):
            for keep in (False, True):
                self.setUp()
                other, done = self.folder / "Other-1.0.0.AppImage", []
                other.write_bytes(self.old)
                if keep:
                    entry = Path(self.tmp.name) / "data/applications/ps.desktop"
                    entry.parent.mkdir(parents=True)
                    entry.write_text(f"Exec={self.path}\n")

                def another(now):
                    if now == moment and not done:
                        done.append(True)
                        done.append(engine.update_appimage(self.update, quiet, other))

                def mark(path):
                    if synced and path == self.path:
                        another("checked")
                    return real_mark(path)

                def step(real):
                    def f(*a, **k):
                        another("exchange")
                        return real(*a, **k)
                    return f

                def fsync(handle):
                    another("writing")
                    synced.append(handle)

                synced = []
                with self.subTest(moment, keep=keep), mock.patch.object(engine, "mark", mark), mock.patch.object(engine.os, "fsync", fsync), \
                        mock.patch.object(engine.os, "link", step(real_link)), mock.patch.object(engine.os, "replace", step(real_replace)):
                    place = Path(engine.update_appimage(self.update, quiet, self.path))
                    self.assertEqual(done, [True, str(self.folder / "Other-2.0.0.AppImage")])
                    self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()}, {place.name: self.new, "Other-2.0.0.AppImage": self.new})
                    self.assertEqual(place == self.path, keep)

    def test_a_file_that_takes_the_hidden_name_is_neither_used_nor_removed(self):
        entry = Path(self.tmp.name) / "data/applications/ps.desktop"
        entry.parent.mkdir(parents=True)
        entry.write_text(f"Exec={self.path}\n")
        taken = []

        def theirs():
            for hidden in self.folder.glob(".plainsight-update-*"):
                taken.append(hidden)
                (self.folder / "mine").write_bytes(b"made by somebody")
                real_replace(self.folder / "mine", hidden)

        def link(a, b, **k):
            real_link(a, b, **k)
            theirs()

        with mock.patch.object(engine.os, "link", link), mock.patch.object(engine.os, "fsync", lambda handle: theirs()):
            with self.assertRaises(engine.Stop) as e:
                engine.update_appimage(self.update, quiet, self.path)
        self.assertEqual((e.exception.text, len(taken)), (engine.FAILED, 1))
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()}, {self.path.name: self.old, taken[0].name: b"made by somebody"})

    def test_a_python_that_knows_no_nameless_files(self):
        """Some builds leave them out, because they are made for very old systems too."""
        with mock.patch.object(engine.os, "O_TMPFILE", create=True):
            del engine.os.O_TMPFILE
            place = Path(engine.update_appimage(self.update, quiet, self.path))
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()}, {place.name: self.new})

    def test_a_new_file_that_was_changed_is_never_used(self):
        """What counts is what is on the disk when it gets its name, not what was written."""
        real_mark = engine.mark
        for moment in ("written", "checked"):
            for keep in (False, True):
                self.setUp()
                if keep:
                    entry = Path(self.tmp.name) / "data/applications/ps.desktop"
                    entry.parent.mkdir(parents=True)
                    entry.write_text(f"Exec={self.path}\n")
                open_file = []

                def spoil(now):
                    if now == moment and open_file:
                        with open(f"/proc/self/fd/{open_file.pop()}", "r+b") as f:
                            f.write(b"spoiled")

                def fsync(handle):
                    open_file.append(handle)
                    spoil("written")

                def mark(path):
                    if path == self.path:
                        spoil("checked")
                    return real_mark(path)

                with self.subTest(moment, keep=keep), mock.patch.object(engine, "mark", mark), mock.patch.object(engine.os, "fsync", fsync):
                    with self.assertRaises(engine.Stop):
                        engine.update_appimage(self.update, quiet, self.path)
                    self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()}, {self.path.name: self.old})

    def test_locks_that_fail(self):
        """A disk without file locks is no reason to stop, trouble with the disk is."""
        import fcntl
        ways = {errno.EAGAIN: engine.BUSY, errno.EACCES: engine.BUSY, errno.EIO: engine.FAILED, errno.ESTALE: engine.FAILED, errno.EINVAL: engine.FAILED,
                errno.EBADF: "", errno.ENOLCK: "", errno.EOPNOTSUPP: "", errno.ENOSYS: ""}
        for code, wanted in ways.items():
            self.setUp()
            at_work = self.folder / ".plainsight-update-abc_1234"
            at_work.write_bytes(b"another update")
            with self.subTest(errno.errorcode[code]), mock.patch.object(fcntl, "flock", side_effect=OSError(code, os.strerror(code))):
                if wanted:
                    with self.assertRaises(engine.Stop) as e:
                        engine.update_appimage(self.update, quiet, self.path)
                    self.assertEqual((e.exception.text, self.path.read_bytes()), (wanted, self.old))
                else:
                    self.assertEqual(Path(engine.update_appimage(self.update, quiet, self.path)).read_bytes(), self.new)
                self.assertEqual(at_work.read_bytes(), b"another update")

    def test_a_download_that_takes_the_new_name_meanwhile_stays(self):
        renamed = self.folder / "PlainSight-2.0.0-x86_64.AppImage"

        def link(a, b, **k):
            if b == renamed:
                renamed.write_bytes(b"another download")
            real_link(a, b, **k)

        with mock.patch.object(engine.os, "link", link):
            place = engine.update_appimage(self.update, quiet, self.path)
        self.assertEqual((place, self.path.read_bytes(), renamed.read_bytes()), (str(self.path), self.new, b"another download"))
        self.assertEqual({p.name for p in self.folder.iterdir()}, {self.path.name, renamed.name})

    def test_without_second_names_the_present_name_is_kept(self):
        with no_nameless_files(), mock.patch.object(engine.os, "link", mock.Mock(side_effect=OSError)):
            place = engine.update_appimage(self.update, quiet, self.path)
        self.assertEqual((place, self.path.read_bytes()), (str(self.path), self.new))
        self.assertEqual([p.name for p in self.folder.iterdir()], [self.path.name])

    def test_the_present_file_is_checked_again_when_the_new_name_fails(self):
        def link(a, b, **k):
            (self.folder / "mine").write_bytes(b"made by somebody")
            real_replace(self.folder / "mine", self.path)
            raise OSError("no second names")

        with mock.patch.object(engine.os, "link", link), self.assertRaises(engine.Stop) as e:
            engine.update_appimage(self.update, quiet, self.path)
        self.assertEqual((e.exception.text, self.path.read_bytes()), (engine.FAILED, b"made by somebody"))
        self.assertEqual([p.name for p in self.folder.iterdir()], [self.path.name])

    def test_unknown_or_unwritable_is_left_alone(self):
        self.path.write_bytes(b"B" * len(self.old))
        with self.assertRaises(engine.Stop) as e:
            engine.update_appimage(self.update, quiet, self.path)
        self.assertEqual((e.exception.text, self.path.read_bytes()), (engine.UNKNOWN, b"B" * len(self.old)))
        self.path.write_bytes(self.old)
        if os.geteuid():
            self.folder.chmod(0o555)
            with self.assertRaises(engine.Stop) as e:
                engine.update_appimage(self.update, quiet, self.path)
            self.folder.chmod(0o755)
            self.assertEqual(e.exception.text, engine.FOLDER)
        self.assertEqual([p.name for p in self.folder.iterdir()], [self.path.name])


class ImageOnOtherDisks(Image):
    """The same where a file can't be written without a name: it has a hidden one until it is finished."""

    def setUp(self):
        super().setUp()
        refuse = no_nameless_files()
        refuse.start()
        self.addCleanup(refuse.stop)


class InterruptedImage(unittest.TestCase):
    def test_the_power_goes(self):
        """Nothing may stay behind: the new file has no name yet, so the system removes it."""
        f = Image()
        f.setUp()
        self.addCleanup(f.doCleanups)
        try:
            os.close(os.open(f.folder, NAMELESS | os.O_WRONLY))
        except (OSError, TypeError):
            self.skipTest("this disk has no files without a name")
        code = f"""import importlib.util, os
spec = importlib.util.spec_from_file_location("engine", {str(HERE / 'update/__main__.py')!r}); engine = importlib.util.module_from_spec(spec); spec.loader.exec_module(engine)
engine.os.fsync = lambda handle: os._exit(9)
engine.update_appimage(engine.Update({f.update.path!r}), lambda step: None, {str(f.path)!r})"""
        code = code.replace("PosixPath", "engine.Path")
        r = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (9, ""))
        self.assertEqual({p.name: p.read_bytes() for p in f.folder.iterdir()}, {f.path.name: f.old})


class Package(unittest.TestCase):
    def test_reused_files_must_be_exact(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "a").write_bytes(b"installed")
            plan = [["new", 0, 3], ["keep", "/a", 9, sha(b"installed")], ["new", 3, 3]]
            self.assertEqual(b"".join(engine.package(plan, io.BytesIO(b"<<<>>>"), root)), b"<<<installed>>>")
            for changed in (b"inst", b"INSTALLED", b"installed and more"):
                (Path(root) / "a").write_bytes(changed)
                if changed.startswith(b"installed"):
                    continue  # only the first 9 bytes are used, and they are right
                with self.assertRaises(engine.Stop):
                    list(engine.package(plan, io.BytesIO(b"<<<>>>"), root))


class Twice(unittest.TestCase):
    def test_a_second_debian_update_is_refused(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(engine, "DEB_FOLDER", folder), mock.patch.object(engine, "exchange_deb") as work:
            with engine.alone(folder), self.assertRaises(engine.Stop) as e:
                engine.update_deb(None, quiet)
            self.assertEqual((e.exception.text, work.called), (engine.BUSY, False))
            engine.update_deb(None, quiet)
            self.assertTrue(work.called)


class Words(unittest.TestCase):
    def test_every_text_has_all_languages(self):
        words = make.words()
        self.assertEqual(len(words["codes"]), 10)
        for name in ("UNKNOWN", "DAMAGED", "OPEN", "SPACE", "FOLDER", "REFUSED", "MANAGER", "MISSING", "CURRENT", "BUSY", "FAILED"):
            self.assertEqual(len(words["rows"][getattr(engine, name)]), 10)


if __name__ == "__main__":
    unittest.main()
