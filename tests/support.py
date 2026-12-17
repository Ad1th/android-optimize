import hashlib
import json
import os
from pathlib import Path
import pty
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SERIAL = "FAKE123"
PKG = "com.facebook.appmanager"
KEY = "window_animation_scale"
OTHER_KEY = "transition_animation_scale"
DISABLE = f"pm disable-user --user 0 {PKG}"
PUT = f"settings --user 0 put global {KEY} 0.5"
DELETE = f"settings --user 0 delete global {KEY}"
SERIAL_HASH = hashlib.sha256(SERIAL.encode()).hexdigest()
INVENTORY = "List of devices attached\nFAKE123 device model:Pixel transport_id:1\n"


def package(enabled=0, uid=10123, system=True):
    return dict(enabled=enabled, uid=uid, system=system, version="123")


class DeviceTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = ROOT
        self.env = dict(os.environ, FAKE_ADB=str(self.root),
                        PATH=str(ROOT / "tests/fake-bin") + os.pathsep + os.environ["PATH"],
                        XDG_STATE_HOME=str(self.root / "state"))
        self.serial = ["-s", SERIAL, "--user", "0"]
        self.state = dict(inventory=INVENTORY, packages={PKG: package()},
                          settings={"global": {}, "secure": {"default_input_method": "com.android.ime/.IME"}},
                          effects={}, replies={
            "am get-current-user": {"stdout": "0\n"},
            "pm list users": {"stdout": "Users:\n\tUserInfo{0:Owner:13} running\n"},
            "dumpsys device_policy": {"stdout": "Current Device Policy Manager state:\n"
                                                "  Enabled Device Admins (User 0, provisioningState: 0):\n"
                                                "    mPasswordOwner=-1\n  Encryption Status: per-user\n"},
            "pm help": {"stdout": " list packages [-e] [-s] [--uid UID] [--user USER_ID]\n"
                                  " enable [--user USER_ID] PACKAGE_OR_COMPONENT\n"
                                  " disable-user [--user USER_ID] PACKAGE_OR_COMPONENT\n"
                                  " default-state [--user USER_ID] PACKAGE_OR_COMPONENT\n"
                                  " query-services [--brief] [--components] [--query-flags FLAGS]\n"},
            "settings help": {"stdout": " list [--user USER_ID] NAMESPACE\n"
                                        " put [--user USER_ID] NAMESPACE KEY VALUE\n"
                                        " delete [--user USER_ID] NAMESPACE KEY\n"},
            "ime help": {"stdout": " list [-a] [-s]\n"},
            "ime list -a -s": {"stdout": "com.android.ime/.IME\n"},
            "dumpsys role": {"stdout": "ROLE MANAGER STATE (dumpsys role):\n  user_states={\n"
                                       "    user_id=0\n    roles={\n      name=android.app.role.HOME\n"
                                       "      holders=com.android.launcher\n    }\n  }\n"},
            "dumpsys appwidget": {"stdout": "Providers:\n \nWidgets:\n \nHosts:\n \nGrants:\n"},
            "dumpsys connectivity": {"stdout": "Current Networks:\n \nNetwork Requests:\n"},
            "dumpsys package service-permissions": {"stdout": "Service permissions:\n"},
        })
        self.fixture("android11")

    def fixture(self, name):
        self.state.update(json.loads((ROOT / "tests/fixtures" / name / "device.json").read_text()))
        self.save()

    def save(self):
        (self.root / "device.json").write_text(json.dumps(self.state))

    def refresh(self):
        self.state = json.loads((self.root / "device.json").read_text())

    def copy_repo(self):
        self.repo = self.root / "repo"
        shutil.copytree(ROOT / "scripts", self.repo / "scripts")
        (self.repo / "references").mkdir()
        return Path(shutil.copy(ROOT / "references/packages.txt", self.repo / "references"))

    def cli(self, script, *args, code=0, answer=None, env=None):
        command = ["/bin/bash", str(self.repo / "scripts" / (script + ".sh")), *map(str, args)]
        options = dict(env=self.env if env is None else env, text=True, capture_output=True, timeout=45)
        if answer is None:
            result = subprocess.run(command, input="", **options)
        else:
            master, slave = pty.openpty()
            try:
                os.write(master, answer.encode() + b"\n")
                result = subprocess.run(command, stdin=slave, **options)
            finally:
                os.close(master)
                os.close(slave)
        self.refresh()
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def calls(self):
        log = self.root / "calls"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def writes(self):
        allowed = {"disable-user", "default-state", "enable", "put", "delete"}
        forbidden = {"force-stop", "clear", "uninstall", "remove-user", "trim-caches", "root",
                     "remount", "tcpip", "connect", "kill-server"}
        commands = [call[3:] for call in self.calls() if call[2:3] == ["shell"]]
        for call in self.calls():
            self.assertFalse(forbidden.intersection(call), call)
        writes = [cmd for cmd in commands if allowed.intersection(cmd)]
        for cmd in writes:
            if cmd[0] == "pm":
                self.assertEqual(cmd[2:4], ["--user", "0"])
                self.assertEqual(len(cmd), 5)
            else:
                self.assertEqual(cmd[:3], ["settings", "--user", "0"])
                self.assertEqual(cmd[4], "global")
        return [" ".join(cmd) for cmd in writes]

    @property
    def user_dir(self):
        return self.root / "state/android-optimize/snapshots" / SERIAL_HASH / "user-0"

    def plan(self, *ops):
        path = self.root / "plan.json"
        path.write_text(json.dumps(dict(schema=1, serial_sha256=SERIAL_HASH, user=0, operations=ops)))
        return path

    def snapshot(self, *ops, code=0):
        result = self.cli("snapshot_state", *self.serial, "--plan", self.plan(*ops), code=code)
        return Path(result.stdout.strip()) if code == 0 else result

    def execute(self, phase, path, *mode, code=0, answer=None):
        script = "apply_plan" if phase == "apply" else "restore_defaults"
        return self.cli(script, *self.serial, "--from", path, *mode, code=code, answer=answer)

    def interrupt_state(self, phase, hook, *args):
        # Run the real engine with one host-side interruption. ADB still resolves to the fake.
        engine = ROOT / "scripts/lib/state.py"
        runner = ("import os, runpy, signal, sys\nos.umask(0o077)\n"
                  "state = runpy.run_path(sys.argv[1])\n") + hook
        runner += "\nstate['main'](*sys.argv[2:])\n"
        result = subprocess.run(
            ["python3", "-I", "-c", runner, str(engine), str(ROOT / "references/packages.txt"),
             phase, *self.serial, *map(str, args)],
            text=True, input="", capture_output=True, timeout=45, env=self.env)
        self.refresh()
        self.assertEqual(result.returncode, -9, result.stdout + result.stderr)

    @staticmethod
    def journal(path):
        return [json.loads(line) for line in path.with_name("journal.jsonl").read_text().splitlines()]


def disable(pkg=PKG):
    return dict(kind="package", package=pkg, target="disabled-user")


def setting(key=KEY, value="0.5"):
    return dict(kind="setting", namespace="global", key=key, target=value)
