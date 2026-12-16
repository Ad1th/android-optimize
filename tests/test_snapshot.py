import fcntl
import hashlib
import json
import stat

from support import DeviceTest, KEY, PKG, disable, package, setting


class SnapshotTest(DeviceTest):
    def test_records_absence_and_exact_package_state(self):
        for fixture, enabled in (("android11", 0), ("android12", 1), ("android15", 0), ("samsung", 1)):
            with self.subTest(fixture=fixture):
                self.fixture(fixture)
                self.state["packages"][PKG]["enabled"] = enabled
                self.save()
                path = self.snapshot(disable(), setting())
                data = json.loads(path.read_bytes())
                self.assertEqual(path.parent.parent, self.user_dir)
                self.assertRegex(path.parent.name, r"^\d{8}T\d{6}Z-[a-f0-9]{16}$")
                self.assertEqual(data["operations"][0]["before"], {"enabled_state": enabled, "installed": True})
                self.assertEqual(data["operations"][1]["before"], {"present": False, "value": None})
                self.assertEqual(data["operations"][0]["uid"], 10123)
                self.assertEqual(data["operations"][0]["version_code"], "123")
                self.assertEqual(path.with_name("snapshot.sha256").read_text(),
                                 hashlib.sha256(path.read_bytes()).hexdigest() + "\n")
                self.assertEqual(path.with_name("journal.jsonl").read_bytes(), b"")
                for child in path.parent.iterdir():
                    self.assertEqual(stat.S_IMODE(child.stat().st_mode), 0o600)
                self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
        self.assertEqual(self.writes(), [])

    def test_literal_null_and_exact_key_matching(self):
        self.state["settings"]["global"] = {KEY: "null", KEY + "_extra": "1.0"}
        self.save()
        data = json.loads(self.snapshot(setting()).read_text())
        self.assertEqual(data["operations"][0]["before"], {"present": True, "value": "null"})

    def test_invalid_plan(self):
        path = self.plan(setting())
        original = path.read_text()
        for invalid in ("{", original.replace('"schema": 1', '"schema": 1, "schema": 1'),
                        original.replace('"target": "0.5"', '"target": NaN'),
                        original.replace('"0.5"', '"1e999"'), original.replace('"0.5"', '"-0.5"'),
                        original.replace('"0.5"', '"0.5;id"'), original.replace('"user": 0', '"user": false'),
                        original.replace('"global"', '"secure"'), original.replace(KEY, "arbitrary")):
            with self.subTest(invalid=invalid):
                path.write_text(invalid)
                self.cli("snapshot_state", *self.serial, "--plan", path, code=4)
        self.snapshot(setting(), setting(), code=4)
        self.snapshot(disable("com.oem.app;id"), code=4)
        self.assertEqual(self.calls(), [])

    def test_capture_rejects_incomplete_observation(self):
        self.state["replies"]["settings --user 0 list global"] = {"stdout": f"{KEY}=1\n{KEY}=2\n"}
        self.save()
        self.snapshot(disable(), setting(), code=4)
        self.assertEqual(list(self.user_dir.iterdir()), [])
        self.assertEqual(self.writes(), [])

    def test_missing_or_duplicate_package_user_state(self):
        for user in ("", "    User 0: installed=true enabled=0\n" * 2):
            self.state["packages"][PKG]["dump"] = (
                f"Packages:\n  Package [{PKG}] (abcd):\n    userId=10123\n    versionCode=123\n" + user)
            self.save()
            self.snapshot(disable(), code=4)

    def test_protected_and_shared_uid(self):
        self.snapshot(disable("com.sec.spp.push"), code=5)
        self.state["packages"]["com.oem.shared"] = package()
        self.save()
        self.snapshot(disable(), code=5)
        del self.state["packages"]["com.oem.shared"]
        cmd = "dumpsys role"
        self.state["replies"][cmd]["stdout"] = self.state["replies"][cmd]["stdout"].replace(
            "com.android.launcher", PKG)
        self.save()
        self.snapshot(disable(), code=5)
        self.assertEqual(self.writes(), [])

    def test_protected_widget_accessibility_ime_and_vpn(self):
        inputs = [
            ("ime list -a -s", f"{PKG}/.IME\n"),
            ("settings --user 0 list secure", f"enabled_accessibility_services={PKG}/.Accessibility\n"),
            ("settings --user 0 list secure", f"always_on_vpn_app={PKG}\n"),
            (f"pm query-services --brief --components --user 0 -a android.net.VpnService -p {PKG}",
             f"{PKG}/.VPN\n"),
            ("dumpsys appwidget", f"Providers:\nWidgets:\n [0] id=10\n host=HostId{{{PKG}}}\nHosts:\n"),
            ("dumpsys connectivity", "Current Networks:\n  NetworkAgentInfo [Transports: VPN]\nNetwork Requests:\n"),
        ]
        for command, stdout in inputs:
            with self.subTest(command=command):
                original = self.state["replies"].get(command)
                self.state["replies"][command] = dict(stdout=stdout)
                self.save()
                self.snapshot(disable(), code=5)
                if original is None:
                    del self.state["replies"][command]
                else:
                    self.state["replies"][command] = original
        self.assertEqual(self.writes(), [])

    def test_unsafe_state_paths_and_permissions(self):
        for root in ("relative", str(self.root / ".." / "outside"), str(self.copy_repo())):
            with self.subTest(root=root):
                self.cli("snapshot_state", *self.serial, "--plan", self.plan(),
                         env=dict(self.env, XDG_STATE_HOME=root), code=3)
        (self.root / "link").symlink_to(self.root)
        self.cli("snapshot_state", *self.serial, "--plan", self.plan(),
                 env=dict(self.env, XDG_STATE_HOME=str(self.root / "link")), code=3)
        path = self.snapshot()
        path.chmod(0o644)
        self.execute("apply", path, code=4)

    def test_lock_and_interrupted_staging(self):
        path = self.snapshot()
        # A private process died before the final directory rename.
        stage = self.user_dir / ".pending-crash"
        stage.mkdir(mode=0o700)
        (stage / "snapshot.json").write_bytes(b'{"partial":')
        with (self.user_dir.parent / ".lock").open("rb") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            self.snapshot(code=3)
        self.assertNotEqual(self.snapshot(), path)
        self.assertEqual(self.writes(), [])

    def test_atomic_publication_if_process_dies(self):
        for timing in ("before", "after"):
            with self.subTest(timing=timing):
                self.interrupt_state("snapshot", f"""
rename = state['Path'].rename
def interrupt(path, target):
    if {timing!r} == 'after':
        rename(path, target)
    os.kill(os.getpid(), signal.SIGKILL)
state['Path'].rename = interrupt
""", "--plan", self.plan(setting()))
                visible = sorted(self.user_dir.glob("[0-9]*/snapshot.json"))
                self.assertEqual(len(visible), int(timing == "after"))
                if visible:
                    self.execute("apply", visible[0], "--dry-run")
        self.assertEqual(self.writes(), [])

    def test_reject_snapshot_traversal_symlink_and_checksum(self):
        path = self.snapshot(setting())
        raw = path.read_bytes()
        self.execute("apply", str(path.parent) + "/../" + path.parent.name + "/snapshot.json", code=2)
        with path.open("ab") as stream:
            stream.write(b" ")
        self.execute("apply", path, "--apply", code=4)
        for invalid in (b"{", raw.replace(b'"schema":1', b'"schema":1,"schema":1'),
                        raw.replace(b'"target":{"present":true,"value":"0.5"}',
                                    b'"target":{"present":true,"value":"0.5;id"}')):
            with self.subTest(invalid=invalid):
                path.write_bytes(invalid)
                path.with_name("snapshot.sha256").write_text(hashlib.sha256(invalid).hexdigest() + "\n")
                self.execute("apply", path, "--apply", code=4)
        backup = path.with_name("original.json")
        path.rename(backup)
        path.symlink_to(backup)
        self.execute("restore", path, "--apply", code=4)
        self.assertEqual(self.writes(), [])
