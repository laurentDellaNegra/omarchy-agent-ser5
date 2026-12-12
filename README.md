# omarchy-agent-ser5

Ansible setup for a Beelink SER5 running Omarchy 4.6.0 as a hardened host for AI agents.

- `laurent` administers the machine from its desktop and over key-only SSH.
- `agent` runs the workloads with no privileges, a confined network path and a virtual display.
- All outbound traffic goes through Mullvad with lockdown on; Tailscale gives remote SSH through it.
- The disk is not encrypted, so the SER5 restarts by itself after a reboot or a power cut. Whoever takes the machine can read it; [PLAN.md](PLAN.md) section 4.8 covers that.

## Status

| Phase | What | State |
|---|---|---|
| 0 | Install Omarchy | Manual, see [INSTALL.md](INSTALL.md) |
| 1 | Preflight | Written. The dry run of 2026-11-22 passed on the encrypted install; run it again after the reinstall |
| 2 | Core hardening | Written; not yet run on the machine |
| 3 | `agent` user and virtual display | Written; not yet run on the machine |
| 4 | Mullvad | Written; not yet run on the machine |
| 5 | Tailscale through lockdown | Written; not yet run on the machine |
| 6 | Sanity check and routine | Written; not yet run on the machine |
| 7 | Agent monitoring | Written; not yet run on the machine |
| 8 | Claude Code for `agent`, with Remote Control | Written |

Phases 3 to 7 were written before any of them could be tried on the machine. Where the design rests on behaviour that could only be read about (PLAN.md, section 7), the playbook tests it on the spot and stops with a clear message.

## Documents

- [PLAN.md](PLAN.md) — design, decisions, phases, risks.
- [docs/00-security-audit.md](docs/00-security-audit.md) — security audit of Omarchy 4.5.0 as an agent host, with the changes of 4.6.0.
- [INSTALL.md](INSTALL.md) — the steps to run, in order.
- [docs/01](docs/01-system-hardening.md) to [docs/09](docs/09-claude-code.md) — one guide per area: core hardening, the `agent` user, its display, Mullvad and the firewall, Tailscale, operations and recovery, the sanity check, agent monitoring, Claude Code.

## Layout

```
deploy.sh                      ./deploy.sh <phase> [--check]
vars.yml                       settings shared by every phase
inventory.yml  ansible.cfg
playbooks/
  00-preflight.yml             read-only checks, report, baseline snapshot
  10-system-hardening.yml      SSH, firewall, root, services, sleep, sysctl, update report
  20-agent-user.yml            the restricted user, its sandbox and limits
  25-agent-display.yml         its virtual display
  30-vpn.yml                   Mullvad with lockdown, the firewall table inet ser5
  40-remote-access.yml         Tailscale through lockdown, watchdog
  50-sanity-check.yml          installs, runs and schedules ser5-sanity-check
  60-agent-monitoring.yml      audit rules, notification log, report
  70-claude-code.yml           Claude Code for the agent, with Remote Control
  vars/preflight-probes.yml    the commands preflight runs
  tasks/preflight-evaluate.yml checks and report
templates/                     files rendered by the playbooks
files/                         files copied as they are
tests/lint.sh                  static checks, no target needed
tests/test_agent_monitor.py    tests of the monitor, no target needed
reports/                       preflight and sanity reports; local only, not committed
```

## Where commands run

Every deployment command (`./deploy.sh`, `tests/lint.sh`) runs on the Mac, inside this folder. Commands typed on the SER5 itself are labelled as such in [INSTALL.md](INSTALL.md).

## Requirements on the Mac

- Ansible (`ansible-playbook`) with the `community.general` collection (`ansible-galaxy collection install -r requirements.yml` if it is missing).
- Proton Pass unlocked, with its SSH agent enabled. The deployment offers only the key selected in `inventory.yml`; the same public key must be authorized for `laurent` on the target.
- Optional, used by `tests/lint.sh` when present: `shellcheck`, `yamllint`, `ansible-lint`.
