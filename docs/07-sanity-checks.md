# 07 — The sanity check

Playbook: `playbooks/50-sanity-check.yml`. It runs at the end of every phase; `./deploy.sh verify` (Phase 6) schedules it.

`ser5-sanity-check` reports whether every control still holds. It changes nothing.

**On the SER5:**

```bash
sudo ser5-sanity-check
```

Each line is `[PASS]`, `[WARN]` or `[FAIL]`. The command exits with status 1 when anything failed.

When a deployment runs it, the report is printed and a copy is written on the Mac, in this repository's `reports/` folder, as `sanity-<host>-<UTC time>.txt`. A run you start yourself on the SER5 only prints it.

## What it covers

Each playbook leaves a marker in `/etc/ser5/phases`. A phase with a marker is tested in full; a phase without one is skipped. So the same command is right after Phase 2 and after Phase 7.

| Section | Phase | Examples |
|---|---|---|
| Platform | 2 | The Omarchy release is the one this setup was checked against, 4.6.0 (a warning otherwise); the disk is unencrypted as `vars.yml` says |
| OpenSSH, Firewall, Accounts, Services, Kernel settings, Updates | 2 | Only port 2222; keys only; root locked; no automatic login; masked units; each sysctl value |
| Network | 2 | Warns when the machine is on Wi-Fi |
| Agent account, limits and sandbox | 3 | UID, no groups, no password; each blocked range; each sandbox setting |
| Agent behaviour | 3 | Run **as `agent`**: `sudo`, `pkexec`, `su`, reading your home and `/etc/shadow`, seeing your processes, rebooting, reaching the LAN gateway. Each must be refused |
| Agent display | 3 | Running; address published; no session on the screen; no viewer beyond loopback |
| Mullvad, firewall table, exit | 4 | Tunnel up; lockdown on; the DNS servers of `vars.yml`; socket restricted; `agent` cannot run `mullvad`; the agent egress rule; both accounts leave through Mullvad |
| Tailscale, watchdog | 5 | Connected, tagged, DNS and routes off; the packet mark; the guard chain; how often the watchdog had to repair; names that stopped resolving in the last 24 hours |
| Agent monitoring | 7 | Audit rules loaded; monitor running; each size cap; every forbidden thing tried above produced its notification |
| Schedule | 6 | Timer and pacman hook in place |

It tests behaviour where it can. A file being present says little; `sudo` being refused when the agent tries it says the control works.

## Schedule

After `./deploy.sh verify`:

- **Daily**, from `ser5-sanity-check.timer`.
- **Three minutes after every start**, from `ser5-sanity-after-boot.timer`. A reboot inside the five minutes below cancels that run; this one replaces it.
- **Five minutes after every package transaction**, from the pacman hook `/etc/pacman.d/hooks/zz-ser5-sanity.hook`. This covers `omarchy update`. Omarchy's own `post-update` hook is not used: it runs as you, without root, and not at all for a plain `pacman` run.

The scheduled run writes its report to `/var/log/ser5/sanity-latest.txt`. When a check fails, `ser5-sanity-check.service` shows in `systemctl --failed` and, once Phase 7 is deployed, one `ERROR sanity` line is added to the notification log.

## Reading a failure

- `[FAIL] NOT refused: …` means the agent could do something it must not. Treat it as urgent.
- `[WARN] … was removed from agent_sandbox` means you relaxed a control in `vars.yml`; it is a reminder, not a fault.
- `[WARN] the watchdog repaired something` means remote access needed help; read `/var/log/ser5/net-watchdog.log`.
- `[WARN] a name stopped resolving` means the DNS servers failed while the tunnel was up; the same log says when and for how long, and [04-networking.md](04-networking.md) has the choices.

## Checks only you can make

Printed at the end of every run: the router forwards no port, the host key your Mac trusts is the machine's, you can still log in at its screen, and the tailnet policy grants this machine nothing.

## Testing the check itself

Break a control on purpose and confirm the check turns red, then undo it.

**On the SER5:**

```bash
sudo gpasswd -a agent wheel
```

```bash
sudo ser5-sanity-check
```

```bash
sudo gpasswd -d agent wheel
```
