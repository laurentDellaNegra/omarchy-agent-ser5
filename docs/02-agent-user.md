# 02 — The `agent` user

Phase 3, first half. Playbook: `playbooks/20-agent-user.yml`. Run with `./deploy.sh agent`.

`agent` runs the AI workloads. It is confined in four layers; each can be relaxed on its own in `vars.yml`, and the sanity check then says so.

## The account

| Property | Value |
|---|---|
| UID and GID | 1100, fixed: firewall and systemd rules refer to the number |
| Groups | Its own only |
| Password | None, locked |
| SSH | Not in `AllowUsers` |
| Home | `/home/agent`, mode `0700`, with two files from a minimal skeleton, not Omarchy's desktop configuration |
| Lingering | On: its services start at boot with nobody logged in |

## No path to privilege

- **No sudo.** No sudoers entry; Omarchy's passwordless rules are all for `wheel`.
- **polkit refuses everything.** `/etc/polkit-1/rules.d/00-ser5-agent-deny.rules` answers "no" to every action `agent` requests: reboot, network changes, mounting drives, package installs. `pkexec` never reaches a prompt for your password.
- **`su` is for `wheel` only** (Phase 2).
- **`NoNewPrivileges`.** No setuid or file-capability program works for anything the agent runs: `sudo`, `su`, `pkexec`, `mount`, `mullvad-exclude`, and any future setuid bug.

## Isolation

Set on `user@1100.service`, the agent's systemd manager, so every unit it starts inherits them. File: `/etc/systemd/system/user@1100.service.d/10-ser5-sandbox.conf`.

| Setting | Effect |
|---|---|
| `PrivateTmp` | Its own `/tmp`, not the shared one |
| `ProtectProc=invisible` | It sees no process of another user |
| `InaccessiblePaths` | `/home/laurent`, `/root`, `/boot` are not there for it |
| `ProtectKernelModules` | No module loading |
| `LimitCORE=0` | No core dumps |

`ProtectClock` is left out. It also restricts device access, which would cut the virtual display off from the GPU.

Two settings are left out because no sandbox built on bubblewrap, Claude Code's included, starts for the agent with them:

- **`RestrictSUIDSGID`.** systemd implements it by refusing the `openat2` system call, and bubblewrap 0.13 does not work without that call. The agent can therefore create setuid files, which give it nothing: `NoNewPrivileges` stops them for everything it runs, and the account is in no group but its own.
- **`ProtectKernelLogs`.** It hides `/proc/kmsg` under a mount, and the kernel then refuses to mount a new `/proc` inside a user namespace, which bubblewrap does for every sandbox. The kernel log stays closed to the agent: `kernel.dmesg_restrict=1` (Phase 2) reserves it for root.

`ProtectProc=invisible` hides `/proc/1` from the agent's manager. Omarchy's `app.slice.d/10-oomd.conf` turns on systemd-oomd for `app.slice`, and loading it reads `/proc/1/cgroup`: `app.slice` then fails to load with "No such process", and with it every socket and service of the agent, the D-Bus socket included. The deployment masks that drop-in for the agent only, with `~/.config/systemd/user/app.slice.d/10-oomd.conf` linked to `/dev/null` in the agent's home. The agent's memory is capped by its slice instead (below); your own session keeps oomd.

## Network and resources

Set on `user-1100.slice`, so they apply however a process was started. File: `/etc/systemd/system/user-1100.slice.d/10-ser5-limits.conf`.

- **Blocked destinations:** `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.0.0/16`, the tailnet range `100.64.0.0/10`, and the IPv6 private and link-local ranges. The agent cannot reach your router, other devices on the LAN, or your Macs over Tailscale.
- **Limits:** memory 60% of RAM (throttled from 50%), CPU eight cores' worth, 4096 tasks.

Phase 4 adds a firewall rule on top: packets from UID 1100 may leave only on loopback or the Mullvad interface.

## Using the account

There is no login. You enter it from your own account.

**On the SER5** (its screen or an SSH session), a terminal as `agent`:

```bash
sudo ser5-agent-shell
```

**On the SER5**, one command as `agent`:

```bash
sudo ser5-agent-run id
```

Both run the command as a unit of the agent's own manager, so it has exactly the confinement the agent's services have. A plain `sudo -u agent` would not: it stays outside the sandbox and outside the limits.

## Tool policy

Omarchy 4.5.0 declared about thirty agent CLIs system-wide through mise. They installed on first use and most updated themselves every four hours with no waiting period (audit F8).

From 4.6.0 that list is empty: the agent CLIs are pacman packages, installed for the whole machine when you pick one from Install > AI, so `agent` can run any you install. The policy files below stay, with an empty list, for tools a user declares in mise. The sanity check warns when one of Omarchy's agent CLI packages is installed (`agent_cli_packages` in `vars.yml`), other than the `claude-code` that Phase 8 installs on purpose, and when the Claude browser extension has been seeded for every browser profile.

- For `agent`, every tool in that list is disabled. Claude Code does not come through mise: Phase 8 installs its package.
- For `laurent`, the self-updating ones are disabled.

File, in each home: `~/.config/mise/conf.d/ser5-policy.toml`. Omarchy's own agent skill, which teaches agents to use `sudo`, is never linked for `agent`, because Omarchy's per-user setup is not run for it.

## Known limits

- Loopback is shared. A service you run on `127.0.0.1` without authentication is reachable by `agent`.
- `NoNewPrivileges` rules out rootless Podman and AppImages. Remove that line from `agent_sandbox` if a workload needs one.
- The agent reaches the whole internet. Limiting destinations would need an egress proxy.
- A kernel exploit defeats all of it.

## Relaxing a control

Edit `agent_sandbox`, `agent_inaccessible_paths`, `agent_blocked_ipv4` or the `agent_*` limits in `vars.yml` on the Mac, then run `./deploy.sh agent` again. A changed sandbox restarts the agent's manager, which stops everything the agent is running.
