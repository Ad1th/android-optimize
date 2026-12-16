from support import DELETE, DISABLE, KEY, OTHER_KEY, PKG, PUT, DeviceTest, disable, package, setting


class RestoreTest(DeviceTest):
    def test_exact_restore_and_reverse_order(self):
        disabled = "com.oem.disabled"
        self.state["packages"][disabled] = package(enabled=3, uid=10124)
        self.state["settings"]["global"][OTHER_KEY] = "1.250"
        self.save()
        self.snapshot(disable(disabled), code=5)
        path = self.snapshot(disable(), setting(), setting(OTHER_KEY))
        self.execute("apply", path, "--apply")
        initial_writes = self.writes()
        initial_journal = self.journal(path)
        self.execute("restore", path, "--dry-run")
        self.assertEqual(self.writes(), initial_writes)
        self.assertEqual(self.journal(path), initial_journal)
        self.execute("restore", path, "--apply")
        self.execute("restore", path, "--apply")
        self.assertEqual(self.writes(), initial_writes + [
            f"settings --user 0 put global {OTHER_KEY} 1.250", DELETE, f"pm default-state --user 0 {PKG}",
        ])
        self.assertEqual(self.state["packages"][disabled]["enabled"], 3)
        self.assertEqual(self.state["settings"]["global"], {OTHER_KEY: "1.250"})
        self.assertEqual(self.state["packages"][PKG]["enabled"], 0)

    def test_explicit_enabled_roundtrip_and_catalog_independence(self):
        catalog = self.copy_repo()
        self.state["packages"][PKG]["enabled"] = 1
        self.save()
        path = self.snapshot(disable())
        self.execute("apply", path, "--apply")
        catalog.unlink()
        self.execute("restore", path, "--apply")
        self.assertEqual(self.writes(), [DISABLE, f"pm enable --user 0 {PKG}"])

    def test_independent_change_and_package_identity(self):
        path = self.snapshot(disable(), setting())
        self.execute("apply", path, "--apply")
        self.state["settings"]["global"][KEY] = "2.0"
        self.save()
        self.execute("restore", path, "--apply", code=6)
        self.assertEqual(self.state["settings"]["global"][KEY], "2.0")
        self.assertEqual(self.writes(), [DISABLE, PUT])
        self.state["settings"]["global"][KEY] = "0.5"
        self.state["packages"][PKG]["version"] = "456"
        self.save()
        self.execute("restore", path, "--apply", code=6)
        self.assertEqual(self.writes(), [DISABLE, PUT, DELETE])

    def test_untouched_and_unverified_after_apply(self):
        path = self.snapshot(setting())
        self.execute("restore", path, "--apply")
        self.assertEqual(self.journal(path), [])
        self.state["effects"][PUT] = "after"
        self.save()
        self.execute("apply", path, "--apply", code=-9)
        self.execute("restore", path, "--apply", code=6)
        self.assertEqual(self.writes(), [PUT])
        self.execute("restore", path, "--apply", answer=KEY)
        self.assertEqual(self.writes(), [PUT, DELETE])

    def test_restore_interrupted_on_either_side_of_device_write(self):
        for effect in ("before", "after"):
            with self.subTest(effect=effect):
                path = self.snapshot(setting())
                self.execute("apply", path, "--apply")
                self.state["effects"][DELETE] = effect
                self.save()
                self.execute("restore", path, "--apply", code=-9)
                self.assertEqual(self.journal(path)[-1]["event"], "intent")
                self.execute("restore", path, "--apply")
                initial = self.writes()
                self.execute("restore", path, "--apply")
                self.assertEqual(self.writes(), initial)
                self.assertEqual(self.journal(path)[-1]["event"], "verified")
