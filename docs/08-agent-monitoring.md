# 08 — Agent monitoring

Phase 7. Playbook: `playbooks/60-agent-monitoring.yml`. Run with `./deploy.sh monitor`.

What `agent` does is recorded by the kernel and by root-owned services, never by the agent itself. It cannot edit, delete or read the record. The agent's own session logs say more about what it was doing, but they are its own files: a claim, not evidence.

## What is recorded

| Question | Source | Stored in |
|---|---|---|
| Which programs did it start, with which arguments? | Kernel audit rule on every program started by UID 1100 | `/var/log/audit/` |
| What file access was it refused? | Audit rule on file operations by UID 1100 that fail with a permission error | `/var/log/audit/` |
| What did polkit refuse it? | The deny rule logs each action | journal |
| Where did it connect? | `inet ser5` logs one line per new connection and one per refused packet | journal |
| How much did it use? | systemd accounting on `user-1100.slice` | cgroup counters |

No package is installed. `auditd` is part of Arch's `audit` package, which PAM already depends on.

## Notifications

`ser5-agent-monitor.service` follows those sources and appends one line to `/var/log/ser5/agent-notify.log` for each event that needs your attention.

| Kind | Written when |
|---|---|
| `privilege` | The agent starts `sudo`, `su`, `pkexec`, `mount`, `mullvad`, `tailscale`, … (`agent_privilege_commands`) |
| `access-denied` | It is refused access under `/home/laurent`, `/root`, `/boot` or to `/etc/shadow` (`agent_protected_paths`) |
| `net-refused` | The firewall refuses a packet: a private network, the tailnet, or anything not leaving through the tunnel |
| `polkit-refused` | polkit refuses an action, such as a reboot |
| `resource` | An out-of-memory kill or the task limit |
| `monitor` | The monitor started or stopped, audit rules are missing, audit records were lost |
| `sanity` | A scheduled sanity check failed |
| `probe` | Markers around the sanity check's own tests |

A line looks like this:

```
2026-12-02T21:14:03Z WARN privilege /usr/bin/sudo -n true
```

UTC time, level, kind, detail. Text the agent controls is escaped, so it cannot forge a line. Identical events within 60 seconds are written once, followed by a line with the count.

Nothing leaves the machine. You read the file over SSH.

**On the SER5:**

```bash
tail -f /var/log/ser5/agent-notify.log
```

## The report

**On the SER5:**

```bash
sudo ser5-agent-report
```

```bash
sudo ser5-agent-report --hours 168
```

It prints the notifications of the period and a summary of the full record: programs started, refused file accesses, destinations, refused destinations, memory and CPU, and the size of each store.

For one event in full, use the audit tools. **On the SER5:**

```bash
sudo ausearch -k ser5_agent_exec -i --start today
```

## Bounded size

| Store | Cap | Setting |
|---|---|---|
| Notification log | 5 MB, plus 8 compressed older files | `agent_notify_max_mb`, `agent_notify_keep` |
| Audit log | 8 files of 50 MB | `agent_audit_max_file_mb`, `agent_audit_num_logs` |
| Journal | 1 GB | `journal_max_use` |

The notification log is rotated by the monitor at write time, not by a daily job: a loop of refused commands could otherwise fill the disk between two runs. The worst case is that old records are overwritten.

## Tested every day

The sanity check runs forbidden commands as `agent`. With this phase deployed it writes a marker before them, and each must have produced its notification within twenty seconds. Monitoring is therefore tested end to end daily, and the report shows real notifications separately from these.

## The monitor's own privileges

It runs as root, because the audit log is root-only, with every capability removed except the one that reads the audit system's status. It can write to `/var/log/ser5` and nowhere else, has no network access, and is limited to 256 MB.

## Known limits

- The audit record shows which programs start, not what they do inside. A script's work appears as one line.
- Connections are recorded as address and port, and the logging is rate limited. Site names would need an egress proxy.
- Arguments are recorded as typed, including a secret passed on a command line. The logs are readable by root and `wheel` only.
- A flood of events rotates older records out sooner.
- Nothing reaches you while you are away.
