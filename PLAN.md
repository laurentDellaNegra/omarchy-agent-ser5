# Plan — Hardened Omarchy on a SER5 with a Restricted `agent` User

Status: decisions D1–D7 settled on 2026-11-15, D8 on 2026-12-02 (§3). D2 changed on 2026-12-04: the disk is no longer encrypted, so the SER5 is installed again (Phase 0). Phases 1 to 7 were written against Omarchy 4.5.0 and moved to 4.6.0 on 2026-12-04, when it reached the stable channel during the reinstall (audit §4b). The preflight dry run of 2026-11-22 passed, but on the encrypted install; it is run again after the reinstall. Nothing else has run on the SER5 yet, so the five validations in §7 are still open. Each one is now a step in its playbook that stops the run with a clear message if it fails. Evidence for every Omarchy claim is in [docs/00-security-audit.md](docs/00-security-audit.md). The reference setup is the Debian repository at `../openclaw-ser5`.

## 1. Outcome

A new Beelink SER5 running Omarchy 4.6.0 that matches the Debian server's posture and goes further on agent containment:

- `laurent` administers it from the Omarchy desktop at the machine, and over key-only SSH on port `2222` from the LAN or the tailnet. Never from the internet.
- `agent` (the old `service`) runs the AI workloads and can drive a browser and graphical applications on a virtual display of its own, with no session on the physical screen. It has no sudo, no password, no SSH, no privileged groups, no route to the LAN or the tailnet, no way out except the VPN tunnel, bounded CPU and memory, and no working setuid binaries.
- All outbound traffic uses Mullvad with lockdown on. Tailscale stays reachable through that lockdown, and stays reachable across reboots, reconnects and daemon restarts (§4.4).
- What `agent` does is recorded from outside its reach: the programs it starts, where it connects, what it is refused, what it consumes. Anything that needs your attention lands in one rotated log file on the box (§4.7).
- One command reports whether every control still holds, and it runs again after each Omarchy update.

## 2. Can the Debian setup be reproduced on Omarchy?

Yes. Omarchy 4.5.0 starts closer to the target than a fresh Debian does: firewall on, SSH closed, owner outside the `docker` group, narrow sudoers rules. What needs care is the opposite direction — defaults that suit a personal laptop and not this box.

| Debian repo | On Omarchy | Status |
|---|---|---|
| UFW default-deny | Already the default, with `ufw-docker` | Same; remove the LocalSend rules, scope SSH to the LAN subnet |
| SSH: port 2222, key-only, `AllowUsers`, forwarding limited to dashboards | A drop-in sorted ahead of Omarchy's; service is `sshd`, no socket unit | Same |
| Two-pass port transition with host-key verification | Unchanged procedure | Same |
| fail2ban | OpenSSH's built-in `PerSourcePenalties` plus `ufw limit` | Replaced; one less daemon. Can be kept if you prefer |
| unattended-upgrades | No safe equivalent on a rolling release | Replaced by a weekly report (`checkupdates`, `arch-audit`) and a manual, snapshot-backed `omarchy update` |
| Swapfile | zram is the default | Dropped |
| `machinectl` | Part of systemd on Arch | Same |
| Restricted user `service`, terminal only | `agent`, with a virtual display and the confinement in §4.2–4.3 | Extended |
| Tailscale package | `tailscale` 1.104 from Arch `extra`, configured by this repo | Same; Omarchy's own installer is not used (audit F10) |
| Mullvad with lockdown | `mullvad-vpn-daemon` 2026.5 from Arch `extra`, CLI and daemon only; present on Omarchy's stable mirror | Same; no AUR |
| `tailscaled` outside the tunnel via `mullvad-exclude` | A fixed nftables rule keyed on Tailscale's own packet mark | Changed; this is the stability fix, §4.4 |
| nftables bridge for tailnet SSH | Same idea, narrowed, plus a guard chain | Same, tightened |
| IPv6 disabled in the VPN phase | sysctl drop-in; loopback left enabled | Same, plus `ipv6.method disabled` in each NetworkManager profile, which otherwise turns IPv6 back on |
| `ser5-sanity-check` | Ported; one profile covering everything deployed, plus drift checks | Extended |
| Ansible from the laptop, prompted secrets | Unchanged model; Python is already on the target | Same |
| Hermes, Herdr | Not set up. Claude Code is what `agent` runs first (D5) | Deferred |

## 3. Decisions

### Settled

| | Decision | Your answer | Effect on the plan |
|---|---|---|---|
| D1 | Which machine | A brand new SER5 | It replaces the Debian server, which is retired. No data is migrated. The machine's own host name is `omarchy-ser5`; on the tailnet it takes over the name `ser5` in Phase 5, so the existing `ssh ser5` entry on the Macs keeps working |
| D2 | Disk encryption | Off, since 2026-12-04. It was on before | The SER5 starts by itself after a remote reboot or a power cut, with nothing typed at its keyboard. In exchange, whoever takes the machine or its drive can read and change everything on it; §4.8 lists what that exposes and what to do then. Encryption is chosen in the installer, so the SER5 is installed again (Phase 0) |
| D3 | Desktop | You keep the Omarchy desktop. `agent` needs to control a browser and applications | `agent` gets a virtual display, not a desktop on the monitor (§4.3) |
| D4 | VPN layout | As today, and the connection drops must be solved | §4.4 |
| D5 | What `agent` runs | Claude Code, driven through Remote Control. An autonomous agent may follow, in an account of its own | Phase 8 |
| D6 | How a desktop for `agent` would be opened | Not needed: virtual display | `agent` has no password, no login, and the login screen is untouched |
| D7 | VPN engine | Keep the Mullvad app | Fixed firewall marks for Tailscale (§4.4). Kernel WireGuard with a kill switch written here is the fallback if the Phase 5 acceptance test fails |
| D8 | How the agent's activity reaches you | Notifications go to a log file on the box, rotated so it cannot overflow | Nothing is sent off the box: no notification service and no token to store. You read the file over SSH (§4.7, Phase 7) |

### Other defaults

| Topic | Default |
|---|---|
| Tooling | Ansible from the Mac, one `deploy.sh <phase>` entry point, `--check` wherever it is meaningful |
| Names | `laurent`, `agent` (fixed UID 1100), host `omarchy-ser5`, SSH `2222` |
| Root account | Password locked; `su` limited to `wheel` |
| Docker | `docker.socket` disabled; nothing here needs a root daemon |
| Disabled services | `avahi-daemon`, `cups`, `cups-browsed`, `bluetooth` |
| Sleep | Suspend and hibernation disabled for the whole machine |
| Tailscale operator | Unset; Tailscale changes need sudo, and the bar panel is not installed |
| Git | `git init` when implementation starts; no commits or pushes unless you ask |

## 4. Target design

### 4.1 Accounts

| Account | Purpose | Login | Privilege |
|---|---|---|---|
| `laurent` | Administration | Password at the login screen; SSH key on 2222 | `wheel`, sudo with password; never passwordless; runs no agents |
| `agent` | AI workloads, with a virtual display | None. Its services start at boot; you enter a terminal with `ser5-agent-shell` | None |
| `root` | — | Locked | — |

Without disk encryption, Omarchy logs the owner in automatically on the first boot only and removes that setting itself at the second boot (audit F4). From 4.6.0 the login screen is greetd, and the setting is an `[initial_session]` section of `/etc/greetd/config.toml`. Phase 2 removes it in any case, for SDDM and greetd alike, and the sanity check fails if it ever returns: with no disk passphrase, the login screen is all that stands between the power button and your desktop.

### 4.2 Agent confinement

Four layers. Each is a variable, so one that breaks a real workload can be relaxed on its own and the sanity check will say so.

**Identity.** Fixed UID, own group only, password locked, home `0700`, absent from `AllowUsers`, lingering enabled so its services run with nobody logged in. The home gets a minimal skeleton, not Omarchy's desktop one, and Omarchy's per-user setup is not run for it.

**No path to privilege.**

- No sudoers entry. Omarchy's passwordless rules are all `%wheel`.
- polkit rule `00-ser5-agent-deny.rules`: every action requested by `agent` is refused. So `agent` cannot reboot or power off, change network settings, mount USB drives or install packages. This also removes `pkexec` as a way to guess or lock out your password (audit F5).
- `pam_wheel` on `su`.
- `NoNewPrivileges=yes` on `user@1100.service`. Setuid and file-capability binaries stop working for everything the agent runs: `su`, `sudo`, `pkexec`, `mount`, `mullvad-exclude`, and any future setuid bug.

**Isolation from the rest of the machine,** on the same unit: `PrivateTmp`, `ProtectProc=invisible` (cannot see other users' processes or command lines), `ProtectKernelModules`, `InaccessiblePaths=/home/laurent /root /boot`, `LimitCORE=0`. `ProtectClock` was in an earlier draft and is left out: it restricts device access as a side effect, which would cut the virtual display off from the GPU, and an unprivileged user cannot set the clock anyway. `RestrictSUIDSGID` and `ProtectKernelLogs` were set until Phase 8 and are left out, because Claude Code's own sandbox, built on bubblewrap, could not start with them. systemd implements the first by refusing the `openat2` system call, which bubblewrap 0.13 needs; a setuid file the agent creates gives it nothing, because of `NoNewPrivileges` and because the account is in no group but its own. The second hides `/proc/kmsg` under a mount, and the kernel then refuses a new `/proc` inside a user namespace; the kernel log stays closed to the agent through `kernel.dmesg_restrict=1` (Phase 2).

**Network and resources,** on `user-1100.slice`, so they apply however a process was started:

- `IPAddressDeny=` the private ranges, link-local, and the tailnet range `100.64.0.0/10`. The agent cannot reach the router, other LAN devices, or your Macs over Tailscale.
- An nftables rule: packets from UID 1100 may leave only on `lo` or the Mullvad interface. This holds even if Mullvad is disconnected or its lockdown is switched off.
- `MemoryMax`, `CPUQuota`, `TasksMax`.

Mullvad's control socket is restricted to `wheel` (audit M1), so the agent cannot read the account number or turn the VPN off.

Known limits:

- Loopback is shared. A service you run on `127.0.0.1` without authentication is reachable by `agent`. The sanity check lists loopback listeners with their owners.
- `NoNewPrivileges` rules out rootless Podman and AppImages for `agent`. If a workload needs one, that switch is relaxed.
- The agent still talks to the whole internet. Destination allow-listing would need an egress proxy and is not in this plan.
- A kernel exploit defeats all of it. User namespaces stay enabled because browser and agent sandboxes need them.

**Tooling.** In 4.5.0 Omarchy's mise configuration applied system-wide, so any account got the agent CLIs on first use, self-updating every four hours (audit F8). From 4.6.0 the agent CLIs are pacman packages, installed for every user when chosen from Install > AI, and the system-wide mise list is empty; the sanity check warns when one of them is installed. A policy file in the agent's mise configuration disables every tool in that list. Phase 8 installs Claude Code from Omarchy's package instead: the program belongs to root, and its version changes only with a system update. A policy file in your own configuration disables the self-updating ones. Omarchy's own agent skill, which teaches agents to use `sudo` and `pkexec`, is never linked for `agent`, because its per-user setup is not run (audit F17).

### 4.3 The agent's display

The agent has to control a browser and graphical applications. That needs something to draw on, but not a desktop on the monitor. `agent` gets a virtual display: a compositor running with no screen attached.

**What runs.** A service of the `agent` user, `ser5-agent-display.service`, starts the compositor at boot with one virtual screen. Applications the agent launches open there. The agent reads the screen through screenshots and drives it with synthetic clicks and keystrokes. A browser that is only automated, never looked at, can also run headless with no display at all.

**Inside the sandbox.** The compositor and everything on it are units of the agent's systemd manager, so all of §4.2 applies to them.

**No session on the machine.** The virtual display is not a login. It uses no virtual terminal and receives none of the devices a session on the real screen gets: keyboard, mouse, audio, camera, USB. There is nothing to lock, `agent` needs no password, and Omarchy's login screen is left as it is. Your own desktop is unaffected.

**Watching and taking over.** Optional, and switched on here: a VNC server inside the agent's session, bound to loopback, reached from your Mac through an SSH port forward. It carries your mouse and keyboard as well as the picture, so you can step in when the agent is stuck on a CAPTCHA or a sign-in. Anything typed there is readable by the agent, so only accounts made for it are signed in there. `PermitOpen` gains that one port. A loopback port is open to every local user; the only ones are you and `agent`.

**Which compositor.** One setting, `agent_display_backend`, decided by validation V4 and, later, by the agent software you choose:

1. `hyprland`: Hyprland in headless mode, because it is already installed. V4 failed on 2026-12-04: Hyprland 0.56 has no headless-only mode, and its headless backend needs the DRM backend, which needs a session on the physical seat (docs/03-agent-display.md).
2. `xvfb` (used): a virtual X server. This is what most computer-use tooling expects.

A minimal Wayland compositor built for headless use was the third candidate; it is not implemented, since the two above cover both kinds of tooling.

**New packages.** `xorg-server-xvfb` for the `xvfb` backend and `x11vnc` for watching and taking over, both switched on in `vars.yml`. `wayvnc` would replace `x11vnc` with the `hyprland` backend.

**Rendering.** Through the GPU's render node, which any local user may open, so `agent` joins no device group. `agent_display_software_rendering` switches to CPU rendering.

**Not included.** The Omarchy desktop for `agent`: bar, menus, theme. If you later want the agent's screen on the monitor itself, a real session on its own virtual terminal can be added; it brings back the questions of a password and a lock screen.

### 4.4 Network, and why Tailscale was dropping

```
                     internet
                        │
        ┌───────────────┴────────────────┐
        │ Mullvad tunnel (all traffic)   │   tailscaled underlay
        │ lockdown on, LAN allowed       │   (marked, outside tunnel)
        └───────────────┬────────────────┘            │
                        │                             │
   LAN ── 2222/tcp ──▶ box ◀── 2222/tcp ── tailscale0 ◀── your Macs
                        │
        agent (UID 1100): lo and tunnel only; no LAN, no tailnet
```

- **Inbound:** TCP 2222 from the LAN subnet and from `tailscale0`. Nothing else. No router port forwarding.
- **Outbound:** Mullvad, auto-connect and lockdown on, LAN sharing allowed so LAN SSH survives, DNS through `systemd-resolved`, asked through the tunnel (Quad9 since 2026-12-12; Mullvad's own resolver before, §8).
- **Tailscale:** tagged node, `--accept-dns=false`, `--accept-routes=false`, Tailscale SSH off, no operator. The tailnet policy grants your devices TCP 2222 on the tag and grants the tag nothing.

**Causes of the drops.** Read from the Mullvad 2026.5 source; not yet confirmed on the Debian box.

1. *Start order.* `mullvad-exclude` does nothing, without an error, when the Mullvad daemon has not yet prepared its exclusion group. Since 2026.5 `tailscaled` always starts first, so after a reboot it runs unexcluded. This is the finding from your other session.
2. *Rule order.* Mullvad adds its routing rules without a fixed priority, and re-adds them on reconnect. The kernel places a rule added that way ahead of the existing ones. Whichever of Mullvad and Tailscale connected last therefore decides whether Tailscale's own traffic is sent into the tunnel or to the network card, and that flips over time. Combined with cause 1, the node is reachable or not depending on the last restart.
3. *My first draft of this plan* matched `tailscaled` by its systemd cgroup. That identifier changes each time the service restarts, so the rule would have gone stale. Dropped.

**The fix.** Nothing in it depends on which daemon starts first.

- `tailscaled` already tags every packet it sends with its own mark (`0x80000`), and only root can set that mark. One nftables rule matches the mark and applies the two marks Mullvad documents for manual split tunnelling. The first makes the kill switch accept the packet. The second makes it skip Mullvad's routing table wherever that table's rule sits.
- The rules are constants in a table this repo owns. A oneshot unit loads it before the network starts. It has no ordering on Mullvad or Tailscale.
- `mullvad-exclude` is not used and the `tailscaled` unit is not modified.
- Mullvad keeps its accept rule for that mark in every state, including "blocked". Tailnet SSH therefore keeps working when the Mullvad tunnel itself is down, which is when you most need it.

**What else keeps the box reachable.**

- Sleep is disabled, and the plan assumes wired Ethernet. The preflight of 2026-11-22 found the SER5 on Wi-Fi with no cable connected; everything here works on Wi-Fi, but the sanity check warns about it, because a wireless link is the likeliest remaining cause of a drop.
- A tagged Tailscale node has no key expiry. An untagged one drops off the tailnet after 180 days.
- `ser5-net-watchdog`, a timer that runs every two minutes. It checks that our table is loaded, that Mullvad's table still accepts the mark, and that `tailscaled` is connected. It reloads the table if it is missing, restarts `tailscaled` after several failed checks in a row, and logs each action. The sanity check reports how often it had to act; the target is never. Since 2026-12-12 it also looks up a few names and logs the ones that stop resolving while the tunnel is up.

**What it still depends on.** Mullvad's firewall accepting its own split-tunnel mark. That mark is in Mullvad's public guide, which makes it a steadier interface than the wrapper. If it changes, the watchdog and the sanity check say so, and the D7 fallback is the way out: a Mullvad WireGuard configuration on the kernel driver, routing rules with explicit priorities, and a kill switch in our own table. That costs automatic relay failover, key rotation and the `mullvad` CLI, so it is the fallback and not the default.

### 4.5 Firewall layers

| Layer | Owner | Role |
|---|---|---|
| UFW | Omarchy | Default-deny inbound; the only service rule is `limit 2222/tcp` from the LAN subnet |
| `inet mullvad` | Mullvad daemon | Kill switch |
| Tailscale's chains | `tailscaled` | Its own traffic; accepts everything on `tailscale0` |
| `inet ser5` | This repo, one oneshot unit | See below |

`inet ser5` has four jobs:

1. **Guard:** on `tailscale0`, accept established traffic, TCP 2222 and ping; drop the rest. A drop is final whatever other chains accept, so this is what limits tailnet access (audit M2).
2. **Bridge in:** mark tailnet SSH so Mullvad's input policy accepts it.
3. **Bridge out:** mark replies to the tailnet, and `tailscaled`'s underlay traffic by its packet mark.
4. **Agent egress:** UID 1100 leaves on `lo` or the tunnel only.

`nftables.service` is never enabled: it would load Arch's sample ruleset on top of these layers and flush the whole ruleset when stopped.

### 4.6 Updates and drift

Omarchy changes the system on every update: package scriptlets overwrite a few `/etc` files, migrations run with sudo (audit F16).

- Every control is a separate file Omarchy does not ship: `00-ser5-*.conf`, `99-zz-ser5-*.conf`, `ser5-*.service`.
- `ser5-sanity-check` tests behaviour, not just file presence: it runs probes as `agent` (sudo, `pkexec`, reading `/home/laurent`, reaching the gateway, the public IP it exits from).
- It runs daily from a timer, three minutes after every start, and five minutes after every pacman transaction from a pacman hook, which covers `omarchy update`. Omarchy's own `post-update` hook is not used: it runs as the admin without root, and not at all when pacman is run directly.
- Updates are manual: `omarchy update`, from your desktop or over SSH. Omarchy snapshots first; the Limine menu boots the previous snapshot if an update goes wrong. The reboot after an update needs nobody at the SER5.
- The setup is checked against one release, 4.6.0 (`expected_omarchy_version` in `vars.yml`). Preflight fails on any other. After an update to a later release the sanity check warns until that value is raised; that is the moment to read the release notes against the audit.
- A weekly timer logs pending updates and `arch-audit` results. Nothing is applied automatically.

### 4.7 Agent monitoring

Everything here is collected by the kernel or by root-owned services, never by `agent` itself, so the agent cannot edit, delete or read the record. Its own session logs remain the richest account of what it was doing, but they are its own files: a claim, not evidence.

**What is recorded.**

| Question | Source | Stored in |
|---|---|---|
| Which programs did it start, and with which arguments? | A kernel audit rule on every program started by UID 1100 | `/var/log/audit/` |
| What was it refused? | An audit rule on file access by UID 1100 that fails with a permission error; polkit's refusals | `/var/log/audit/`, journal |
| Where did it connect? | Log statements on the agent rules in `inet ser5`: one line per new connection, one per dropped packet | journal |
| How much did it use? | systemd accounting on `user-1100.slice`: CPU, memory, bytes in and out, out-of-memory kills | journal |

`auditd` comes from Arch's `audit` package. Whether Omarchy already installs it, and whether its kernel has auditing switched on, is validation V5. The monitoring playbook installs nothing: if the package is missing it stops and names it.

**Notifications.** `ser5-agent-monitor.service`, a sandboxed system service, follows those sources and appends one line to `/var/log/ser5/agent-notify.log` for each event that needs your attention:

- a privilege attempt: `sudo`, `su`, `pkexec`, `mount`, `mullvad`, `mullvad-exclude`; the list is a variable;
- a refused access to `/home/laurent`, `/root` or `/boot`;
- a dropped packet: the LAN, the tailnet, or anything not leaving on `lo` or the tunnel;
- a resource limit reached: an out-of-memory kill, the task limit;
- the monitor's own state: started, stopped, audit rules missing, audit records lost;
- a failed sanity check.

Each line carries a UTC timestamp, a level, the kind of event and its detail. Text the agent controls (paths, arguments) is escaped, so it cannot forge a line. Identical events inside a short window are written once with a count.

Nothing leaves the box (D8). You read the file over SSH, or run `ser5-agent-report`, which prints the notifications for a period with a summary of the full record: programs run, destinations, refusals, peak memory and CPU. `/var/log/ser5/` is `root:wheel`, mode `0750`: you read it without sudo, `agent` cannot.

**Bounded size.** Every store has a cap, so the worst case is that old records are overwritten, never that the disk fills.

| Store | Cap |
|---|---|
| Notification log | Rotated by the monitor itself at write time, when the file passes `agent_notify_max_mb`; `agent_notify_keep` older files are kept, compressed. No new package |
| Audit log | `auditd`'s own size rotation (`max_log_file`, `num_logs`) |
| Journal | `SystemMaxUse` in a journald drop-in; the firewall's log statements are rate-limited |

The notification log rotates on size at write time and not from a daily job, because a loop of refused commands could otherwise fill the disk between two runs. The sanity check asserts the three caps and prints the current sizes.

**Tested every day.** The sanity check already runs forbidden probes as `agent` (§4.6). It writes a marker line before and after them, and each probe must have produced its notification in between. Monitoring is therefore tested end to end daily, and probe lines cannot be mistaken for real ones.

Known limits:

- The audit record shows which programs start, not what they do inside. A script's file reads and an interpreter's work appear as one line.
- Connections are recorded as address and port. Site names and content would need an egress proxy (§9).
- Arguments are recorded as typed, including a secret passed on a command line. The logs are readable by root and `wheel` only.
- A flood of events rotates older records out sooner. Counting repeats and rate limits reduce this; the cap on disk use takes priority over completeness.
- Nothing reaches you while you are away. Notifications wait in the file until you read it.

### 4.8 Physical access, without disk encryption

With the disk unencrypted (D2), physical access to the SER5 is full access. Someone who takes the drive, or starts the machine from other media, can read and change anything on it, and nothing in this repository prevents that.

**What is on the drive in clear, and what to do if the machine is stolen:**

| On the drive | What it gives | What to do |
|---|---|---|
| Tailscale node key | The identity `ser5` on the tailnet | Remove the machine in the Tailscale admin console. Until then the key reaches nothing: the tailnet policy grants `tag:ser5` no access to any device |
| Mullvad account number and device key | Use of the VPN account | Remove the device on mullvad.net. The number itself stays valid; open a new account if that matters |
| SSH host keys | Passing for the SER5 towards the Mac | Remove `ser5` from the Mac's `known_hosts`. A reinstall makes new keys |
| `laurent`'s password hash | Guessing the password offline | It is long, random and used nowhere else. Change it wherever it was reused |
| The Wi-Fi password, while the SER5 is on Wi-Fi | Joining the home network | Change it on the router. On a cable nothing is stored |
| Everything in `/home/agent`, from Phase 8 on | Provider keys, browser sessions | Revoke them. Phase 8 gives `agent` only credentials that can be revoked one by one, and keeps the list |
| Logs | A record of what the agent did | Nothing |

The SSH key that opens the SER5 is not on it: it stays in Proton Pass on the Mac.

**What still stands in the way.** The firmware administrator password and the disabled USB boot stop someone who only has a few minutes at the machine; they do not stop someone who removes the drive. The login screen protects a running or freshly started machine: automatic login is removed, the screen locks when idle, and sleep is off.

**What it buys.** The SER5 comes back by itself after a reboot or a power cut, so it can be updated and restarted from anywhere, and the first line of the Phase 5 acceptance test runs without anyone at the keyboard.

**Before the drive leaves your hands** (sale, return, disposal), erase it with the drive's own secure-erase function. Omarchy's _Reset Computer_ deletes files on an unencrypted drive; it does not erase them.

## 5. Repository layout

Kept close to the Debian repo so it reads the same way.

```
README.md  INSTALL.md  PLAN.md
ansible.cfg  inventory.yml  requirements.yml  vars.yml
deploy.sh                      # ./deploy.sh <preflight|core|agent|vpn|tailscale|verify|monitor> [--check]
playbooks/
  00-preflight.yml             # read-only: assert platform, write baseline report
  10-system-hardening.yml      # ssh, ufw, services, sleep, sysctl, root, su, update policy
  20-agent-user.yml            # account, polkit, slice, user-manager sandbox, helper commands, mise policy
  25-agent-display.yml         # virtual display unit, optional VNC viewing
  30-vpn.yml                   # mullvad, inet ser5 and the unit that loads it
  40-remote-access.yml         # tailscale, watchdog
  50-sanity-check.yml          # render, run; with verify: daily timer and pacman hook
  60-agent-monitoring.yml      # audit rules, monitor service, log caps, report command
templates/                     # sshd drop-in, ser5.nft, units, polkit rule, sysctl, sanity script, agent commands, audit rules
files/ser5-agent-monitor.py    # the monitor and the report
docs/
  00-security-audit.md
  01-system-hardening.md … 07-sanity-checks.md, 08-agent-monitoring.md
tests/lint.sh                  # shell and Ansible syntax, monitor tests; shellcheck, yamllint, ansible-lint when installed
tests/test_agent_monitor.py    # audit parsing, notifications, rotation
reports/                       # preflight output, git-ignored
```

## 6. Phases

Each phase ends with a check you can run. Deployment commands run on the Mac; [INSTALL.md](INSTALL.md) labels every command with where it is typed. Keep a keyboard and screen on the box throughout; you have a desktop there anyway.

### Phase 0 — Install Omarchy (you, at the SER5; the ISO check is done on the Mac)

1. Firmware: admin password; Secure Boot off (Omarchy requires it); power on after AC loss.
2. Download the ISO and its `.sig`; verify against key `40DFB630FF42BCFFB047046CF0134EE680CAC571`.
3. Install Omarchy from the 4.5.0 ISO and update it to 4.6.0: user `laurent`, host `omarchy-ser5`, a long random password, full disk, encryption off (`Ctrl + C` at the disk formatting confirmation).
4. First boot, wired network: `omarchy update`, reboot, then `omarchy-setup-security-sshd --key="…"`. Print the host-key fingerprint.
5. Firmware again: disable USB boot.

**Done when** key-based `ssh laurent@<LAN-IP>` works on port 22 and the fingerprint matches the console.

### Phase 1 — Scaffold and preflight

1. Repository skeleton, `vars.yml`, `deploy.sh`, lint script.
2. `preflight`: asserts Omarchy 4.6.0, x86_64, stable channel, and a disk that is not encrypted; collects the audit's §6 checklist into `reports/`; creates a named Snapper snapshot.

**Done when** preflight passes and its report matches the audit. Any mismatch updates this plan before anything is changed.

### Phase 2 — Core hardening

Two runs, as on Debian: first through port 22, then through 2222 after you have verified the new port.

1. SSH drop-in `00-ser5-hardening.conf`; authorized keys reduced to the listed ones.
2. UFW: add `limit 2222/tcp` from the LAN subnet; second run removes port 22 and the LocalSend rules.
3. Lock root; `pam_wheel` on `su`.
4. Disable the services in §3; disable sleep.
5. sysctl drop-in (audit F15).
6. Update-report timer.

**Done when** SSH answers only on 2222 for `laurent`, `sudo passwd -S root` shows locked, your desktop login still works, and the sanity check's core section passes after a reboot.

### Phase 3 — The `agent` user and its display

Starts with validations V1 and V4 (§7).

1. Account, minimal home, lingering.
2. polkit rule.
3. Slice limits and `IPAddressDeny`.
4. User-manager sandbox drop-in.
5. `ser5-agent-shell`, the admin's terminal way in.
6. `ser5-agent-display.service`; optional VNC viewing and its `PermitOpen` port.
7. mise policy for `agent` and for `laurent`.

**Done when** the virtual display is up after a reboot with nobody logged in, a browser started as `agent` opens on it and a screenshot shows the page, your desktop is unaffected, and these probes, run as `agent`, all fail: `sudo -n true`, `pkexec true`, `su laurent`, `ls /home/laurent`, `ps -u laurent`, `systemctl reboot`, a connection to the LAN gateway. A normal `curl https://…` succeeds.

### Phase 4 — Mullvad

Starts with validation V2. No `--check` mode, as before.

1. IPv6 sysctl, and IPv6 off in every NetworkManager profile.
2. `inet ser5` and its unit, loaded before the network. It carries the agent egress rule and, ahead of Phase 5, the tailnet rules.
3. Install `mullvad-vpn-daemon`; socket group drop-in; restrict `mullvad-exclude`.
4. Log in, allow LAN, set the DNS servers; connect; verify LAN SSH; then auto-connect and lockdown.

**Done when** LAN SSH still works, the public IP is Mullvad's for both users, `mullvad status` fails when run as `agent`, and all of it survives a reboot.

### Phase 5 — Tailscale through lockdown

Starts with validation V3.

1. Take over the tailnet name: you remove the old Debian node in the Tailscale admin console, so `ser5` is free.
2. Install Tailscale and log in with a tagged auth key as `ser5`; set preferences. The table from Phase 4 is what lets it through lockdown.
3. On each Mac, replace the trusted host key for `ser5` with the new machine's, after comparing the fingerprint with the one on its screen.
4. Watchdog timer.
5. The tailnet policy snippet, in `docs/05-remote-access.md`.

**Done when** the acceptance test passes. It is run from a Mac that is off the LAN (phone hotspot), with `ip rule` recorded at each step so that both rule orders from §4.4 are seen at least once:

| # | Action on the box | Must hold |
|---|---|---|
| 1 | Five reboots in a row, started over SSH, with nobody at the SER5 | Tailnet SSH on 2222 answers within three minutes each time |
| 2 | `mullvad reconnect`, five times | SSH session opened before stays up or reconnects at once |
| 3 | Restart `mullvad-daemon`, then `tailscaled`; then the other order | Same |
| 4 | `mullvad disconnect` with lockdown on | Tailnet SSH still works; the box itself has no internet |
| 5 | Unplug Ethernet for one minute | Recovers alone |
| 6 | Probe any other port on the tailnet address | Dropped |
| 7 | As `agent`, reach a tailnet address | Refused |
| 8 | Leave it for 24 hours | Watchdog log shows no repair |
| 9 | `omarchy update` and reboot | Line 1 again |
| 10 | Pull the power cable, wait ten seconds, plug it back | The SER5 starts by itself; line 1 again |

One check on the Mac side: if your Mac runs the Mullvad app, connect it and confirm the tailnet still works from there. A drop there would be the Mac's kill switch and not this box.

### Phase 6 — Verification and routine

1. Daily timer and the pacman hook for the sanity check, which already covers every deployed phase.
2. `INSTALL.md` and `docs/01`–`07`, with recovery: snapshot rollback, LAN and console recovery under lockdown.

**Done when** the check is green after an update and a reboot, and a deliberately broken control (for example, adding `agent` to `wheel`) turns it red.

### Phase 7 — Agent monitoring

Starts with validation V5. Needs the account from Phase 3 and `inet ser5` from Phase 4. It comes before any workload, so the first thing `agent` ever runs is already recorded.

1. Audit rules for UID 1100; `auditd`'s size limits.
2. Log statements on the agent rules in `inet ser5`, rate-limited. They are in the table from Phase 4 on.
3. Accounting on `user-1100.slice`, on from Phase 3; the journald size cap.
4. `ser5-agent-monitor.service`, `/var/log/ser5/`, and the write-time rotation.
5. `ser5-agent-report`.
6. A monitoring section in the sanity check: sources active, caps in place, probe lines present.
7. `docs/08-agent-monitoring.md`.

**Done when** each of `sudo -n true`, `ls /home/laurent` and a connection to the LAN gateway, run as `agent`, writes one notification line within a minute; a normal `curl https://…` writes none but shows in `ser5-agent-report`; a loop of 10,000 refused commands leaves `/var/log/ser5/` under its cap; and stopping the monitor turns the sanity check red.

### Phase 8 — Claude Code

`agent` runs Claude Code, and you drive it from the Claude app or claude.ai/code through Remote Control (D5). Needs Phases 3, 4 and 7.

1. The `claude-code` package from Omarchy's repository, with `bubblewrap` and `socat` for Claude Code's own sandbox.
2. `/etc/claude-code/managed-settings.json`: no self-update, no usage statistics, a question before each action, no mode that allows everything. `agent` cannot edit it.
3. `ser5-claude-remote.service`, a unit of the agent's systemd manager, started at boot and restarted when it stops. It is skipped until `agent` is logged in to claude.ai, which is done by hand.
4. Playwright MCP at a pinned version, installed from npm by root where `agent` cannot write, driving the machine's Chromium on the virtual display, with a profile of its own. `/etc/claude-code/managed-mcp.json` makes it the only MCP server Claude Code uses.
5. A "Claude Code" section in the sanity check: package, settings, a bubblewrap sandbox that starts, the MCP list, the browser, login, service.
6. `/etc/claude-code/CLAUDE.md`: the rules every session starts with (commit and push only when asked, pull requests, no secret on a command line).
7. `gh` and the agent's Git identity. The GitHub token is a fine-grained one, for selected repositories, entered by hand.
8. `docs/09-claude-code.md`, with the list of credentials `agent` holds.

Remote Control makes outbound connections only, so nothing listens and the firewall is unchanged. It makes the claude.ai account a way into the `agent` account, and into that account only.

Two settings left the agent's sandbox for this phase, `RestrictSUIDSGID` and `ProtectKernelLogs`: bubblewrap cannot start with either (§4.2).

The Claude extension for Chrome is left out: it needs a claude.ai web session in the agent's browser profile, which opens the whole account, and Playwright MCP covers the need (docs/09-claude-code.md). An autonomous agent would get a second restricted account, so that it cannot read Claude Code's login.

**Done when** `ser5` shows in the Claude app after a restart of the machine with nobody logged in, a session there runs `id` as `agent` and opens a page in the browser on the virtual display, and the sanity check shows no failure.

## 7. On-box validations

Five points in this design rest on behaviour I could read about but not run. Each phase begins by testing its own on the SER5; you run the command in the terminal and I read the result. Each has a fallback, so none blocks the plan.

| | Question | Primary | Fallback |
|---|---|---|---|
| V1 | Does `user@1100.service` start with the sandbox options, and can the admin get an interactive shell inside it? | Drop-in as in §4.2; shell through the user manager | Drop the option that fails, one at a time; shell as a transient system unit in the agent's slice |
| V2 | On Omarchy's kernel and systemd, does Mullvad 2026.5 connect, lock down, keep LAN SSH, and honour the socket group? | As in Phase 4 | Report upstream; without a restricted socket, Phase 4 does not ship |
| V3 | Does `tailscaled` mark all its traffic, and do the fixed marks carry it through lockdown in both rule orders? | §4.4 | Add our own routing rules with explicit priorities; then the D7 fallback |
| V4 | Does Hyprland run headless as a service of `agent`, inside the sandbox, with working screenshots, synthetic input and a browser? | §4.3, option 1 | Options 2 and 3 in §4.3 |
| V5 | Is auditing on in Omarchy's kernel, is `auditd` installed, and does a rule on UID 1100 record what the agent's boot-started services run? | §4.7 | Read audit records through journald's audit socket, without `auditd`; if the kernel has auditing off, switch it on at boot, which I will ask about first |

## 8. Risks

| Risk | Mitigation |
|---|---|
| Lockout during the SSH port move or when lockdown engages | Two-pass transition; LAN-sharing asserted before lockdown; you have the console; snapshot before each phase |
| An Omarchy update reverts or conflicts with a control | Separate drop-ins; behaviour-based sanity check after every update |
| Mullvad changes its firewall marks or split-tunnel internals | No use of `mullvad-exclude`; watchdog and sanity check assert the accept rule; the D7 fallback |
| Tailscale changes its packet mark | Unchanged for years; V3 and the watchdog would show it |
| The resolver on the Mullvad relay fails while the tunnel works (seen on 2026-12-12) | DNS servers independent of the relay, `mullvad_dns_servers`; the watchdog logs every name that stops resolving and the sanity check reports it |
| A sandbox option breaks the virtual display or an agent tool | Per-option variables; V1; Phase 3 probes include a browser and a real agent CLI |
| The agent software chosen later expects a different kind of display | The display is one unit behind one variable; §4.3 lists the alternatives |
| Monitoring logs fill the disk, by accident or because the agent loops on a refused command | Every store is size-capped; the notification log rotates at write time; repeats are counted, not repeated; the sanity check asserts the caps |
| Audit logging slows an exec-heavy workload, such as a build | The rules match UID 1100 only; V5 measures it; the rules are variables and can be narrowed |
| The SER5 or its drive is stolen, or someone has time alone with it | Accepted with D2. §4.8 lists what is exposed and what to revoke. The firmware password and the disabled USB boot slow a casual attempt only |
| Partial upgrades through Ansible | Packages are installed with `pacman -S --needed` and never `-Sy`; upgrades happen only through `omarchy update` |
| Omarchy moves fast (4.0 shipped in August 2026, 4.5.0 in November; 4.6.0 reached stable on 2026-12-04) | Preflight asserts release 4.6.0 and fails on any other. The sanity check warns once an update has moved the machine to a later one |

## 9. Not in this plan

- Destination allow-listing for the agent's internet access, and a record of the site names it contacts. Both need an egress proxy.
- Notifications sent off the box (push, chat, email). D8 keeps them in a log file; a sender could be added later as a separate service.
- An Omarchy desktop for `agent`, or a session for it on the physical screen.
- Backups.
- A VM rehearsal harness. Omarchy's unattended install would make one possible; the SER5 with snapshots is the test target for now.
- Changes to the Debian server. The causes in §4.4 and audit findings M1–M3 apply to it; the fix there belongs to that repository.
