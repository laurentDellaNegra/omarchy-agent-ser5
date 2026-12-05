#!/usr/bin/env python3
"""Tests for files/ser5-agent-monitor.py that need no target machine.

Run with: python3 tests/test_agent_monitor.py
"""

import gzip
import importlib.util
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location(
    "agent_monitor", os.path.join(HERE, "..", "files", "ser5-agent-monitor.py")
)
monitor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(monitor)

CONFIG = {
    "uid": 1100,
    "exec_key": "ser5_agent_exec",
    "denied_key": "ser5_agent_denied",
    "privilege_commands": ["sudo", "su", "pkexec", "mount", "mullvad"],
    "protected_paths": ["/home/laurent", "/root", "/boot", "/etc/shadow"],
    "blocked_networks": ["10.0.0.0/8", "100.64.0.0/10", "192.168.0.0/16", "fc00::/7"],
    "tailnet_cidr": "100.64.0.0/10",
}

SUDO = [
    'type=SYSCALL msg=audit(1796250000.101:501): arch=c000003e syscall=59 success=yes exit=0 a0=55d0 a1=55d1 a2=55d2 a3=8 items=2 ppid=4000 pid=4001 auid=1100 uid=1100 gid=1100 euid=1100 tty=pts1 ses=3 comm="sudo" exe="/usr/bin/sudo" key="ser5_agent_exec"',
    'type=EXECVE msg=audit(1796250000.101:501): argc=3 a0="sudo" a1="-n" a2="true"',
    'type=CWD msg=audit(1796250000.101:501): cwd="/home/agent"',
    'type=PATH msg=audit(1796250000.101:501): item=0 name="/usr/bin/sudo" inode=1 nametype=NORMAL',
    "type=PROCTITLE msg=audit(1796250000.101:501): proctitle=7375646F002D6E0074727565",
    "type=EOE msg=audit(1796250000.101:501): ",
]
# "ls -la /tmp/a b": the argument with a space is hex-encoded by the kernel.
LS = [
    'type=SYSCALL msg=audit(1796250001.000:502): arch=c000003e syscall=59 success=yes exit=0 uid=1100 comm="ls" exe="/usr/bin/ls" key="ser5_agent_exec"',
    'type=EXECVE msg=audit(1796250001.000:502): argc=3 a0="ls" a1="-la" a2=2F746D702F612062',
    "type=EOE msg=audit(1796250001.000:502): ",
]
DENIED = [
    'type=SYSCALL msg=audit(1796250002.000:503): arch=c000003e syscall=257 success=no exit=-13 uid=1100 comm="ls" exe="/usr/bin/ls" key="ser5_agent_denied"',
    'type=CWD msg=audit(1796250002.000:503): cwd="/home/agent"',
    'type=PATH msg=audit(1796250002.000:503): item=0 name="/home/laurent" inode=2 nametype=NORMAL',
    "type=EOE msg=audit(1796250002.000:503): ",
]
DENIED_ELSEWHERE = [
    'type=SYSCALL msg=audit(1796250003.000:504): arch=c000003e syscall=257 success=no exit=-13 uid=1100 comm="cat" exe="/usr/bin/cat" key="ser5_agent_denied"',
    'type=CWD msg=audit(1796250003.000:504): cwd="/home/agent"',
    'type=PATH msg=audit(1796250003.000:504): item=0 name="/var/lib/something" nametype=NORMAL',
    "type=EOE msg=audit(1796250003.000:504): ",
]
OTHER_USER = [line.replace("uid=1100", "uid=1000").replace(":501)", ":505)") for line in SUDO]


def verdicts(lines):
    classifier = monitor.Classifier(CONFIG)
    seen = []
    assembler = monitor.AuditAssembler(lambda event: seen.append(classifier.audit(event)))
    for line in lines:
        assembler.feed(line)
    assembler.settle(force=True)
    return seen


class AuditTests(unittest.TestCase):
    def test_privilege_command_is_reported_with_arguments(self):
        self.assertEqual(verdicts(SUDO), [("WARN", "privilege", "sudo -n true")])

    def test_ordinary_command_is_not_reported(self):
        self.assertEqual(verdicts(LS), [None])

    def test_hex_encoded_argument_is_decoded(self):
        events = []
        assembler = monitor.AuditAssembler(events.append)
        for line in LS:
            assembler.feed(line)
        self.assertEqual(events[0].argv(), ["ls", "-la", "/tmp/a b"])

    def test_refused_access_to_protected_path(self):
        self.assertEqual(verdicts(DENIED), [("WARN", "access-denied", "/home/laurent (by ls)")])

    def test_refused_access_elsewhere_is_not_reported(self):
        self.assertEqual(verdicts(DENIED_ELSEWHERE), [None])

    def test_other_users_are_ignored(self):
        self.assertEqual(verdicts(OTHER_USER), [None])

    def test_interleaved_events_are_kept_apart(self):
        mixed = [SUDO[0], DENIED[0], SUDO[1], DENIED[1], DENIED[2], DENIED[3]] + SUDO[2:]
        self.assertEqual(
            verdicts(mixed),
            [("WARN", "access-denied", "/home/laurent (by ls)"), ("WARN", "privilege", "sudo -n true")],
        )

    def test_enriched_format_suffix_is_ignored(self):
        line = SUDO[0] + "\x1dARCH=x86_64 SYSCALL=execve UID=\"agent\""
        self.assertEqual(verdicts([line] + SUDO[1:]), [("WARN", "privilege", "sudo -n true")])

    def test_forged_line_in_an_argument_stays_on_one_line(self):
        forged = "x\n2026-01-01T00:00:00Z ERROR fake".encode().hex().upper()
        lines = [SUDO[0], 'type=EXECVE msg=audit(1796250000.101:501): argc=2 a0="sudo" a1=%s' % forged, SUDO[-1]]
        (verdict,) = verdicts(lines)
        self.assertNotIn("\n", verdict[2])
        self.assertIn("\\x0a", verdict[2])


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.classifier = monitor.Classifier(CONFIG)

    def kernel(self, message):
        return self.classifier.journal({"_TRANSPORT": "kernel", "MESSAGE": message})

    def test_refused_lan_destination(self):
        verdict = self.kernel("ser5-agent-drop: IN= OUT=wlp3s0 SRC=192.168.1.107 DST=192.168.1.1 LEN=60 PROTO=TCP SPT=40000 DPT=80 UID=1100")
        self.assertEqual(verdict, ("WARN", "net-refused", "dst=192.168.1.1 proto=TCP dpt=80 out=wlp3s0 (private network)"))

    def test_refused_tailnet_destination(self):
        verdict = self.kernel("ser5-agent-drop: IN= OUT=tailscale0 SRC=100.80.1.1 DST=100.90.2.2 PROTO=ICMP")
        self.assertEqual(verdict[2], "dst=100.90.2.2 proto=ICMP dpt=- out=tailscale0 (tailnet)")

    def test_refused_outside_the_tunnel(self):
        verdict = self.kernel("ser5-agent-drop: IN= OUT=wlp3s0 SRC=192.168.1.107 DST=1.1.1.1 PROTO=UDP SPT=5 DPT=53")
        self.assertTrue(verdict[2].endswith("(outside the tunnel)"))

    def test_new_connections_are_not_notifications(self):
        self.assertIsNone(self.kernel("ser5-agent-conn: IN= OUT=wg0-mullvad SRC=10.64.0.2 DST=1.1.1.1 PROTO=TCP DPT=443"))

    def test_out_of_memory_kill(self):
        verdict = self.kernel("oom-kill:constraint=CONSTRAINT_MEMCG,oom_memcg=/user.slice/user-1100.slice,task_memcg=/user.slice/user-1100.slice/user@1100.service/app.slice,task=chrome,pid=9,uid=1100")
        self.assertEqual(verdict, ("ERROR", "resource", "out-of-memory kill, task=chrome"))

    def test_task_limit(self):
        verdict = self.kernel("cgroup: fork rejected by pids controller in /user.slice/user-1100.slice/user@1100.service/app.slice")
        self.assertEqual(verdict, ("ERROR", "resource", "task limit reached"))

    def test_polkit_refusal(self):
        verdict = self.classifier.journal({"_COMM": "polkitd", "MESSAGE": "<no filename>:9: ser5-agent-deny action=org.freedesktop.login1.reboot"})
        self.assertEqual(verdict, ("WARN", "polkit-refused", "action=org.freedesktop.login1.reboot"))

    def test_unrelated_kernel_line(self):
        self.assertIsNone(self.kernel("usb 1-1: new high-speed USB device"))


class NotifyLogTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.directory.name, "agent-notify.log")

    def tearDown(self):
        self.directory.cleanup()

    def read(self):
        with open(self.path, encoding="utf-8") as handle:
            return handle.read().splitlines()

    def test_repeats_are_counted_not_repeated(self):
        log = monitor.NotifyLog(self.path, 1 << 20, 3, 60)
        for offset in range(50):
            log.notify("WARN", "privilege", "sudo -n true", now=1000.0 + offset)
        log.notify("WARN", "privilege", "pkexec true", now=1010.0)
        self.assertEqual(len(self.read()), 2)
        log.flush(now=1100.0)
        lines = self.read()
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[2].endswith("sudo -n true (repeated 49 more times in 60s)"))

    def test_same_event_after_the_window_is_written_again(self):
        log = monitor.NotifyLog(self.path, 1 << 20, 3, 60)
        log.notify("WARN", "privilege", "sudo", now=1000.0)
        log.notify("WARN", "privilege", "sudo", now=1061.0)
        self.assertEqual(len(self.read()), 2)

    def test_size_stays_bounded(self):
        max_bytes, keep = 4096, 2
        log = monitor.NotifyLog(self.path, max_bytes, keep, 0)
        for index in range(5000):
            log.write("WARN", "privilege", "command number %d with some padding to fill the file" % index)
        self.assertLessEqual(os.path.getsize(self.path), max_bytes)
        names = sorted(os.listdir(self.directory.name))
        self.assertEqual(names, ["agent-notify.log", "agent-notify.log.1.gz", "agent-notify.log.2.gz"])
        with gzip.open(self.path + ".1.gz", "rt") as handle:
            self.assertIn("command number", handle.read())

    def test_line_format(self):
        log = monitor.NotifyLog(self.path, 1 << 20, 3, 60)
        log.write("INFO", "monitor", "started", epoch=0)
        self.assertEqual(self.read(), ["1970-01-01T00:00:00Z INFO monitor started"])


class TailTests(unittest.TestCase):
    def test_follows_across_rotation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "audit.log")
            with open(path, "w") as handle:
                handle.write("old\n")
            tail = monitor.Tail(path)
            self.assertEqual(list(tail.lines()), [])
            with open(path, "a") as handle:
                handle.write("one\n")
            self.assertEqual(list(tail.lines()), ["one"])
            os.rename(path, path + ".1")
            with open(path, "w") as handle:
                handle.write("two\n")
            self.assertEqual(list(tail.lines()), [])
            self.assertEqual(list(tail.lines()), ["two"])


if __name__ == "__main__":
    unittest.main()
