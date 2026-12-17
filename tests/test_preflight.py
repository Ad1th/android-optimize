from support import DeviceTest


class PreflightTest(DeviceTest):
    def test_bad_serial_fails_before_adb(self):
        self.cli("restore_defaults", "-s", code=2)
        self.cli("restore_defaults", "-s", "--dry-run", code=2)
        self.assertEqual(self.calls(), [])

    def test_restore_requires_snapshot(self):
        result = self.cli("restore_defaults", *self.serial, code=2)
        self.assertIn("Invalid arguments", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_legacy_restore_flags_are_refused_with_valid_arguments(self):
        path = self.snapshot()
        self.execute("restore", path, "--dry-run")
        calls = self.calls()
        for flag in ("--all", "--all-disabled-system", "--packages", "--ui", "--unrestrict"):
            with self.subTest(flag=flag):
                result = self.execute("restore", path, "--dry-run", flag, code=2)
                self.assertIn("Legacy restore flags were removed", result.stderr)
                self.assertEqual(self.calls(), calls)

    def test_cli_rejects_invalid_options_before_adb(self):
        for args in (("--wat",), ("--user", "10"), ("-s", "host;run"),
                     ("-s", "a", "-sa"), ("--user", "0", "--user", "0")):
            with self.subTest(args=args):
                self.cli("audit_bloat", *args, code=2)
        self.cli("apply_plan", *self.serial, "--from", "/dummy", "--apply", "--dry-run", code=2)
        self.assertEqual(self.calls(), [])

    def test_connectivity(self):
        for row in ("", "FAKE123 unauthorized\n", "FAKE123 offline\n", "OTHER device transport_id:1\n",
                    "FAKE123 recovery\n", "FAKE123 bootloader\n",
                    "FAKE123 device transport_id:1\nFAKE123 device transport_id:2\n"):
            with self.subTest(row=row):
                self.state["inventory"] = "List of devices attached\n" + row
                self.save()
                self.cli("audit_bloat", *self.serial, code=3)

    def test_implicit_multiple_targets(self):
        self.state["inventory"] += "OTHER device transport_id:2\n"
        self.save()
        self.cli("audit_bloat", "--user", "0", code=3)
        self.cli("audit_bloat", *self.serial)

    def test_missing_adb(self):
        import shutil

        directory = self.root / "bin"
        directory.mkdir()
        for program in ("python3", "dirname"):
            (directory / program).symlink_to(shutil.which(program))
        self.cli("audit_bloat", env=dict(self.env, PATH=str(directory)), code=3)
        self.assertEqual(self.calls(), [])

    def test_scope_and_policy(self):
        cases = [
            ("am get-current-user", "10\n"),
            ("pm list users", "Users:\n\tUserInfo{0:Owner:13} running\n\tUserInfo{10:Work:30}\n"),
            ("pm list users", "Users:\n\tUserInfo{0:Owner:13} running\n\tUserInfo{11:Secondary:10}\n"),
            ("dumpsys device_policy", "Current Device Policy Manager state:\n  Device Owner:\n"),
            ("dumpsys device_policy", "unrecognized policy output\n"),
        ]
        for command, stdout in cases:
            original = self.state["replies"][command]
            with self.subTest(command=command, stdout=stdout):
                self.state["replies"][command] = dict(stdout=stdout)
                self.save()
                self.snapshot(code=5)
                self.state["replies"][command] = original
        self.assertEqual(self.writes(), [])
