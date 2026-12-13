# 06 — Operating the machine

The routine once every phase is deployed, and the ways back when something breaks.

## Where things are, on the SER5

| What | Where |
|---|---|
| Health report | `sudo ser5-sanity-check`; last scheduled run in `/var/log/ser5/sanity-latest.txt` |
| Agent notifications | `/var/log/ser5/agent-notify.log` |
| Agent summary | `sudo ser5-agent-report` |
| Remote access repairs, names that stopped resolving | `/var/log/ser5/net-watchdog.log` |
| Pending updates | `sudo cat /var/lib/private/ser5-update-report/latest.txt` |
| A terminal as `agent` | `sudo ser5-agent-shell` |
| Which phases are deployed | `ls /etc/ser5/phases` |

`/var/log/ser5` is readable by `wheel`, so you read those files without sudo. `agent` cannot.

## Weekly

1. Read `/var/log/ser5/agent-notify.log`, or run `sudo ser5-agent-report --hours 168`.
2. Read the update report.
3. Check `systemctl --failed`. A failed `ser5-sanity-check.service` means a control no longer holds.

## Updating

Updates are manual. They can be done from anywhere over SSH: the disk is not encrypted, so the SER5 comes back from a reboot by itself.

**On the SER5:**

```bash
omarchy update
```

Omarchy snapshots first. Five minutes after the last package transaction, the sanity check runs by itself; read `/var/log/ser5/sanity-latest.txt` or run it by hand. Reboot when the update asks for it, wait for `ssh ser5` to answer again, and run the check once more.

The setup is checked against Omarchy 4.6.0. When an update moves the SER5 to a later release, the sanity check shows a warning in its Platform section. Read that report and the release notes; when nothing else fails, raise `expected_omarchy_version` in `vars.yml` and run `./deploy.sh verify` on the Mac.

Packages are never installed with a database refresh by this repository (`pacman -S --needed`, never `-Sy`), so a deployment cannot leave the system half upgraded.

## Changing a setting

Everything is in `vars.yml` on the Mac. Edit it and run the phase that owns the setting again; every phase can be run repeatedly. `./deploy.sh` with no argument lists the phases.

## Recovery

| Situation | Way back |
|---|---|
| An update broke the system | At boot, pick the previous snapshot in the Limine menu. The first one, `ser5 baseline before hardening`, is never removed automatically |
| SSH on the LAN does not answer | Log in at the SER5's screen. `sudo ufw status`, `sudo systemctl status sshd`, `sudo sshd -t` |
| No internet on the SER5 | `mullvad status`. See Recovery in [04-networking.md](04-networking.md) |
| Not reachable over Tailscale | Use the LAN. See the last section of [05-remote-access.md](05-remote-access.md) |
| The agent's display or a workload misbehaves | `sudo ser5-agent-run systemctl --user status`, then `sudo systemctl restart user@1100.service` to restart everything the agent runs |
| The root password is locked and a shell is needed at boot | systemd's emergency shell cannot be entered. Use a snapshot, or re-enable USB boot in the firmware and boot the Omarchy stick |
| Power cut | The firmware powers the SER5 on again and it starts by itself. Tailscale answers within about three minutes |
| The SER5 does not come back after a remote reboot | Nothing can be done from away. At its screen, look for a boot error; the Limine menu offers the previous snapshot |

## If the SER5 or its drive is stolen

The disk is not encrypted, so treat everything on it as read. In this order:

1. **Tailscale.** In the admin console, remove the machine `ser5`. Its key stops working at once.
2. **Agent credentials.** Revoke every key and session `agent` held; the list is in [09-claude-code.md](09-claude-code.md).
3. **Mullvad.** On mullvad.net, remove the SER5 from the account's devices. The account number was on the drive and stays valid; open a new account if that matters.
4. **Wi-Fi.** If the SER5 was on Wi-Fi, change the Wi-Fi password on the router.
5. **The Mac.** Remove the old host key, so a machine presenting it is no longer trusted.

   **On the Mac:**

   ```bash
   ssh-keygen -R "[$(ssh -G ser5 | awk '$1 == "hostname" { print $2 }')]:2222"
   ```

6. **Your password.** Change `laurent`'s password anywhere else it was used.

The SSH key that opens the SER5 was never on it; it stays in Proton Pass and needs no change. [PLAN.md](../PLAN.md) §4.8 has the reasoning.

## Before the drive leaves your hands

Selling, returning or discarding the SER5: erase the drive with its own secure-erase function, from the firmware or with `nvme format` started from the Omarchy USB stick. Omarchy's _Reset Computer_ only deletes files on an unencrypted drive.

## Undoing a phase

There is no uninstall playbook. Each control is one file this repository created, named `ser5-*` or `*-ser5-*`, plus the markers in `/etc/ser5/phases`. Removing a marker makes the sanity check stop testing that phase. The snapshot taken by preflight restores the system as it was before any of it.

## What to keep in mind

- **Loopback is shared with `agent`.** Do not run an unauthenticated service on `127.0.0.1`.
- **The disk is not encrypted.** Whoever has the machine has what is on it. Keep on the SER5 only secrets you can revoke.
- **The login screen is the only lock.** Lock the desktop or log out when you leave the SER5's keyboard.
- **Your claude.ai account opens the `agent` account.** From Phase 8 on, Remote Control lets whoever holds that account run commands as `agent`. Keep two-factor authentication on it.
- **Nothing reaches you while you are away.** Notifications wait in the log file.
