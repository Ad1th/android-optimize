from support import DeviceTest


class AuditTest(DeviceTest):
    def test_offline_target(self):
        self.state["inventory"] = "List of devices attached\nFAKE123 offline\n"
        self.save()
        self.cli("audit_bloat", *self.serial, code=3)
        self.assertEqual(self.calls(), [["devices", "-l"]])

    def test_empty_result(self):
        self.state["packages"] = {}
        self.save()
        self.cli("audit_bloat")
        self.assertEqual(self.writes(), [])

    def test_large_disjoint_results(self):
        from support import PKG, package

        self.fixture("samsung")
        self.state["packages"].update({
            "com.oem.analytics.telemetry": package(),
            "com.sec.spp.push": package(),
            "com.oem.facebook.app": package(system=False),
            "com.oem.disabled.analytics": package(enabled=3),
            "com.samsung.android.knox.analytics.uploader": package(),
            **{f"com.oem.app{number}": package() for number in range(8500)},
        })
        self.save()
        report = self.cli("audit_bloat").stdout.splitlines()
        for name in (PKG, "com.oem.analytics.telemetry", "com.sec.spp.push",
                     "com.samsung.android.knox.analytics.uploader"):
            self.assertEqual(report.count(name), 1)
        self.assertNotIn("com.oem.facebook.app", report)
        self.assertNotIn("com.oem.disabled.analytics", report)

    def test_second_query_failure(self):
        cmd = "pm list packages --user 0 -e -s"
        self.state["replies"][cmd] = dict(status=1, stderr="simulated failure")
        self.save()
        result = self.cli("audit_bloat", code=3)
        self.assertEqual(result.stdout, "")

    def test_malformed_package_records(self):
        command = "pm list packages --user 0 -e"
        for line in ("Error: test", "package:", "package:...", "package:com.test/foo", " package:com.test",
                     "package:com.test ", "package:com.test\r.bad", "package:com.test\x00",
                     "package:com.test*", "package:com.test;id"):
            with self.subTest(line=line):
                self.state["replies"][command] = dict(stdout=line + "\n")
                self.save()
                self.cli("audit_bloat", code=4)
        self.state["replies"][command] = dict(stdout="package:com.facebook.appmanager\r\npackage:android\r\n")
        self.save()
        self.assertIn("Unsupported package identifier: android", self.cli("audit_bloat").stdout)

    def test_catalog_format(self):
        path = self.copy_repo()
        raw = path.read_bytes()
        for content in (raw + b"1\tcom.facebook.appmanager\tany\tduplicate\n",
                        raw + b"P\tcom.facebook.appmanager\tany\tconflict\n",
                        raw + b"2\tcom.oem.app\tany\n", raw + b"R\t[*]\tany\tpattern\n",
                        raw.replace(b"\n", b"\r\n"), raw + b"P\tcom.oem.app\tany\t\x1bno\n"):
            with self.subTest(suffix=content[-50:]):
                path.write_bytes(content)
                self.cli("audit_bloat", code=4)
        path.unlink()
        self.cli("audit_bloat", code=4)
        self.assertEqual(self.calls(), [])
