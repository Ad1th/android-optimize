"""Validated ADB reads, private snapshots and journaled Android configuration writes."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile

PACKAGE = r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+"
COMPONENT = PACKAGE + r"/\.?[A-Za-z_$][A-Za-z0-9_.$]*"
MANUFACTURER = r"[a-z0-9][a-z0-9 ._-]{0,63}"
SERIAL_NAME = r"[A-Za-z0-9][A-Za-z0-9._-]{0,252}"
DIGEST = r"[0-9a-f]{64}"
RUN = r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{16}"
DECIMAL = r"[0-9]{1,19}"
FINGERPRINT = r"[!-~]{1,256}"
MODEL = r"[ -~]{1,128}"
KEYS = {"window_animation_scale", "transition_animation_scale", "animator_duration_scale"}
LEGACY = {"--all", "--all-disabled-system", "--packages", "--ui", "--unrestrict"}


class Failure(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class PackageRefusal(Failure):
    def __init__(self, message):
        super().__init__(5, message)


def refuse(condition, message):
    if condition:
        raise PackageRefusal(message)


def skip_reason(reason):
    return isinstance(reason, str) and 0 < len(reason) <= 120 and reason.isprintable()


def require(condition, code, message):
    if not condition:
        raise Failure(code, message)


def matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def valid_serial(value):
    if matches(SERIAL_NAME, value):
        return True
    host, _, port = value.rpartition(":")
    if not matches(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        return False
    if matches(SERIAL_NAME, host):
        return True
    if matches(r"\[[0-9A-Fa-f:]+\]", host):
        try:
            ipaddress.IPv6Address(host[1:-1])
            return True
        except ValueError:
            pass
    return False


def fields(record, names):
    require(type(record) is dict and record.keys() == set(names.split()), 4, "Unexpected record fields")


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), 4, "Duplicate JSON key")
    return result


def decode(raw):
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise Failure(4, "Invalid UTF-8 JSON") from None


def encode(record):
    return (json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def regular(fd, private):
    info = os.fstat(fd)
    require(stat.S_ISREG(info.st_mode), 4, "Expected a regular file")
    if private:
        require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o600
                and info.st_nlink == 1, 4, "Unsafe private file ownership or permissions")


def read(path, private=False):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            regular(fd, private)
            data = stream.read(8 * 1024 * 1024 + 1)
        require(len(data) <= 8 * 1024 * 1024, 4, "Input file is too large")
        return data
    except OSError:
        raise Failure(4, "Missing or unreadable input file") from None


def catalog(raw):
    lines = raw.decode("utf-8").split("\n")
    require("\r" not in lines[0] and lines[0] == "# android-optimize-packages-v1", 4,
            "Invalid package catalog header")
    exact, tokens = {}, {}
    for line in lines[1:]:
        require(not any(ord(c) < 32 and c != "\t" or 127 <= ord(c) <= 159 for c in line),
                4, "Control character in package catalog")
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        require(len(parts) == 4, 4, "Invalid package catalog row")
        kind, name, maker, description = parts
        require(kind in ("1", "2", "P", "R") and matches(MANUFACTURER, maker) and maker == maker.strip()
                and description.isprintable() and bool(description.strip()), 4, "Invalid package catalog fields")
        table = tokens if kind == "R" else exact
        require(matches(r"[a-z0-9_]+" if kind == "R" else PACKAGE, name) and name not in table,
                4, "Invalid or duplicate catalog identifier")
        table[name] = (kind, maker)
    return exact, tokens


def scale(value, original=False):
    return (original and value == "null"
            or matches(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", value)
            and len(value) <= 64 and float(value) <= 3.4028235e38)


def resource(op):
    return op["package"] if op["kind"] == "package" else op["key"]


def base_operation(op):
    require(type(op) is dict, 4, "Invalid operation")
    if op.get("kind") == "package":
        require(matches(PACKAGE, op.get("package")), 4, "Invalid package identifier")
        return "package"
    require(op.get("kind") == "setting" and op.get("namespace") == "global"
            and isinstance(op.get("key"), str) and op["key"] in KEYS, 4, "Unsupported operation or setting")
    return "namespace key"


def operations(items):
    require(type(items) is list, 4, "Expected an operations array")
    seen = set()
    for index, op in enumerate(items, 1):
        kind_fields = base_operation(op)
        name = resource(op)
        require(name not in seen, 4, "Duplicate operation resource")
        seen.add(name)
        yield index, op, kind_fields


def plan(raw, serial_hash):
    data = decode(raw)
    fields(data, "schema serial_sha256 user operations")
    require(integer(data["schema"], 1, 1) and integer(data["user"], 0, 0)
            and matches(DIGEST, data["serial_sha256"]), 4, "Invalid plan header")
    require(data["serial_sha256"] == serial_hash, 6, "Plan belongs to a different ADB serial")
    for _, op, keys in operations(data["operations"]):
        fields(op, "kind target " + keys)
        require(op["target"] == "disabled-user" if keys == "package" else scale(op["target"]),
                4, "Invalid plan target value")
    return data["operations"]


def setting_record(record, before):
    fields(record, "present value")
    present, value = record["present"], record["value"]
    require(present is True and scale(value, before) or before and present is False and value is None,
            4, "Invalid setting record")


def snapshot(data, directory, serial_hash):
    fields(data, "schema run_id created_utc device catalog_sha256 plan_sha256 complete operations")
    require(integer(data["schema"], 1, 1) and data["complete"] is True
            and matches(RUN, data["run_id"]) and data["run_id"] == directory.name
            and matches(DIGEST, data["catalog_sha256"]) and matches(DIGEST, data["plan_sha256"])
            and matches(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", data["created_utc"]),
            4, "Invalid snapshot header")
    created = datetime.strptime(data["created_utc"], "%Y-%m-%dT%H:%M:%SZ")
    require(created.strftime("%Y%m%dT%H%M%SZ") == data["run_id"][:16], 4, "Snapshot timestamp mismatch")
    dev = data["device"]
    fields(dev, "serial_sha256 fingerprint sdk manufacturer model user")
    require(matches(DIGEST, dev["serial_sha256"]) and matches(FINGERPRINT, dev["fingerprint"])
            and matches(MODEL, dev["model"]) and bool(dev["model"].strip())
            and matches(MANUFACTURER, dev["manufacturer"]) and integer(dev["sdk"], 1, 999)
            and integer(dev["user"], 0, 0), 4, "Invalid snapshot device metadata")
    require(dev["serial_sha256"] == serial_hash, 6, "Snapshot belongs to another ADB serial")
    for index, op, keys in operations(data["operations"]):
        pkg = keys == "package"
        require(integer(op.get("id"), index, index), 4, "Invalid snapshot operation ID")
        if pkg and "skipped" in op:
            fields(op, "id kind package target skipped")
            require(op["target"] == "disabled-user" and skip_reason(op["skipped"]), 4,
                    "Invalid skipped package record")
            continue
        fields(op, "id kind before target " + keys + (" uid version_code" if pkg else ""))
        before, target = op["before"], op["target"]
        if pkg:
            fields(before, "installed enabled_state")
            fields(target, "enabled_state")
            require(before["installed"] is True and integer(before["enabled_state"], 0, 1)
                    and integer(target["enabled_state"], 3, 3) and integer(op["uid"], 0, 99999)
                    and matches(DECIMAL, op["version_code"]), 4, "Invalid package state record")
        else:
            setting_record(before, True)
            setting_record(target, False)
    return data


def adb_text(raw):
    text = raw.decode("utf-8").replace("\r\n", "\n")
    require(not any(ord(c) < 32 and c not in "\n\t" or 127 <= ord(c) <= 159 for c in text),
            4, "Control character in ADB output")
    require(not re.search(r"(?im)^\s*(?:error:|exception|securityexception|permission denial|"
                          r"can't find service|unknown command|failure\b)", text), 4, "ADB returned an error record")
    return text


def records(text):
    return text.removesuffix("\n").split("\n") if text else []


def packages(text, skipped=None):
    result = set()
    for line in records(text):
        require(matches(r"package:[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*", line), 4,
                "Malformed package inventory record")
        name = line[8:]
        if not matches(PACKAGE, name) and skipped is not None:
            skipped.add(name)
        require(name not in result, 4, "Duplicate package inventory record")
        result.add(name)
    return result


def only(pattern, text, message):
    values = re.findall(pattern, text, re.M)
    require(len(values) == 1, 4, message)
    return values[0]


class Device:
    def __init__(self, serial, audit=False):
        self.adb = shutil.which("adb")
        require(self.adb is not None, 3, "ADB is required on PATH")
        self.env = {k: v for k, v in os.environ.items() if k not in ("ANDROID_SERIAL", "ADB_TRANSPORT_ID")}
        self.serial, self.transport = self.select(serial)
        require(audit or self.transport, 5, "ADB transport ID required for state operations")
        self.route = ("-t", self.transport) if self.transport else ("-s", self.serial)
        self.serial_hash = sha(self.serial.encode())
        self.metadata = self.identity()
        self.warned_vpn = False

    def call(self, *args, code=3, probe=False):
        try:
            reply = subprocess.run([self.adb, *args], stdin=subprocess.DEVNULL, capture_output=True,
                                   timeout=15, env=self.env, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise Failure(code, "ADB command unavailable or timed out") from None
        require(reply.returncode == 0, code, "ADB command failed (exit %d)" % reply.returncode)
        startup = (args == ("devices", "-l") and re.fullmatch(
            rb"\* daemon not running; starting now at tcp:[0-9]+\r?\n\* daemon started successfully\r?\n",
            reply.stderr))
        require(not reply.stderr or probe or startup, code, "ADB command reported an error on stderr")
        if probe and reply.stderr:
            stderr = adb_text(reply.stderr)
            require(not reply.stdout, code, "Command help returned mixed output")
            return stderr
        return adb_text(reply.stdout)

    def select(self, serial):
        lines = records(self.call("devices", "-l"))
        require(lines and lines[0] == "List of devices attached", 4, "Malformed ADB inventory header")
        inventory = {}
        transports = set()
        for line in filter(None, lines[1:]):
            parts = line.split()
            require(len(parts) >= 2 and valid_serial(parts[0]), 4, "Malformed ADB inventory row")
            name, state = parts[:2]
            ids = [part[13:] for part in parts[2:] if part.startswith("transport_id:")]
            require(len(ids) <= 1 and all(matches(r"[1-9][0-9]{0,19}", item) for item in ids), 4,
                    "Malformed ADB transport ID")
            transport = ids[0] if ids else None
            require(name not in inventory and (transport is None or transport not in transports), 3,
                    "Ambiguous ADB inventory")
            inventory[name] = state, transport
            transports.add(transport)
        authorized = [name for name, (state, _) in inventory.items() if state == "device"]
        if serial is None:
            require(len(authorized) == 1, 3, "Specify -s for exactly one authorized ADB target")
            serial = authorized[0]
        require(serial in authorized, 3, "Selected ADB target is absent or unauthorized")
        return serial, inventory[serial][1]

    def shell(self, *args, code=3, probe=False):
        return self.call(*self.route, "shell", *args, code=code, probe=probe)

    def identity(self):
        reported = self.call(*self.route, "get-serialno").removesuffix("\n")
        require(reported == self.serial, 6, "ADB serial identity changed")
        properties = {}
        for field, prop, pattern in (
            ("model", "ro.product.model", MODEL),
            ("manufacturer", "ro.product.manufacturer", r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}"),
            ("fingerprint", "ro.build.fingerprint", FINGERPRINT),
            ("sdk", "ro.build.version.sdk", r"[1-9][0-9]{0,2}"),
        ):
            value = self.shell("getprop", prop).removesuffix("\n")
            require(value and matches(pattern, value) and value == value.strip(), 3,
                    "Unavailable or invalid Android " + field)
            properties[field] = value
        require(self.shell("getprop", "sys.boot_completed").removesuffix("\n") == "1", 3,
                "Android boot is incomplete")
        return dict(properties, serial_sha256=self.serial_hash, user=0, sdk=int(properties["sdk"]),
                    manufacturer=properties["manufacturer"].lower())

    def scope(self):
        current = self.shell("am", "get-current-user").removesuffix("\n")
        require(matches(r"[0-9]{1,9}", current), 4, "Invalid current Android user")
        output = records(self.shell("pm", "list", "users"))
        require(output and output[0] == "Users:" and len(output) > 1, 4, "Invalid Android user inventory")
        users = {}
        for line in output[1:]:
            match = re.fullmatch(r"\s*UserInfo\{([0-9]{1,9}):[^{}\n]*:([0-9a-fA-F]{1,8})\}(?: running)?", line)
            require(match and match[1] not in users, 4, "Ambiguous Android user record")
            users[match[1]] = int(match[2], 16)
        require(current == "0" and users.keys() == {"0"} and users["0"] & 0x2
                and not users["0"] & 0x20, 5, "Only a single foreground personal Android user 0 is supported")
        headless = self.shell("getprop", "ro.fw.mu.headless_system_user").removesuffix("\n")
        require(headless in ("", "0", "false"), 5, "Headless or unknown Android user configuration")

    def policy(self):
        policy = self.shell("dumpsys", "device_policy", code=5)
        require(policy.startswith("Current Device Policy Manager state:\n")
                and re.search(r"(?m)^ +Encryption Status: .+$", policy), 5, "Device policy is inconclusive")
        require(not re.search(r"(?im)^\s*(?:Device Owner|Profile Owner|Removing Device Admins)\b", policy),
                5, "Managed Android device")
        admins = re.findall(r"(?m)^ +Enabled Device Admins \(User ([0-9]+), provisioningState: ([0-9]+)\):$",
                            policy)
        require(admins == [("0", "0")], 5, "Device provisioning is managed or inconclusive")
        components = re.findall(r"(?m)^[ \t]+([^\s/:]+/[^\s:]+):[ \t]*$", policy)
        components = [item.removeprefix("ComponentInfo{").removesuffix("}")
                      if item.startswith("ComponentInfo{") and item.endswith("}") else item
                      for item in components]
        require(all(matches(COMPONENT, item) for item in components), 5, "Device administrators are inconclusive")
        return {item.split("/", 1)[0] for item in components}

    def check(self):
        require(self.select(self.serial)[1] == self.transport, 6, "ADB transport was replaced")
        require(self.identity() == self.metadata, 6, "Android device identity changed")
        self.scope()
        return self.policy()

    def probe(self, command, *options):
        help_text = self.shell(*command, "help", code=5, probe=True)
        require(all(re.search(option, help_text, re.M) for option in options), 5,
                "Required command options are unavailable")

    def capabilities(self, ops):
        if any(op["kind"] == "package" for op in ops):
            self.probe(("pm",), r"\blist packages\b", r"\[-e\]", r"\[-s\]", r"\[--uid UID\]", r"\[--user USER_ID\]",
                       r"^\s*disable-user \[--user", r"^\s*enable \[--user", r"^\s*default-state \[--user")
            self.probe(("ime",), r"\blist \[-a\] \[-s\]")
        if any(op["kind"] == "setting" for op in ops):
            self.probe(("settings",), r"\blist\b", r"\bput\b", r"\bdelete\b", r"--user")

    def settings(self, namespace):
        result = {}
        for line in records(self.shell("settings", "--user", "0", "list", namespace)):
            key, sep, value = line.partition("=")
            require(sep and matches(r"[A-Za-z0-9_][A-Za-z0-9_.:-]*", key) and key not in result,
                    4, "Malformed or duplicate settings record")
            result[key] = value
        return result

    def setting(self, key):
        values = self.settings("global")
        value = values.get(key)
        require(value is None or scale(value, original=True), 4, "Unsupported stored animation value")
        return {"present": key in values, "value": value}

    def pkg(self, name, known=None):
        dump = self.shell("dumpsys", "package", name)
        entries = list(re.finditer(r"(?m)^  Package \[([^\]\n]+)\] \([^\n]+\):$", dump))
        # Updated system packages can also have a factory record under Hidden system packages.
        active, _, _ = dump.partition("\nHidden system packages:")
        entries = [entry for entry in entries if entry.start() < len(active)]
        if known and (not dump.strip() or dump.strip() == "Unable to find package: " + name):
            raise Failure(6, "Package disappeared")
        require(len(entries) == 1 and entries[0][1] == name, 4, "Missing or ambiguous package dump")
        active = active[entries[0].end():]
        uid = only(r"^    (?:userId|appId)=(.*)$", active, "Missing or ambiguous package UID")
        version = only(r"^    versionCode=([^ ]*)(?: .*)?$", active, "Missing or ambiguous package version")
        require(matches(r"[0-9]{1,5}", uid) and matches(DECIMAL, version), 4, "Malformed package identity")
        uid = int(uid)
        if known:
            require((uid, version) == (known["uid"], known["version_code"]), 6, "Package UID or version changed")
        user = only(r"^    User 0: (.+)$", active, "Missing or ambiguous package user state")
        installed = only(r"(?:^| )installed=([^ ]*)", user, "Invalid package installation state")
        enabled = only(r"(?:^| )enabled=([^ ]*)", user, "Invalid package enabled override")
        require(installed in ("true", "false") and matches("[0-4]", enabled), 4, "Malformed package user state")
        require(installed == "true", 6 if known else 5, "Package is not installed for user 0")
        shared = re.search(r"(?m)^    sharedUser(?:Id)?=", active) is not None
        return uid, version, int(enabled), shared

    def package_inventory(self, name, state, known=False):
        uid, _, _, shared = state
        refuse(not 10000 <= uid <= 19999 or shared, "System or shared package UID is protected")
        uid_packages = packages(self.shell("pm", "list", "packages", "--user", "0", "--uid", str(uid)))
        require(name in uid_packages, 6 if known else 5, "Package is no longer installed for user 0")
        refuse(uid_packages != {name}, "Shared UID is protected")
        system = packages(self.shell("pm", "list", "packages", "--user", "0", "-s", name))
        refuse(name not in system, "Only system packages can be changed")

    def protect(self, name, exact, admins):
        refuse(exact.get(name, (None,))[0] == "P", "Catalog-protected package")
        refuse(name in admins, "Package is an active device administrator")
        role = self.shell("dumpsys", "role", code=5)
        require(role.startswith("ROLE MANAGER STATE (dumpsys role):\n")
                and only(r"^\s+user_id=([0-9]+)$", role, "Inconclusive role user") == "0"
                and re.search(r"(?m)^\s+roles=\{", role)
                and role.count("{") == role.count("}"), 5, "Role holders are inconclusive")
        holders = re.findall(r"(?m)^\s*holders=(.*)$", role)
        require(all(matches(PACKAGE, holder) for holder in holders), 4, "Invalid role holder")
        refuse(name in holders, "Package holds a protected Android role")

        components = records(self.shell("ime", "list", "-a", "-s", code=5))
        require(components, 5, "IME inventory is inconclusive")
        secure = self.settings("secure")
        for key in ("enabled_notification_listeners", "enabled_accessibility_services", "default_input_method"):
            value = secure.get(key)
            if value and value != "null":
                components.extend(value.split(":"))
        require(all(matches(COMPONENT, item) for item in components), 4, "Malformed protected component")
        refuse(name in {item.split("/", 1)[0] for item in components}, "Package hosts a protected service")
        always_on = secure.get("always_on_vpn_app")
        require(always_on in (None, "", "null") or matches(PACKAGE, always_on), 4, "Invalid always-on VPN package")
        refuse(always_on == name, "Package is an always-on VPN")

        widgets = self.shell("dumpsys", "appwidget", code=5)
        active = only(r"^Widgets:\n([\s\S]*?)^Hosts:$", widgets, "Inconclusive active widget inventory")
        widget_lines = [line.strip() for line in records(active) if line.strip()]
        require(widgets.startswith("Providers:\n") and all(
            re.match(r"(?:\[[0-9]+\] id=[0-9]+$|(?:host|provider|host\.callbacks|views)=)", line)
            for line in widget_lines), 5, "Unsupported widget inventory format")
        refuse(re.search(r"(?<![\w.])" + re.escape(name) + r"(?![\w.])", active), "Package has an active widget")

    def has_vpn_service(self, name):
        permission = "android.permission.BIND_VPN_SERVICE"
        lines = records(self.shell("dumpsys", "package", "service-permissions"))
        require(lines and lines[0] == "Service permissions:", 4, "Missing service permissions header")
        indexed = set()
        for line in filter(str.strip, lines[1:]):
            owner = re.match(rf"[ \t]*({PACKAGE}|android)/", line)
            require(owner, 4, "Malformed service permissions row")
            if owner[1] == name:
                row = re.fullmatch(rf"[ \t]*({COMPONENT}): ({PACKAGE})", line)
                require(row, 4, "Malformed package service permission")
                if row[2] == permission:
                    return True
                indexed.add(row[1])

        # The permission index lists services with intent filters. Check any remaining declarations explicitly.
        dump = self.shell("dumpsys", "package", "--all-components", name)
        require(not dump.startswith("Unknown argument:"), 4, "Package component listing is unsupported")
        active = dump.partition("\nHidden system packages:")[0]
        package_dump = only(rf"^Packages:\n  Package \[{re.escape(name)}\] \([^\n]+\):\n"
                            r"([\s\S]*?)^    User 0: ", active, "Missing package component inventory")
        sections = re.findall(r"(?m)^    services:\n([\s\S]*?)(?=^    \S|\Z)", package_dump)
        headings = re.findall(r"(?im)^[ \t]+services[ \t]*:", package_dump)
        require(len(sections) == len(headings) <= 1 and all(sections), 4, "Malformed package service inventory")
        for component in records("".join(sections)):
            component = component.strip()
            require(matches(COMPONENT, component) and component.startswith(name + "/"), 4,
                    "Invalid package service component")
            if component not in indexed:
                # Include disabled and both direct-boot-aware and unaware components.
                info = self.shell("pm", "query-services", "--user", "0", "--query-flags", "786944",
                                  "-n", component)
                require(info.startswith("1 services found:\n") and re.search(r"(?m)^ +ServiceInfo:$", info),
                        4, "Missing service details")
                value = only(r"^[ \t]+permission=([\w.]+)$", info, "Missing service permission")
                if value == permission:
                    return True
        return False

    def protect_active_vpn(self, name, uid):
        networks = self.shell("dumpsys", "connectivity", code=5)
        active = only(r"^[ \t]*Current Networks:\n([\s\S]*?)^[ \t]*(?:Network Requests|Status for known UIDs):",
                      networks, "Inconclusive active network inventory")
        unknown = False
        for line in records(active):
            if not re.match(r"\s*NetworkAgentInfo\b", line) or not re.search(
                    r"\bTransports: (?:[A-Z_][A-Z_0-9]*\|)*VPN\b|\btype: VPN\b|\[VPN\b|\bVpnTransportInfo\b", line):
                continue
            # Current VPN agents expose their owner in NetworkCapabilities.
            owners = re.findall(r"\bOwnerUid: ([0-9]{1,10})(?=[ \]]|$)", line)
            if len(owners) == 1:
                refuse(int(owners[0]) == uid, "Package owns an active VPN")
            else:
                unknown = True
        if unknown:
            try:
                vpn_service = self.has_vpn_service(name)
            except (Failure, UnicodeDecodeError):
                raise PackageRefusal("VPN service check inconclusive; active VPN owner unknown") from None
            refuse(vpn_service, "possible VPN owner; active VPN owner unknown")
            if not self.warned_vpn:
                print("Warning: active VPN owner could not be determined", file=sys.stderr)
                self.warned_vpn = True

    def observe(self, op):
        if op["kind"] == "setting":
            return self.setting(op["key"])
        state = self.pkg(op["package"], op)
        self.package_inventory(op["package"], state, known=True)
        return {"installed": True, "enabled_state": state[2]}

    def write(self, op, desired):
        if op["kind"] == "package":
            name = op["package"]
            command = {0: "default-state", 1: "enable", 3: "disable-user"}[desired["enabled_state"]]
            state = {0: "default", 1: "enabled", 3: "disabled-user"}[desired["enabled_state"]]
            output = self.shell("pm", command, "--user", "0", name, code=7)
            expected = f"Package {name} new state: {state}"
            require(output.removesuffix("\n") == expected, 7, "Unexpected package mutation result")
        else:
            key = op["key"]
            if desired["present"]:
                require(self.shell("settings", "--user", "0", "put", "global", key, desired["value"], code=7) == "",
                        7, "Unexpected settings write result")
            else:
                require(self.shell("settings", "--user", "0", "delete", "global", key, code=7) == "Deleted 1 rows\n",
                        7, "Unexpected settings deletion result")


def absolute(raw, code):
    if raw == "/":
        return Path(raw)
    require(raw.startswith("/") and not raw.startswith("//") and
            not any(part in (".", "..", "") for part in raw.split("/")[1:])
            and all(ord(c) >= 32 and ord(c) != 127 for c in raw), code, "Expected a canonical absolute path")
    return Path(raw)


def private_dirs(path, boundary, create):
    for part in reversed((path, *path.parents)):
        private = part == boundary or boundary in part.parents
        if create and (private or not part.exists()):
            try:
                part.mkdir(mode=0o700)
                sync_dir(part.parent)
            except FileExistsError:
                pass
        info = part.lstat()
        require(stat.S_ISDIR(info.st_mode), 3, "State path contains a symlink or non-directory")
        if private:
            require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700, 3,
                    "State directory must be owned by the caller with mode 0700")
        else:
            sticky = info.st_uid == 0 and info.st_mode & stat.S_ISVTX
            require(info.st_uid in (0, os.getuid()) and (not info.st_mode & 0o022 or sticky), 3,
                    "Unsafe state directory ancestor")


def state_path(serial_hash, repo):
    root = os.environ.get("XDG_STATE_HOME")
    if not root:
        root = str(absolute(os.environ.get("HOME", ""), 3) / ".local/state")
    base = absolute(root.rstrip("/") or "/", 3) / "android-optimize"
    require(repo != base and repo not in base.parents, 3, "State must be stored outside the repository")
    return base, base / "snapshots" / serial_hash / "user-0"


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def lock(base, device_dir, create):
    private_dirs(device_dir, base, create)
    require(os.access(device_dir, os.W_OK | os.X_OK), 3, "State directory is not writable")
    path = device_dir.parent / ".lock"
    flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(path, flags | (os.O_CREAT if create else 0), 0o600)
    try:
        regular(fd, True)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Failure(3, "Another state operation holds the device lock") from None
        yield
    finally:
        os.close(fd)


def load_snapshot(directory, serial_hash):
    raw = read(directory / "snapshot.json", private=True)
    require(read(directory / "snapshot.sha256", private=True) == (sha(raw) + "\n").encode(), 4,
            "Snapshot checksum mismatch")
    return snapshot(decode(raw), directory, serial_hash)


class Journal:
    def __init__(self, directory, ops):
        self.path = directory / "journal.jsonl"
        raw = read(self.path, private=True)
        require(not raw or raw.endswith(b"\n"), 4, "Journal has an incomplete record; reconcile before proceeding")
        self.seq = 0
        self.applied, self.restored, self.skipped = {}, {}, {}
        self.ids = [op["id"] for op in ops if "skipped" not in op and original(op) != op["target"]]
        self.package_ids = {op["id"] for op in ops if op["kind"] == "package"}
        for line in raw.splitlines():
            self.accept(decode(line))

    def accept(self, entry):
        skip = type(entry) is dict and entry.get("event") == "skipped"
        fields(entry, "seq id phase event reason" if skip else "seq id phase event")
        seq, id_, phase, event = (entry[key] for key in ("seq", "id", "phase", "event"))
        require(integer(seq, self.seq + 1, self.seq + 1) and type(id_) is int and id_ in self.ids
                and phase in ("apply", "restore") and event in ("intent", "verified", "skipped"),
                4, "Invalid journal event")
        apply = phase == "apply"
        require(not skip or apply and id_ in self.package_ids and skip_reason(entry["reason"]),
                4, "Invalid journal skip")
        status = self.applied if apply else self.restored
        candidates = self.ids if apply else reversed(self.applied)
        pending = next((i for i in candidates if i not in self.skipped and status.get(i) != "verified"), None)
        prior = status.get(id_)
        allowed = prior == "intent" or prior is None and (event != "verified" or not apply)
        require(id_ == pending and (not apply or not self.restored) and allowed
                and (event != "intent" or prior is None),
                4, "Invalid journal transition")
        if skip:
            self.applied.pop(id_, None)
            self.skipped[id_] = entry["reason"]
        else:
            status[id_] = event
        self.seq = seq

    def append(self, id_, phase, event, reason=None):
        entry = dict(seq=self.seq + 1, id=id_, phase=phase, event=event)
        if reason is not None:
            entry["reason"] = reason
        self.accept(entry)
        data = encode(entry)
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                regular(fd, True)
                require(os.write(fd, data) == len(data), 7, "Incomplete journal write")
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:
            raise Failure(7, "Unable to flush journal record") from None

    def active(self):
        return any(self.restored.get(id_) != "verified" for id_ in self.applied)


def other_runs(base, device_dir, serial_hash, current=None):
    for directory in device_dir.iterdir():
        if directory == current or not matches(RUN, directory.name):
            continue
        private_dirs(directory, base, False)
        data = load_snapshot(directory, serial_hash)
        require(not Journal(directory, data["operations"]).active(), 6,
                "Reconcile the existing run before starting another: " + str(directory / "snapshot.json"))


def publish(device_dir, data, serial_hash):
    final = device_dir / data["run_id"]
    snapshot(data, final, serial_hash)
    raw = encode(data)
    with tempfile.TemporaryDirectory(prefix=".pending-", dir=device_dir) as temp:
        staging = Path(temp)
        for name, contents in (("snapshot.json", raw), ("snapshot.sha256", (sha(raw) + "\n").encode()),
                               ("journal.jsonl", b"")):
            with (staging / name).open("xb") as stream:
                stream.write(contents)
                stream.flush()
                os.fsync(stream.fileno())
        sync_dir(staging)
        staging.rename(final)
        sync_dir(device_dir)
    return final / "snapshot.json"


def skipped_package(op, index, error):
    print(f"{op['package']}: skipped ({error})", file=sys.stderr)
    return dict(op, id=index, skipped=str(error))


def capture(dev, approved, catalog_hash, plan_hash, exact, admins, device_dir):
    captured = []
    for index, op in enumerate(approved, 1):
        record = dict(op, id=index)
        if op["kind"] == "package":
            name = op["package"]
            try:
                dev.protect(name, exact, admins)
                state = dev.pkg(name)
                dev.package_inventory(name, state)
                uid, version, enabled, _ = state
                dev.protect_active_vpn(name, uid)
            except PackageRefusal as error:
                record = skipped_package(op, index, error)
            else:
                require(enabled in (0, 1) and name in packages(dev.shell("pm", "list", "packages",
                        "--user", "0", "-e", "-s", name)), 5, "Package was already disabled")
                record.update(uid=uid, version_code=version, before=dict(installed=True, enabled_state=enabled),
                              target=dict(enabled_state=3))
        else:
            record.update(before=dev.setting(op["key"]), target=dict(present=True, value=op["target"]))
        captured.append(record)
    dev.check()
    for index, record in enumerate(captured):
        if "skipped" in record:
            continue
        if record["kind"] == "setting":
            require(dev.setting(record["key"]) == record["before"], 6, "State changed during snapshot capture")
            continue
        name = record["package"]
        state = dev.pkg(name, record)
        require(state[2] == record["before"]["enabled_state"], 6, "State changed during snapshot capture")
        try:
            dev.package_inventory(name, state, known=True)
        except PackageRefusal as error:
            captured[index] = skipped_package(approved[index], record["id"], error)
    now = datetime.now(timezone.utc)
    data = dict(schema=1, run_id=now.strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(8),
                created_utc=now.strftime("%Y-%m-%dT%H:%M:%SZ"), device=dev.metadata,
                catalog_sha256=catalog_hash, plan_sha256=plan_hash, complete=True, operations=captured)
    print(publish(device_dir, data, dev.serial_hash))


def original(op):
    return op["before"] if op["kind"] == "setting" else {"enabled_state": op["before"]["enabled_state"]}


def current_value(dev, op):
    value = dev.observe(op)
    if op["kind"] == "package":
        return {"enabled_state": value["enabled_state"]}
    return value


def confirm(label, apply):
    print(f"{label}: target present after an unverified intent; attribution is ambiguous.", file=sys.stderr)
    if not apply:
        return
    require(sys.stdin.isatty(), 6, "Re-run with --apply in a terminal to confirm reconciliation")
    print(f"Type {label} to confirm this change belongs to the interrupted run: ", file=sys.stderr, end="", flush=True)
    require(sys.stdin.readline().removesuffix("\n") == label, 6, "Reconciliation was declined")


def execute(dev, ops, journal, phase, apply, exact):
    restoring = phase == "restore"
    require(restoring or not journal.restored, 6, "This run has entered restoration; capture a new approved plan")
    status = journal.restored if restoring else journal.applied
    applied_count = skipped_count = 0
    for op in reversed(ops) if restoring else ops:
        id_, label = op["id"], resource(op)
        reason = op.get("skipped") or journal.skipped.get(id_)
        if reason:
            if not restoring:
                print(f"{label}: skipped ({reason})")
                skipped_count += 1
            continue
        event = status.get(id_)
        applied = journal.applied.get(id_)
        if restoring and (applied is None or event == "verified"):
            continue
        before, target = original(op), op["target"]
        applying_package = not restoring and op["kind"] == "package"
        if applying_package:
            state = dev.pkg(label, op)
            current = {"enabled_state": state[2]}
        else:
            current = current_value(dev, op)
        desired, expected = (before, target) if restoring else (target, before)
        if current == desired:
            if not restoring and (event == "verified" or before == target):
                continue
            require(restoring or event == "intent", 6, f"{label}: target already present without a recorded intent")
            if not restoring:
                confirm(label, apply)
            if apply:
                require(current_value(dev, op) == desired, 6, f"{label}: state changed before reconciliation")
                journal.append(id_, phase, "verified")
                applied_count += 1
            print(f"{label}: {'reconciled' if apply else 'would reconcile'}")
            continue
        require(current == expected and event != "verified", 6, f"{label}: state conflict")
        if restoring and applied == "intent" and event is None:
            confirm(label, apply)
        if applying_package:
            admins = dev.check() if apply else dev.policy()
            try:
                dev.protect(label, exact, admins)
                if apply:
                    state = dev.pkg(label, op)
                    require(state[2] == expected["enabled_state"], 6, f"{label}: state changed before write")
                dev.package_inventory(label, state, known=True)
                dev.protect_active_vpn(label, state[0])
            except PackageRefusal as error:
                if apply:
                    journal.append(id_, phase, "skipped", str(error))
                print(f"{label}: skipped ({error})")
                skipped_count += 1
                continue
        if not apply:
            print(f"{label}: would {phase}")
            continue
        if not applying_package:
            require(current_value(dev, op) == expected, 6, f"{label}: state changed before write")
            dev.check()
        if event is None:
            journal.append(id_, phase, "intent")
        try:
            dev.write(op, desired)
            require(current_value(dev, op) == desired, 7, "Readback differs from requested state")
        except Failure as error:
            raise Failure(7, f"{label}: {error}; reconcile this snapshot before another run") from None
        journal.append(id_, phase, "verified")
        applied_count += 1
        print(f"{label}: {phase} verified")
    if not restoring and apply:
        print(f"{applied_count} applied, {skipped_count} skipped")


def audit(dev, exact, tokens):
    skipped = set()
    enabled = packages(dev.shell("pm", "list", "packages", "--user", "0", "-e"), skipped)
    system = packages(dev.shell("pm", "list", "packages", "--user", "0", "-e", "-s"), skipped)
    require(not system - enabled, 4, "Package inventories changed during audit")
    maker = dev.metadata["manufacturer"]
    headings = (("1", "Enabled matching review candidates"), ("2", "Enabled optional features"),
                ("P", "Protected matches"))
    for kind, heading in headings:
        print("=== " + heading + " ===")
        for name, (classification, manufacturer) in sorted(exact.items()):
            if classification == kind and name in (enabled if kind == "P" else system) and (
                    kind == "P" or manufacturer in ("any", maker)):
                print(name)
    print("=== Unclassified system-package pattern matches ===")
    discovery = [name for name, (_, manufacturer) in tokens.items() if manufacturer in ("any", maker)]
    for name in sorted(system - exact.keys() - skipped):
        if any(token in name.lower() for token in discovery):
            print(name)
    print("=== Unsupported or incomplete checks ===")
    for name in sorted(skipped):
        print(f"Unsupported package identifier: {name}")
    print("Protected roles and device management require snapshot preflight.")


class CLI(argparse.ArgumentParser):
    def error(self, message):
        raise Failure(2, "Invalid arguments. Use --help for supported options.")


class Once(argparse.Action):
    def __call__(self, parser, namespace, value, option_string=None):
        require(getattr(namespace, self.dest) is None, 2, "Repeated option: " + option_string)
        setattr(namespace, self.dest, True if self.nargs == 0 else value)


def cli(phase, argv):
    require(not LEGACY.intersection(argv), 2,
            "Legacy restore flags were removed. Use --from SNAPSHOT to preview and --apply to restore it.")
    names = {"audit": "audit_bloat", "snapshot": "snapshot_state", "apply": "apply_plan",
             "restore": "restore_defaults"}
    parser = CLI(prog=f"{names[phase]}.sh", allow_abbrev=False)
    parser.add_argument("-s", action=Once, required=phase != "audit", metavar="SERIAL")
    parser.add_argument("--user", action=Once, choices=["0"], required=phase != "audit")
    if phase == "snapshot":
        parser.add_argument("--plan", action=Once, required=True, metavar="PLAN.json")
    if phase in ("apply", "restore"):
        parser.add_argument("--from", dest="source", action=Once, required=True, metavar="SNAPSHOT")
        modes = parser.add_mutually_exclusive_group()
        modes.add_argument("--apply", action=Once, nargs=0)
        modes.add_argument("--dry-run", action=Once, nargs=0)
    args = parser.parse_args(argv)
    require(args.s is None or valid_serial(args.s), 2, "Invalid ADB serial")
    return args


def main(catalog_file, phase, *argv):
    args = cli(phase, argv)
    require(sys.version_info >= (3, 9), 3, "Python 3.9 or newer is required")
    # Restoration depends on the snapshot and journal, independent of today's catalog.
    raw_catalog = read(Path(catalog_file)) if phase != "restore" else b""
    exact, tokens = catalog(raw_catalog) if raw_catalog else ({}, {})
    require(phase == "restore" or bool(raw_catalog), 4, "Empty package catalog")
    if phase == "audit":
        audit(Device(args.s, audit=True), exact, tokens)
        return
    serial_hash = sha(args.s.encode())
    repo = Path(__file__).resolve().parents[2]
    base, device_dir = state_path(serial_hash, repo)
    if phase == "snapshot":
        raw_plan = read(Path(args.plan))
        approved = plan(raw_plan, serial_hash)
    else:
        path = absolute(args.source, 2)
        require(path.name == "snapshot.json" and matches(RUN, path.parent.name), 4, "Invalid snapshot path")
        require(path.parent.parent == device_dir, 6, "Snapshot is outside this device's state path")
    dev = Device(args.s)
    dev.scope()
    admins = dev.policy()
    with lock(base, device_dir, create=phase == "snapshot"):
        if phase == "snapshot":
            other_runs(base, device_dir, serial_hash)
            dev.capabilities(approved)
            capture(dev, approved, sha(raw_catalog), sha(raw_plan), exact, admins, device_dir)
            return
        private_dirs(path.parent, base, False)
        data = load_snapshot(path.parent, serial_hash)
        require(data["device"] == dev.metadata, 6, "Snapshot device identity mismatch")
        ops = data["operations"]
        journal = Journal(path.parent, ops)
        if phase == "apply":
            require(data["catalog_sha256"] == sha(raw_catalog), 6, "Catalog changed since snapshot capture")
            other_runs(base, device_dir, serial_hash, path.parent)
        dev.capabilities([op for op in ops if "skipped" not in op and op["id"] not in journal.skipped])
        execute(dev, ops, journal, phase, args.apply, exact)


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except Failure as error:
        print(error, file=sys.stderr)
        sys.exit(error.code)
    except (ValueError, UnicodeError, OverflowError):
        print("Invalid input data", file=sys.stderr)
        sys.exit(4)
    except OSError as error:
        print(f"State filesystem operation failed (errno {error.errno})", file=sys.stderr)
        sys.exit(3)
    except KeyboardInterrupt:
        sys.exit(7)
