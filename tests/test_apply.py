from support import DELETE, DISABLE, KEY, OTHER_KEY, PKG, PUT, DeviceTest, disable, package, setting


class ApplyTest(DeviceTest):
    def test_unknown_active_vpn_owner_is_checked_again_at_apply(self):
        component = f"{PKG}/.Tunnel"
        self.state["packages"][PKG]["services"] = [".Tunnel"]
        self.save()
        path = self.snapshot(disable(), setting())
        self.state["replies"][f"pm query-services --user 0 --query-flags 786944 -n {component}"] = {
            "stdout": "1 services found:\n  Service #0:\n    ServiceInfo:\n"
                      f"      name={PKG}.Tunnel\n      packageName={PKG}\n"
                      "      permission=android.permission.BIND_VPN_SERVICE\n"}
        self.state["replies"]["dumpsys connectivity"]["stdout"] = (
            "Current Networks:\n  NetworkAgentInfo [Transports: VPN]\nNetwork Requests:\n")
        self.save()
        result = self.execute("apply", path, "--apply")
        self.assertIn(f"{PKG}: skipped (possible VPN owner; active VPN owner unknown)", result.stdout)
        self.assertEqual([row["event"] for row in self.journal(path)], ["skipped", "intent", "verified"])
        self.assertEqual(self.writes(), [PUT])

    def test_active_vpn_owner_is_skipped_and_other_package_applies(self):
        other = "com.oem.other"
        self.state["packages"][other] = package(uid=10124)
        self.save()
        path = self.snapshot(disable(), disable(other))
        self.state["replies"]["dumpsys connectivity"]["stdout"] = (
            "Current Networks:\n"
            "  NetworkAgentInfo{ ni{[type: VPN[], state: CONNECTED/CONNECTED]} "
            "nc{[ Transports: WIFI|VPN Capabilities: INTERNET OwnerUid: 10123 AdminUids: [10123]]} }\n"
            "  NetworkAgentInfo{ nc{[ Transports: WIFI Capabilities: INTERNET OwnerUid: 10124]} }\n"
            "Status for known UIDs:\nNetwork Requests:\n")
        self.save()
        self.assertIn(f"{PKG}: skipped (", self.execute("apply", path, "--dry-run").stdout)
        self.assertEqual(self.journal(path), [])
        result = self.execute("apply", path, "--apply")
        self.assertTrue(result.stdout.endswith("1 applied, 1 skipped\n"))
        self.state["replies"]["dumpsys connectivity"]["stdout"] = "Current Networks:\nNetwork Requests:\n"
        self.save()
        result = self.execute("apply", path, "--apply")
        self.assertIn(f"{PKG}: skipped (Package owns an active VPN)", result.stdout)
        self.assertTrue(result.stdout.endswith("0 applied, 1 skipped\n"))
        self.assertEqual([(row["id"], row["event"]) for row in self.journal(path)],
                         [(1, "skipped"), (2, "intent"), (2, "verified")])
        self.execute("restore", path, "--apply")
        self.assertEqual(self.writes(), [f"pm disable-user --user 0 {other}", f"pm default-state --user 0 {other}"])

    def test_pending_package_becomes_protected_before_retry(self):
        path = self.snapshot(disable(), setting())
        self.state["effects"][DISABLE] = "before"
        self.save()
        self.execute("apply", path, "--apply", code=-9)
        self.state["packages"]["com.oem.shared"] = package()
        self.save()
        result = self.execute("apply", path, "--apply")
        self.assertTrue(result.stdout.endswith("1 applied, 1 skipped\n"))
        self.assertEqual([row["event"] for row in self.journal(path)], ["intent", "skipped", "intent", "verified"])
        self.execute("restore", path, "--apply")
        self.assertEqual(self.writes(), [DISABLE, PUT, DELETE])

    def test_protection_does_not_mask_state_or_identity_conflicts(self):
        path = self.snapshot(disable(), setting())
        self.state["packages"][PKG].update(system=False, enabled=3)
        self.save()
        self.execute("apply", path, "--apply", code=6)
        self.state["packages"][PKG].update(enabled=0, uid=1000)
        self.save()
        self.execute("apply", path, "--apply", code=6)
        self.assertEqual(self.journal(path), [])
        self.assertEqual(self.writes(), [])

    def test_preview_and_repeat(self):
        path = self.snapshot(disable(), setting())
        self.assertIn("would apply", self.execute("apply", path).stdout)
        self.execute("apply", path, "--dry-run")
        self.assertEqual(self.journal(path), [])
        self.assertEqual(self.writes(), [])
        self.execute("apply", path, "--apply")
        self.execute("apply", path, "--apply")
        self.assertEqual(self.writes(), [DISABLE, PUT])
        self.assertEqual(self.state["packages"][PKG]["enabled"], 3)
        self.assertEqual(self.state["settings"]["global"][KEY], "0.5")
        self.assertEqual([(row["id"], row["event"]) for row in self.journal(path)],
                         [(1, "intent"), (1, "verified"), (2, "intent"), (2, "verified")])

    def test_noop_and_unowned_target(self):
        self.state["settings"]["global"][KEY] = "0.5"
        self.save()
        path = self.snapshot(setting())
        self.execute("apply", path, "--apply")
        self.assertEqual(self.journal(path), [])
        path = self.snapshot(setting(value="0.25"))
        self.state["settings"]["global"][KEY] = "0.25"
        self.save()
        self.execute("apply", path, "--apply", code=6)
        self.assertEqual(self.writes(), [])

    def test_unsupported_help(self):
        path = self.snapshot(setting())
        self.state["replies"]["settings help"] = dict(stdout="get --user\n")
        self.save()
        self.execute("apply", path, "--apply", code=5)
        self.assertEqual(self.journal(path), [])

    def test_no_effect_and_pending_retry(self):
        path = self.snapshot(setting())
        self.state["effects"][PUT] = "no-effect"
        self.save()
        self.execute("apply", path, "--apply", code=7)
        self.assertEqual([row["event"] for row in self.journal(path)], ["intent"])
        self.snapshot(setting(OTHER_KEY), code=6)
        self.execute("apply", path, "--apply")
        self.assertEqual(self.writes(), [PUT, PUT])
        self.execute("restore", path, "--apply")
        self.assertEqual(self.writes(), [PUT, PUT, DELETE])

    def test_failure_midway_and_transport_replacement(self):
        path = self.snapshot(disable(), setting())
        self.state["effects"][PUT] = "fail"
        self.save()
        self.execute("apply", path, "--apply", code=7)
        self.assertEqual([row["event"] for row in self.journal(path)], ["intent", "verified", "intent"])
        self.state["effects"][PUT] = "replace"
        self.save()
        self.execute("apply", path, "--apply", code=7)
        self.assertEqual(self.writes(), [DISABLE, PUT, PUT])
        self.assertEqual([row["event"] for row in self.journal(path)], ["intent", "verified", "intent"])
        self.execute("apply", path, "--apply", code=6)
        self.assertEqual(self.writes(), [DISABLE, PUT, PUT])

    def test_interrupted_before_and_after_write(self):
        for effect in ("before", "after"):
            with self.subTest(effect=effect):
                path = self.snapshot(setting())
                self.state["effects"][PUT] = effect
                self.save()
                self.execute("apply", path, "--apply", code=-9)
                self.assertEqual([row["event"] for row in self.journal(path)], ["intent"])
                if effect == "after":
                    self.assertIn("ambiguous", self.execute("apply", path, "--apply", code=6).stderr)
                    self.execute("apply", path, "--apply", answer=KEY)
                else:
                    self.execute("apply", path, "--apply")
                self.assertEqual([row["event"] for row in self.journal(path)], ["intent", "verified"])
                self.execute("restore", path, "--apply")

    def test_torn_journal_fails_closed(self):
        path = self.snapshot(setting())
        path.with_name("journal.jsonl").write_bytes(b'{"seq":1,')
        self.execute("apply", path, "--apply", code=4)
        self.assertEqual(self.writes(), [])

    def test_retries_around_every_journal_append(self):
        for phase in ("apply", "restore"):
            for event in ("intent", "verified"):
                for timing in ("before", "after"):
                    with self.subTest(phase=phase, event=event, timing=timing):
                        path = self.snapshot(setting())
                        if phase == "restore":
                            self.execute("apply", path, "--apply")
                        hook = f"""
append = state['Journal'].append
def interrupt(journal, id_, phase, event):
    if event == {event!r} and {timing!r} == 'before':
        os.kill(os.getpid(), signal.SIGKILL)
    append(journal, id_, phase, event)
    if event == {event!r} and {timing!r} == 'after':
        os.kill(os.getpid(), signal.SIGKILL)
state['Journal'].append = interrupt
"""
                        self.interrupt_state(phase, hook, "--from", path, "--apply")
                        self.execute(phase, path, "--apply", answer=KEY)
                        if phase == "apply":
                            self.execute("restore", path, "--apply")
                        self.assertEqual(self.state["settings"]["global"], {})
                        self.assertEqual([record["event"] for record in self.journal(path)],
                                         ["intent", "verified", "intent", "verified"])
        self.assertEqual(self.writes(), [PUT, DELETE] * 8)
