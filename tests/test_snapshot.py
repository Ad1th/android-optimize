import fcntl
import hashlib
import json
from pathlib import Path
import stat

from support import DELETE, DISABLE, DeviceTest, KEY, PKG, PUT, disable, package, setting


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
                state_root = self.root / "state"
                for child in (state_root, *state_root.rglob("*")):
                    self.assertEqual(stat.S_IMODE(child.stat().st_mode),
                                     0o700 if child.is_dir() else 0o600, child)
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
        protected = "com.sec.spp.push"
        non_system = "com.oem.nonsystem"
        non_app = "com.oem.nonapp"
        admin = "com.policy.admin"
        self.state["packages"]["com.oem.shared"] = package()
        self.state["packages"][non_system] = package(uid=10124, system=False)
        self.state["packages"][non_app] = package(uid=1000)
        cmd = "dumpsys device_policy"
        self.state["replies"][cmd]["stdout"] = self.state["replies"][cmd]["stdout"].replace(
            "    mPasswordOwner=-1", f"    {admin}/.Receiver:\n    mPasswordOwner=-1")
        self.save()
        refused = [protected, PKG, non_system, non_app, admin, "com.android.launcher"]
        result = self.cli("snapshot_state", *self.serial, "--plan",
                          self.plan(*(disable(name) for name in refused), setting()))
        for name in refused:
            self.assertIn(f"{name}: skipped (", result.stderr)
        path = Path(result.stdout.strip())
        ops = json.loads(path.read_text())["operations"]
        self.assertEqual([op["package"] for op in ops if op.get("skipped")], refused)
        self.assertEqual(self.writes(), [])
        del self.state["packages"]["com.oem.shared"]
        self.state["packages"][non_system]["system"] = True
        self.save()
        self.assertTrue(self.execute("apply", path, "--apply").stdout.endswith("1 applied, 6 skipped\n"))
        self.assertEqual([row["id"] for row in self.journal(path)], [7, 7])
        self.execute("restore", path, "--apply")
        self.assertEqual(self.writes(), [PUT, DELETE])

    def test_protected_widget_accessibility_listener_ime_and_always_on_vpn(self):
        inputs = [
            ("ime list -a -s", f"{PKG}/.IME\n"),
            ("settings --user 0 list secure", f"enabled_accessibility_services={PKG}/.Accessibility\n"),
            ("settings --user 0 list secure", f"enabled_notification_listeners={PKG}/.Listener\n"),
            ("settings --user 0 list secure", f"always_on_vpn_app={PKG}\n"),
            ("dumpsys appwidget", f"Providers:\nWidgets:\n [0] id=10\n host=HostId{{{PKG}}}\nHosts:\n"),
        ]
        for command, stdout in inputs:
            with self.subTest(command=command):
                original = self.state["replies"].get(command)
                self.state["replies"][command] = dict(stdout=stdout)
                self.save()
                path = self.snapshot(disable())
                self.assertIn("skipped", json.loads(path.read_text())["operations"][0])
                if original is None:
                    del self.state["replies"][command]
                else:
                    self.state["replies"][command] = original
        self.assertEqual(self.writes(), [])

    def test_unknown_active_vpn_owner_skips_vpn_service_package(self):
        self.state["replies"]["dumpsys package service-permissions"]["stdout"] = (
            f"Service permissions:\n    {PKG}/.Tunnel: android.permission.BIND_VPN_SERVICE\n")
        self.state["replies"]["dumpsys connectivity"]["stdout"] = (
            "Current Networks:\n  NetworkAgentInfo [Transports: VPN]\nNetwork Requests:\n")
        self.save()
        result = self.cli("snapshot_state", *self.serial, "--plan", self.plan(disable()))
        reason = "possible VPN owner; active VPN owner unknown"
        self.assertIn(f"{PKG}: skipped ({reason})", result.stderr)
        path = Path(result.stdout.strip())
        self.assertEqual(json.loads(path.read_text())["operations"][0]["skipped"], reason)
        self.assertIn("0 applied, 1 skipped", self.execute("apply", path, "--apply").stdout)
        self.assertEqual(self.writes(), [])

    def test_unknown_active_vpn_owner_allows_non_vpn_package(self):
        self.state["packages"][PKG]["services"] = [".Sync"]
        self.state["replies"]["dumpsys package service-permissions"]["stdout"] = (
            f"Service permissions:\n    {PKG}.other/.Tunnel: android.permission.BIND_VPN_SERVICE\n"
            f"    {PKG}/.Sync: android.permission.BIND_JOB_SERVICE\n")
        self.state["replies"]["dumpsys connectivity"]["stdout"] = (
            "Current Networks:\n  NetworkAgentInfo [Transports: VPN]\nNetwork Requests:\n")
        self.save()
        result = self.cli("snapshot_state", *self.serial, "--plan", self.plan(disable()))
        self.assertIn("Warning: active VPN owner could not be determined", result.stderr)
        path = Path(result.stdout.strip())
        result = self.execute("apply", path, "--apply")
        self.assertIn("Warning: active VPN owner could not be determined", result.stderr)
        self.assertTrue(result.stdout.endswith("1 applied, 0 skipped\n"))
        self.assertEqual(self.writes(), [DISABLE])

    def test_unknown_active_vpn_owner_skips_unparseable_package(self):
        other = "com.oem.other"
        self.state["packages"][other] = package(uid=10124)
        self.state["replies"]["dumpsys package service-permissions"]["stdout"] = (
            f"Service permissions:\n    {PKG}/.Tunnel:\n")
        self.state["replies"]["dumpsys connectivity"]["stdout"] = (
            "Current Networks:\n  NetworkAgentInfo [Transports: VPN]\nNetwork Requests:\n")
        self.save()
        result = self.cli("snapshot_state", *self.serial, "--plan", self.plan(disable(), disable(other)))
        reason = "VPN service check inconclusive; active VPN owner unknown"
        self.assertIn(f"{PKG}: skipped ({reason})", result.stderr)
        path = Path(result.stdout.strip())
        self.assertEqual(json.loads(path.read_text())["operations"][0]["skipped"], reason)
        self.assertIn("1 applied, 1 skipped", self.execute("apply", path, "--apply").stdout)
        self.assertEqual(self.writes(), [f"pm disable-user --user 0 {other}"])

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
