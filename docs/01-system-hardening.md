# 01 — Core hardening

Phase 2. Playbook: `playbooks/10-system-hardening.yml`. Run with `./deploy.sh core`, twice ([INSTALL.md](../INSTALL.md)).

Omarchy 4.6.0 starts with the firewall on and SSH closed. This phase closes what a personal laptop leaves open and an always-on host should not.

## What it changes

| Area | Change | Where on the SER5 |
|---|---|---|
| SSH | Port 2222, keys only, only `laurent`, no root, no agent or X11 forwarding, at most 3 tries per connection, repeated failures from one address are held off | `/etc/ssh/sshd_config.d/00-ser5-hardening.conf` |
| Firewall | SSH accepted from the LAN subnet only and rate limited; port 22 and LocalSend's port 53317 closed | UFW |
| Docker DNS | With Docker masked, the two UFW rules that let the private ranges reach `172.17.0.1:53` are deleted, and systemd-resolved stops answering there | UFW; `/etc/systemd/resolved.conf.d/99-ser5-no-docker-dns.conf` empties the list Omarchy's `20-docker-dns.conf` sets |
| Root | Password locked | `/etc/shadow` |
| `su` | Members of `wheel` only | `/etc/pam.d/su`, `/etc/pam.d/su-l` |
| sudo | Omarchy 4.6's password-free rule for `omarchy-install-chromium-claude` is refused: the extension it installs loads in every browser profile, the agent's included | `/etc/sudoers.d/zz-ser5-deny-chromium-claude`, sorted after Omarchy's file |
| Login | Automatic desktop login removed. Without disk encryption the login screen is the only lock on the desktop | `/etc/sddm.conf.d/autologin.conf` deleted; from 4.6.0, greetd's `[initial_session]` removed with `omarchy-system-login --no-autologin`; the sanity check fails if either returns |
| Services | Avahi, CUPS, Bluetooth, Docker stopped and masked | `disabled_units` in `vars.yml` |
| Sleep | Suspend and hibernation off | `/etc/systemd/sleep.conf.d/ser5-no-sleep.conf` |
| Kernel | 19 settings, among them `kernel.split_lock_mitigate = 1`, which Omarchy 4.6 turns off | `/etc/sysctl.d/99-zz-ser5-hardening.conf` |
| Updates | Weekly report, nothing installed | `ser5-update-report.timer` |

Every file is one Omarchy does not ship, so an Omarchy update does not overwrite it. Where Omarchy's own file is the problem (the Docker DNS listener, the sudo rule), it is left in place and a later-sorting file of this repository overrides it, since a deleted packaged file comes back with the next update. The exception is the `pam_wheel` line, because PAM has no drop-in directory.

## Why the SSH file is named `00-`

sshd keeps the first value it reads for most settings. The file sorts ahead of Omarchy's `10-omarchy-hardening.conf` and Arch's `99-archlinux.conf`, so its values win. `Port` is the exception: every `Port` line adds a listener, which is what the two-run port move uses.

## Why two runs

The first run arrives on port 22 and makes sshd listen on 22 and 2222. You open a session on 2222 by hand. The second run arrives on 2222 and closes 22. At no point does the only working port change under you.

If sshd rejects the new file, the playbook restores the previous one and does not restart sshd.

## No fail2ban

OpenSSH's `PerSourcePenalties` and UFW's `limit` rule do the same job without another daemon reading logs as root.

## Updates

A rolling release has no safe unattended upgrade. `ser5-update-report` runs weekly as an unprivileged, sandboxed service and writes pending updates and known-vulnerable packages to a file. You apply updates yourself.

**On the SER5:**

```bash
sudo cat /var/lib/private/ser5-update-report/latest.txt
```

**On the SER5:**

```bash
omarchy update
```

Omarchy takes a snapshot first. Phase 6 runs the sanity check five minutes after every update.

## Keeping something this phase disables

Remove its line from `disabled_units` or `sysctl_hardening` in `vars.yml` on the Mac, then, **on the SER5**, unmask the unit:

```bash
sudo systemctl unmask --now cups.service cups.socket
```
