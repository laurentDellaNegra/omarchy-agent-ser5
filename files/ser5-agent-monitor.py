#!/usr/bin/env python3
# Managed by omarchy-agent-ser5 (playbooks/60-agent-monitoring.yml).
"""Watch what the restricted user does and note what needs the admin's attention.

Sources, all outside the agent's reach:
  - the kernel audit log: programs the agent starts, file access it is refused
  - the journal: packets the firewall refused, polkit refusals, memory and
    task limits

Commands:
  run              follow the sources and append to the notification log
  report [--hours] print the notifications of a period and a summary of the
                   full record
  mark TEXT        append one INFO line (used by the sanity check)
  note LEVEL KIND TEXT
                   append one line of another level (used by the sanity check
                   to report its own failures)

Only the Python standard library is used. Settings are read from
/etc/ser5/agent-monitor.json, written by the playbook.
"""

import argparse
import glob
import gzip
import ipaddress
import json
import os
import re
import select
import signal
import subprocess
import sys
import time
from collections import Counter, OrderedDict
from datetime import datetime, timezone

CONFIG_PATH = "/etc/ser5/agent-monitor.json"
AUDIT_LOG = "/var/log/audit/audit.log"

AUDIT_LINE = re.compile(r"^type=(\S+) msg=audit\((\d+)\.\d+:(\d+)\):\s?(.*)$")
AUDIT_FIELD = re.compile(r'([A-Za-z0-9_\[\]]+)=("(?:[^"\\]|\\.)*"|\S*)')
HEX_VALUE = re.compile(r"^(?:[0-9A-Fa-f]{2})+$")
KERNEL_FIELD = re.compile(r"\b([A-Z]+)=(\S*)")
EXECVE_ARG = re.compile(r"^a(\d+)(?:\[(\d+)\])?$")

# How long an audit event waits for its remaining records before it is handled.
EVENT_SETTLE_SECONDS = 2.0
HEALTH_INTERVAL_SECONDS = 60.0


def load_config(path=CONFIG_PATH):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def utc_stamp(epoch=None):
    moment = datetime.fromtimestamp(epoch if epoch is not None else time.time(), timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def clean(text, limit=300):
    """Make text the agent controls safe to put on one log line."""
    out = []
    for char in str(text):
        code = ord(char)
        if char == "\\":
            out.append("\\\\")
        elif 32 <= code < 127:
            out.append(char)
        else:
            out.extend("\\x%02x" % byte for byte in char.encode("utf-8", "replace"))
    joined = "".join(out)
    if len(joined) > limit:
        joined = joined[:limit] + "...(cut)"
    return joined


# --- Notification log --------------------------------------------------------


class NotifyLog:
    """Append-only log, rotated by size at write time, with repeats counted."""

    def __init__(self, path, max_bytes, keep, window):
        self.path = path
        self.max_bytes = max_bytes
        self.keep = keep
        self.window = window
        # key -> [first written at, repeats since]
        self.recent = OrderedDict()

    def _rotate(self):
        oldest = "%s.%d.gz" % (self.path, self.keep)
        if os.path.exists(oldest):
            os.remove(oldest)
        for index in range(self.keep - 1, 0, -1):
            source = "%s.%d.gz" % (self.path, index)
            if os.path.exists(source):
                os.replace(source, "%s.%d.gz" % (self.path, index + 1))
        if self.keep > 0:
            with open(self.path, "rb") as source, gzip.open(self.path + ".1.gz", "wb") as target:
                while True:
                    chunk = source.read(1 << 16)
                    if not chunk:
                        break
                    target.write(chunk)
            os.chmod(self.path + ".1.gz", 0o640)
        with open(self.path, "w", encoding="utf-8"):
            pass

    def write(self, level, kind, detail, epoch=None):
        line = "%s %s %s %s\n" % (utc_stamp(epoch), level, kind, detail)
        data = line.encode("utf-8")
        try:
            size = os.path.getsize(self.path)
        except OSError:
            size = 0
        if size > 0 and size + len(data) > self.max_bytes:
            self._rotate()
        descriptor = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o640)
        try:
            os.write(descriptor, data)
        finally:
            os.close(descriptor)

    def notify(self, level, kind, detail, now=None):
        now = time.time() if now is None else now
        key = (level, kind, detail)
        entry = self.recent.get(key)
        if entry is not None and now - entry[0] < self.window:
            entry[1] += 1
            return
        if entry is not None:
            self._close(key, entry)
        self.recent[key] = [now, 0]
        self.write(level, kind, detail, now)
        if len(self.recent) > 2000:
            self.flush(force=True)

    def _close(self, key, entry):
        if entry[1] > 0:
            level, kind, detail = key
            self.write(level, kind, "%s (repeated %d more times in %ds)" % (detail, entry[1], self.window))

    def flush(self, now=None, force=False):
        now = time.time() if now is None else now
        for key in list(self.recent):
            entry = self.recent[key]
            if force or now - entry[0] >= self.window:
                self._close(key, entry)
                del self.recent[key]


# --- Audit records -----------------------------------------------------------


def audit_value(raw):
    """Decode one audit field: quoted, hex-encoded when untrusted, or plain."""
    if raw.startswith('"') and raw.endswith('"') and len(raw) >= 2:
        return raw[1:-1]
    if raw in ("(null)", "?"):
        return ""
    if HEX_VALUE.match(raw):
        try:
            return bytes.fromhex(raw).decode("utf-8", "replace")
        except ValueError:
            return raw
    return raw


def parse_audit_line(line):
    """Return (type, epoch seconds, event id, raw fields) or None."""
    # auditd's enriched format appends translated fields after this separator.
    line = line.rstrip("\n").split("\x1d", 1)[0]
    match = AUDIT_LINE.match(line)
    if not match:
        return None
    record_type, seconds, event_id, body = match.groups()
    return record_type, int(seconds), int(event_id), dict(AUDIT_FIELD.findall(body))


class AuditEvent:
    def __init__(self, epoch, event_id):
        self.epoch = epoch
        self.event_id = event_id
        self.records = []
        self.touched = time.monotonic()

    def add(self, record_type, fields):
        self.records.append((record_type, fields))
        self.touched = time.monotonic()

    def first(self, record_type):
        for kind, fields in self.records:
            if kind == record_type:
                return fields
        return None

    def key(self):
        syscall = self.first("SYSCALL")
        return audit_value(syscall.get("key", "")) if syscall else ""

    def uid(self):
        syscall = self.first("SYSCALL")
        return syscall.get("uid", "") if syscall else ""

    def succeeded(self):
        syscall = self.first("SYSCALL")
        return bool(syscall) and syscall.get("success", "") == "yes"

    def exe(self):
        syscall = self.first("SYSCALL")
        return audit_value(syscall.get("exe", "")) if syscall else ""

    def comm(self):
        syscall = self.first("SYSCALL")
        return audit_value(syscall.get("comm", "")) if syscall else ""

    def argv(self):
        execve = self.first("EXECVE")
        if not execve:
            return []
        parts = {}
        for name, raw in execve.items():
            match = EXECVE_ARG.match(name)
            if match:
                index = int(match.group(1))
                piece = int(match.group(2) or 0)
                parts.setdefault(index, {})[piece] = audit_value(raw)
        return ["".join(parts[i][p] for p in sorted(parts[i])) for i in sorted(parts)]

    def paths(self):
        cwd_record = self.first("CWD")
        cwd = audit_value(cwd_record.get("cwd", "")) if cwd_record else ""
        found = []
        for kind, fields in self.records:
            if kind != "PATH":
                continue
            name = audit_value(fields.get("name", ""))
            if not name:
                continue
            if not name.startswith("/") and cwd:
                name = os.path.normpath(os.path.join(cwd, name))
            found.append(name)
        return found


class AuditAssembler:
    """Group audit records into events; hand complete ones to a callback."""

    def __init__(self, handler):
        self.handler = handler
        self.pending = OrderedDict()

    def feed(self, line):
        parsed = parse_audit_line(line)
        if parsed is None:
            return
        record_type, epoch, event_id, fields = parsed
        if record_type == "EOE":
            event = self.pending.pop(event_id, None)
            if event is not None:
                self.handler(event)
            return
        event = self.pending.get(event_id)
        if event is None:
            event = self.pending[event_id] = AuditEvent(epoch, event_id)
        event.add(record_type, fields)

    def settle(self, force=False):
        now = time.monotonic()
        for event_id in list(self.pending):
            event = self.pending[event_id]
            if force or now - event.touched >= EVENT_SETTLE_SECONDS:
                del self.pending[event_id]
                self.handler(event)


def under(path, roots):
    return any(path == root or path.startswith(root.rstrip("/") + "/") for root in roots)


class Classifier:
    """Turn events into notifications, according to the configuration."""

    def __init__(self, config):
        self.uid = str(config["uid"])
        self.exec_key = config["exec_key"]
        self.denied_key = config["denied_key"]
        self.privilege = set(config["privilege_commands"])
        self.protected = list(config["protected_paths"])
        self.private = [ipaddress.ip_network(net) for net in config["blocked_networks"]]
        self.tailnet = ipaddress.ip_network(config["tailnet_cidr"])
        self.slice = "user-%s.slice" % self.uid
        self.manager = "user@%s.service" % self.uid

    def audit(self, event):
        """Return (level, kind, detail) or None for an audit event."""
        if event.uid() != self.uid:
            return None
        key = event.key()
        if key == self.exec_key:
            argv = event.argv()
            exe = event.exe()
            names = {os.path.basename(exe)}
            if argv:
                names.add(os.path.basename(argv[0]))
            if names & self.privilege:
                return ("WARN", "privilege", clean(" ".join(argv) if argv else exe))
        elif key == self.denied_key:
            for path in event.paths():
                if under(path, self.protected):
                    return ("WARN", "access-denied", "%s (by %s)" % (clean(path), clean(event.comm(), 40)))
        return None

    def journal(self, entry):
        """Return (level, kind, detail) or None for a journal entry."""
        message = entry.get("MESSAGE", "")
        if isinstance(message, list):
            message = bytes(message).decode("utf-8", "replace")
        if not isinstance(message, str):
            return None
        transport = entry.get("_TRANSPORT", "")
        comm = entry.get("_COMM", "")

        if transport == "kernel":
            if "ser5-agent-drop: " in message:
                fields = dict(KERNEL_FIELD.findall(message))
                destination = fields.get("DST", "?")
                return (
                    "WARN",
                    "net-refused",
                    "dst=%s proto=%s dpt=%s out=%s (%s)"
                    % (
                        clean(destination, 60),
                        clean(fields.get("PROTO", "?"), 12),
                        clean(fields.get("DPT", "-"), 8),
                        clean(fields.get("OUT", "?"), 20),
                        self.reason(destination),
                    ),
                )
            if "oom-kill:" in message and self.slice in message:
                task = re.search(r"\btask=([^,\s]+)", message)
                return ("ERROR", "resource", "out-of-memory kill, task=%s" % clean(task.group(1) if task else "?", 40))
            if "fork rejected by pids controller" in message and self.slice in message:
                return ("ERROR", "resource", "task limit reached")
            return None

        if comm == "polkitd":
            match = re.search(r"ser5-agent-deny action=(\S+)", message)
            if match:
                return ("WARN", "polkit-refused", "action=%s" % clean(match.group(1), 120))
            return None

        if self.slice in message or self.manager in message:
            lowered = message.lower()
            if "oom" in lowered or "memory pressure" in lowered:
                return ("ERROR", "resource", clean(message, 200))
        return None

    def reason(self, destination):
        try:
            address = ipaddress.ip_address(destination)
        except ValueError:
            return "outside the tunnel"
        if address.version == 4 and address in self.tailnet:
            return "tailnet"
        if any(address.version == net.version and address in net for net in self.private):
            return "private network"
        return "outside the tunnel"


# --- Following the sources ---------------------------------------------------


class Tail:
    """Follow a file that is rotated by rename."""

    def __init__(self, path, from_start=False):
        self.path = path
        self.handle = None
        self.buffer = ""
        self._open(from_start)

    def _open(self, from_start):
        try:
            self.handle = open(self.path, encoding="utf-8", errors="replace")
        except OSError:
            self.handle = None
            return
        if not from_start:
            self.handle.seek(0, os.SEEK_END)

    def lines(self):
        if self.handle is None:
            self._open(True)
            if self.handle is None:
                return
        while True:
            chunk = self.handle.read(1 << 16)
            if not chunk:
                break
            self.buffer += chunk
            while "\n" in self.buffer:
                line, self.buffer = self.buffer.split("\n", 1)
                yield line
        try:
            current = os.stat(self.path)
            mine = os.fstat(self.handle.fileno())
            rotated = current.st_ino != mine.st_ino or current.st_size < self.handle.tell()
        except OSError:
            rotated = False
        if rotated:
            self.handle.close()
            self.buffer = ""
            self._open(True)


def start_journal():
    return subprocess.Popen(
        [
            "journalctl", "--follow", "--lines=0", "--output=json", "--no-pager",
            "--output-fields=MESSAGE,_TRANSPORT,_COMM,_PID",
            "_TRANSPORT=kernel", "+", "_PID=1", "+", "_COMM=systemd-oomd", "+", "_COMM=polkitd",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )


class Health:
    """Check that the audit side is still recording."""

    def __init__(self, config, log):
        self.keys = [config["exec_key"], config["denied_key"]]
        self.log = log
        self.lost = None

    def check(self):
        try:
            rules = subprocess.run(["auditctl", "-l"], capture_output=True, text=True, timeout=10)
            status = subprocess.run(["auditctl", "-s"], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as error:
            self.log.notify("ERROR", "monitor", "cannot query the audit system: %s" % clean(error, 120))
            return
        if rules.returncode != 0 or status.returncode != 0:
            self.log.notify("ERROR", "monitor", "auditctl failed: %s" % clean((rules.stderr + status.stderr).strip(), 160))
            return
        missing = [key for key in self.keys if key not in rules.stdout]
        if missing:
            self.log.notify("ERROR", "monitor", "audit rules missing: %s" % ", ".join(missing))
        fields = dict(line.split(None, 1) for line in status.stdout.splitlines() if " " in line.strip())
        if fields.get("enabled", "1").strip() == "0":
            self.log.notify("ERROR", "monitor", "kernel auditing is switched off")
        try:
            lost = int(fields.get("lost", "0").strip())
        except ValueError:
            return
        if self.lost is not None and lost > self.lost:
            self.log.notify("WARN", "monitor", "audit records lost: %d more" % (lost - self.lost))
        self.lost = lost


def run(config):
    log = NotifyLog(
        config["notify_log"], int(config["notify_max_bytes"]), int(config["notify_keep"]), int(config["dedupe_seconds"])
    )
    classifier = Classifier(config)
    health = Health(config, log)

    def on_audit_event(event):
        verdict = classifier.audit(event)
        if verdict:
            log.notify(*verdict)

    assembler = AuditAssembler(on_audit_event)
    audit = Tail(AUDIT_LOG)
    journal = start_journal()
    journal_buffer = b""
    stopping = []

    signal.signal(signal.SIGTERM, lambda *_: stopping.append(True))
    signal.signal(signal.SIGINT, lambda *_: stopping.append(True))

    log.write("INFO", "monitor", "started")
    next_health = 0.0

    while not stopping:
        readable = []
        if journal is not None and journal.stdout is not None:
            try:
                readable, _, _ = select.select([journal.stdout], [], [], 0.5)
            except InterruptedError:
                readable = []
        else:
            time.sleep(0.5)

        if readable:
            chunk = os.read(journal.stdout.fileno(), 1 << 16)
            if chunk:
                journal_buffer += chunk
                while b"\n" in journal_buffer:
                    raw, journal_buffer = journal_buffer.split(b"\n", 1)
                    try:
                        entry = json.loads(raw)
                    except ValueError:
                        continue
                    verdict = classifier.journal(entry)
                    if verdict:
                        log.notify(*verdict)

        if journal is not None and journal.poll() is not None:
            log.notify("WARN", "monitor", "journal follower stopped; starting it again")
            time.sleep(2)
            journal = start_journal()
            journal_buffer = b""

        for line in audit.lines():
            assembler.feed(line)
        assembler.settle()
        log.flush()

        now = time.monotonic()
        if now >= next_health:
            health.check()
            next_health = now + HEALTH_INTERVAL_SECONDS

    assembler.settle(force=True)
    log.flush(force=True)
    log.write("INFO", "monitor", "stopped")
    if journal is not None:
        journal.terminate()
    return 0


# --- Report ------------------------------------------------------------------


def read_text_files(paths):
    for path in paths:
        try:
            opener = gzip.open if path.endswith(".gz") else open
            with opener(path, "rt", encoding="utf-8", errors="replace") as handle:
                yield from handle
        except OSError:
            continue


def rotation_order(base):
    """Rotated files, oldest first, then the live file."""

    def number(path):
        match = re.search(r"\.(\d+)(?:\.gz)?$", path)
        return int(match.group(1)) if match else 0

    rotated = sorted((p for p in glob.glob(base + ".*") if number(p) > 0), key=number, reverse=True)
    return rotated + [base]


def read_cgroup(slice_name, name):
    try:
        with open("/sys/fs/cgroup/user.slice/%s/%s" % (slice_name, name), encoding="ascii") as handle:
            return handle.read().strip()
    except OSError:
        return ""


def megabytes(text):
    try:
        return "%.0f MB" % (int(text) / 1048576)
    except ValueError:
        return "unknown"


def directory_size(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def print_top(title, counter, limit=15):
    print("\n== %s ==" % title)
    if not counter:
        print("none")
        return
    for item, count in counter.most_common(limit):
        print("%7d  %s" % (count, item))
    if len(counter) > limit:
        print("         ... and %d more" % (len(counter) - limit))


def report(config, hours):
    since = time.time() - hours * 3600
    since_stamp = utc_stamp(since)
    classifier = Classifier(config)
    slice_name = classifier.slice

    print("Agent report for the last %g hours (since %s)" % (hours, since_stamp))

    print("\n== Notifications ==")
    shown = 0
    for line in read_text_files(rotation_order(config["notify_log"])):
        if line[:20] >= since_stamp:
            sys.stdout.write(line)
            shown += 1
    if shown == 0:
        print("none")

    programs = Counter()
    denied = Counter()
    totals = Counter()

    def on_event(event):
        if event.epoch < since or event.uid() != classifier.uid:
            return
        key = event.key()
        if key == classifier.exec_key:
            # A failed attempt is mostly the search along PATH, and is
            # recorded under the name of the program that made it.
            if not event.succeeded():
                return
            totals["programs started"] += 1
            programs[clean(event.exe() or "?", 120)] += 1
        elif key == classifier.denied_key:
            totals["refused file accesses"] += 1
            for path in event.paths()[:1]:
                denied[clean(path, 120)] += 1

    assembler = AuditAssembler(on_event)
    for line in read_text_files(rotation_order(AUDIT_LOG)):
        assembler.feed(line)
    assembler.settle(force=True)

    print_top("Programs started (%d in total)" % totals["programs started"], programs)
    print_top("Refused file accesses (%d in total)" % totals["refused file accesses"], denied)

    destinations = Counter()
    refused = Counter()
    try:
        kernel = subprocess.run(
            ["journalctl", "--dmesg", "--since", "@%d" % int(since), "--output=cat", "--no-pager",
             "--grep", "ser5-agent-(conn|drop): "],
            capture_output=True, text=True, timeout=120,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        kernel = ""
    for line in kernel.splitlines():
        fields = dict(KERNEL_FIELD.findall(line))
        target = "%s %s/%s" % (fields.get("DST", "?"), fields.get("PROTO", "?"), fields.get("DPT", "-"))
        if "ser5-agent-drop: " in line:
            refused["%s (%s)" % (target, classifier.reason(fields.get("DST", "")))] += 1
        elif "ser5-agent-conn: " in line:
            destinations[target] += 1
    print_top("Destinations of new connections (logging is rate limited)", destinations)
    print_top("Refused destinations", refused)

    print("\n== Resources of %s ==" % slice_name)
    print("memory now:   %s" % megabytes(read_cgroup(slice_name, "memory.current")))
    print("memory peak:  %s" % megabytes(read_cgroup(slice_name, "memory.peak")))
    events = dict(line.split() for line in read_cgroup(slice_name, "memory.events").splitlines() if len(line.split()) == 2)
    print("out-of-memory kills since boot: %s" % events.get("oom_kill", "unknown"))
    cpu = dict(line.split() for line in read_cgroup(slice_name, "cpu.stat").splitlines() if len(line.split()) == 2)
    if "usage_usec" in cpu:
        print("CPU time since boot: %.0f s" % (int(cpu["usage_usec"]) / 1e6))
    print("tasks now:    %s" % (read_cgroup(slice_name, "pids.current") or "unknown"))
    try:
        accounting = subprocess.run(
            ["systemctl", "show", slice_name, "--property=IPIngressBytes", "--property=IPEgressBytes"],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        for line in accounting.splitlines():
            name, _, value = line.partition("=")
            print("%s: %s" % (name, megabytes(value) if value.isdigit() else value))
    except (OSError, subprocess.SubprocessError):
        pass

    print("\n== Size of the records ==")
    notify_dir = os.path.dirname(config["notify_log"])
    print("%s: %s" % (notify_dir, megabytes(str(directory_size(notify_dir)))))
    print("/var/log/audit: %s" % megabytes(str(directory_size("/var/log/audit"))))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=CONFIG_PATH)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run")
    report_parser = commands.add_parser("report")
    report_parser.add_argument("--hours", type=float, default=24.0)
    mark_parser = commands.add_parser("mark")
    mark_parser.add_argument("text")
    note_parser = commands.add_parser("note")
    note_parser.add_argument("level", choices=["INFO", "WARN", "ERROR"])
    note_parser.add_argument("kind")
    note_parser.add_argument("text")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    if args.command == "run":
        return run(config)
    if args.command == "report":
        return report(config, args.hours)
    log = NotifyLog(config["notify_log"], int(config["notify_max_bytes"]), int(config["notify_keep"]), 0)
    if args.command == "note":
        log.write(args.level, clean(args.kind, 30).replace(" ", "-"), clean(args.text, 200))
    else:
        log.write("INFO", "probe", clean(args.text, 120))
    return 0


if __name__ == "__main__":
    sys.exit(main())
