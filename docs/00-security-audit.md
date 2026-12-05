# Omarchy 4.5.0 Security Audit — as an Always-On Agent Host

This audit reads Omarchy through one lens: a Beelink SER5 that stays on, is administered remotely, and runs autonomous AI agents under an unprivileged account. It is not a review of Omarchy as a personal laptop OS, where several of the choices below are reasonable.

## 1. Scope and method

Static source review. Nothing was run on a live Omarchy system.

| Source | Revision | Used for |
|---|---|---|
| [omacom/omarchy](https://github.com/omacom/omarchy), tag `v4.5.0` | `ac2690c` (2026-11-04) | Runtime commands, `/etc` drop-ins, install scripts, manual. Every path and line number in §3 and §4 is from this tag |
| [omacom/omarchy-iso](https://github.com/omacom/omarchy-iso) `quattro` | `532c17b` (2026-11-15) | Installer: credentials, autologin, unattended SSH/Tailscale. This repository carries no tag per Omarchy release |
| [omacom/omarchy-pkgs](https://github.com/omacom/omarchy-pkgs) `master` | `d44541f` (2026-11-15) | Package builds, kernel `linux-omarchy` 7.2.15-2 config |

4.5.0 is the latest stable release: published on 2026-11-05, and the one the SER5 runs (package `omarchy 4.5.0-3`). The first reading was made on the development branch `quattro`; on 2026-12-04 every citation was checked again against the tag, and the line numbers below are the tag's. 4.6.0 was at its third release candidate on that date and is not covered: preflight refuses any release other than 4.5.0, and the sanity check warns when an update brings a later one.

Limits:

- Defaults that come from upstream Arch packages (PAM stacks, polkit rules, `sshd_config`, UFW `before.rules`) were not read from this machine; they are stated from upstream behaviour and listed in [§6](#6-live-verification-checklist) for confirmation on the installed box.
- Mullvad and Tailscale facts come from their published documentation and source, cited in [§7](#7-sources).
- Paths below are relative to the repository named in the row; `iso:` and `pkgs:` prefix the other two repositories.

## 2. Threat model

**Assets:** the owner account `laurent` and everything in its home; root; devices on the home LAN; the other devices on the tailnet; the Mullvad account number; agent credentials (provider keys, subscriptions); the home public IP.

**Adversaries, in priority order:**

1. An AI agent that is compromised, prompt-injected, or simply wrong, running arbitrary code as the Unix account it was started under.
2. Network attackers on the LAN, the internet, or the tailnet.
3. Supply chain: system packages, and agent CLIs that update themselves.
4. Physical access or theft.

**Target property:** adversary 1 is confined to the `agent` account. It cannot become root, read the owner's data, reach the LAN or the tailnet, leave except through the VPN, exhaust the machine, or weaken any of those controls.

**Not defended:** adversary 4. The disk is not encrypted (plan D2), so whoever holds the machine or its drive reads and changes everything on it. What remains is a firmware password, no USB boot and the login screen; plan §4.8 lists what is exposed and what to revoke.

## 3. Summary

### What Omarchy 4.5.0 already does well

| | Strength | Evidence |
|---|---|---|
| S1 | Firewall on, default-deny inbound; SSH closed until explicitly set up | `install/config/firewall.sh:2-3`, `manual/48-security.md` |
| S2 | Full-disk encryption (LUKS) is the installer default. Not used on this machine (plan D2, finding F6) | `manual/02-getting-started.md`, `manual/48-security.md:5` |
| S3 | The owner is **not** put in the `docker` group; the root-equivalence is spelled out and opt-in | `install/config/docker.sh`, `bin/omarchy-setup-security-sudoless-docker` |
| S4 | Passwordless sudoers rules are `%wheel`-only and pinned to exact arguments; privileged scripts pin `PATH` | `etc/sudoers.d/*`, `bin/omarchy-dns` |
| S5 | Packages must be signed; ISO is signed; base install uses no AUR | `default/pacman/pacman-stable.conf` (`SigLevel = Required DatabaseOptional`) |
| S6 | The SSH helper authorizes a key, turns password auth off, validates with `sshd -T`, then opens the port rate-limited | `bin/omarchy-setup-security-sshd` |
| S7 | Kernel carries the usual Arch-level hardening: unprivileged BPF off, `dmesg` restricted, Yama, Landlock, lockdown available, signed modules | `pkgs:pkgbuilds/linux-omarchy/config.x86_64` |
| S8 | Snapshot before every update, bootable from the Limine menu | `docs/update-process.md`, `default/snapper/root` |
| S9 | LLMNR and resolved-mDNS off; `cups-browsed` runs sandboxed as its own user | `etc/systemd/resolved.conf.d/10-disable-multicast.conf`, `etc/systemd/system/cups-browsed.service.d/10-omarchy.conf` |

### Findings

Severity is relative to the threat model above.

| ID | Severity | Finding | Addressed in plan |
|---|---|---|---|
| F1 | High | Agents run as the owner (`wheel`) in no-prompt modes | Phase 3 |
| F2 | High | Passwordless sudo is a built-in feature, including a permanent mode | Phases 2, 6 |
| F3 | Medium | Root is unlocked and shares the owner's password | Phase 2 |
| F4 | Medium | Automatic login: permanent on encrypted installs, first boot only on this one | Phase 2 |
| F5 | Medium | Any local user can drive password guessing or lockout against the owner | Phases 2, 3 |
| F6 | Medium | No Secure Boot; an encrypted disk cannot unlock unattended | Accepted: the disk is not encrypted, so physical access is full access (plan §4.8) |
| F7 | Medium | Update trust and timing rest on one vendor, including a heavily patched kernel | Phase 6 |
| F8 | Medium | Agent CLIs self-update from upstream with no cooldown | Phase 3 |
| F9 | Low | Desktop network services on by default | Phase 2 |
| F10 | Low | Omarchy's Tailscale setup is convenience-first | Phase 5 |
| F11 | Low | SSH helper leaves port, users, root login and forwarding at defaults | Phase 2 |
| F12 | Low | Login keyring has no password | Phase 3 |
| F13 | Low | Predictable world-readable files in `/tmp` | Phase 3 |
| F14 | Info | Outbound calls to Omarchy services | — |
| F15 | Info | No sysctl hardening beyond Arch defaults | Phase 2 |
| F16 | Info | Package upgrades overwrite some `/etc` files | Phase 6 |
| F17 | Info | The design assumes one user per machine | Phase 3 |

Three more findings concern Mullvad and Tailscale rather than Omarchy. They shape the new design and also affect the Debian SER5 running today; see [§5](#5-findings-that-also-affect-the-current-debian-ser5).

## 4. Findings in detail

### F1 — Agents run as the owner in no-prompt modes (High)

Omarchy's launcher starts coding agents with their approval prompts disabled: `agy --dangerously-skip-permissions`, `copilot --allow-all`, `grok --permission-mode bypassPermissions`, `hermes --yolo`, `amp --dangerously-allow-all`, `devin --permission-mode dangerous`, and others (`bin/omarchy-agent:60-197`). The manual says so directly: agents launched this way "run unattended in their respective don't-stop-to-ask modes" (`manual/17-ai.md`).

They run as the installing user, who is in `wheel`. A misbehaving agent therefore has the owner's SSH keys, browser profiles, keyring (F12), every agent subscription, and root whenever a sudo timestamp is live or F2 is switched on.

**Fix:** agents on this machine run only as `agent`. The owner account does not run them at all.

### F2 — Passwordless sudo is a built-in feature (High)

_Setup > Security > Passwordless Sudo_ grants the owner `NOPASSWD: ALL` for 15 minutes, an hour, a day, or permanently, and the manual motivates it with agents: "most often when an AI agent is doing a long stretch of system work for you" (`manual/48-security.md:23-29`, `docs/passwordless-sudo.md`). The implementation is careful — atomic publish, `visudo` validation, sudo-enforced expiry — but the feature is the opposite of what this machine needs.

**Fix:** never enable it here. The sanity check fails if `/etc/sudoers.d/99-omarchy-nopasswd-*` or `99-omarchy-permanent-nopasswd-*` exists.

### F3 — Root is unlocked and shares the owner's password (Medium)

The installer writes the owner's password hash as root's too (`iso:configs/airootfs/root/configurator:652`, `"root_enc_password": $password_hash_escaped`), and first-boot provisioning does the same (`bin/omarchy-provision-owner:735-736`). One secret opens the owner and root. On an encrypted install it would be the disk passphrase as well (`manual/48-security.md:13`).

On Arch `su` is open to every local user, so `su -` from `agent` is a direct guessing oracle against root.

**Fix:** lock the root password; restrict `su` to `wheel` with `pam_wheel`; use a long random owner password. Trade-off: with root locked, systemd's emergency shell refuses to open. Recovery is then the Limine snapshot menu or the Omarchy ISO, both of which work.

### F4 — Automatic login (Medium)

Provisioning writes `/etc/sddm.conf.d/autologin.conf` for the owner. An encrypted install keeps it for good: "the LUKS prompt is the auth boundary". An unencrypted install, which this machine is, keeps it for the first boot only: a one-shot unit ordered before the display manager deletes the file at the second boot (`bin/omarchy-provision-owner:763-777`, `:788-806`; `iso:…/orchestrator/phases_impl.py:3138-3144`).

On this machine nothing is typed before the login screen. An autologin file that is left over, or put back, would hand the owner's desktop, a `wheel` session, to anyone who presses the power button.

**Fix:** delete the file in Phase 2 without waiting for the second boot. The sanity check fails if an `[Autologin]` section ever returns.

### F5 — Local users can drive guessing or lockout against the owner (Medium)

Omarchy raises the faillock threshold from 3 to 10 with a 120-second unlock and gives sudo 10 tries (`etc/security/faillock.conf`, `install/config/increase-lockout-limit.sh:3-6`, `etc/sudoers.d/omarchy-passwd-tries`). That is about 7,000 guesses a day through any PAM entry point.

`agent` has two such entry points by default: `su`, and polkit (`pkexec` asks for a `wheel` member's password). Repeated failures also lock `laurent` out of `sudo` for as long as they continue.

**Fix:** a polkit rule that returns `NO` for every action requested by `agent`; `pam_wheel` on `su`; `NoNewPrivileges` on the agent's user manager, which disables every setuid helper for it at once.

### F6 — No Secure Boot, and an encrypted disk cannot unlock unattended (Medium)

Secure Boot must be disabled to install (`manual/02-getting-started.md:7`); signing is planned, not shipped (`iso:plans/consumer-secure-boot.md`). The ESP and its UKIs are unsigned.

The x86 initramfs uses the busybox `encrypt` hook (`etc/mkinitcpio.conf.d/00-omarchy-hooks.conf:34`), not `sd-encrypt`, so TPM2 auto-unlock is not available without replacing a boot chain Omarchy owns and updates. An encrypted SER5 would need someone at the keyboard on every boot.

This machine is administered remotely and has to come back alone after a reboot or a power cut, so it is installed without encryption (plan D2; `manual/02-getting-started.md`, "No-encryption installations"). The cost is that physical access is full access: the drive can be read and changed in another computer, and nothing on the machine can prevent it.

**Fix:** none for the drive itself. Firmware admin password and USB boot disabled after install; only revocable secrets on the machine; a list of what to revoke if it is taken (plan §4.8, [06-operations.md](06-operations.md)).

### F7 — Update trust and timing rest on one vendor (Medium)

`pacman-stable.conf` lists `[omarchy]` ahead of `[core]` and `[extra]`, and the only mirror is `stable-mirror.omarchy.org`. Omarchy's signing key can therefore supersede any package, and Arch security fixes reach `stable` when Omarchy promotes them (edge → rc → stable, `docs/update-process.md`). The kernel is Omarchy's own build with roughly 170 out-of-tree patches (`pkgs:pkgbuilds/linux-omarchy/`).

This is what choosing the distribution means; it cannot be configured away. It does mean the manual's "always running the latest, most secure versions" holds only as fast as promotion runs.

**Fix:** measure it. A weekly `arch-audit` report shows installed packages with known CVEs; `omarchy update` runs on a routine, behind a snapshot.

### F8 — Agent CLIs self-update with no cooldown (Medium)

Every agent CLI in the system mise config is `version = "latest"`, `auto_update = "4h"`, `minimum_release_age = "0s"`, and several are plain npm packages (`etc/mise/conf.d/omarchy-tools.toml:11-42`). `omarchy update` also runs `mise up` with the cooldown forced to zero, then AUR updates (`docs/update-process.md`). A poisoned release of any installed tool executes within four hours under the account that uses it.

**Fix:** only `agent` installs agent CLIs; its own mise config pins versions, sets a release-age cooldown, and disables the tools it does not use. The owner's config disables them all. No AUR packages on this machine.

### F9 — Desktop network services on by default (Low)

`avahi-daemon`, `cups`, and `docker.socket` are enabled at install (`install/config/enable-services.sh:3-6`); Bluetooth is enabled where the hardware exists; UFW opens 53317/tcp and 53317/udp for LocalSend (`install/config/firewall.sh:6-7`) and keeps UFW's stock allowances for mDNS, UPnP discovery and ping (`manual/48-security.md`).

**Fix:** disable what a server does not use and delete the LocalSend rules.

### F10 — Omarchy's Tailscale setup is convenience-first (Low)

_Install > Service > Tailscale_ runs `tailscale up --accept-routes`, makes the owner the Tailscale operator, and enables a Taildrop receiver (`bin/omarchy-install-service-tailscale:11-17`). DNS from the tailnet is accepted by default. An operator can change any preference without sudo, including turning on Tailscale SSH.

The unattended-install path is looser: `ufw allow ssh` with no rate limit and password authentication left on, and `ufw allow in on tailscale0` for the whole interface (`iso:…/phases_impl.py:3230`, `:3343`).

**Fix:** this repository installs and configures Tailscale itself; neither the menu entry nor the `tailscale_authkey` install file is used.

### F11 — The SSH helper stops at key-only (Low)

`omarchy-setup-security-sshd` writes `PasswordAuthentication no` and `KbdInteractiveAuthentication no` to `/etc/ssh/sshd_config.d/10-omarchy-hardening.conf` and nothing else. Port 22, every user, `PermitRootLogin prohibit-password`, and all forwarding stay at upstream defaults. `--gh-keys` trusts whatever keys a GitHub account currently lists.

**Fix:** a drop-in that sorts first (`00-`), since sshd keeps the first value it reads.

### F12 — The login keyring has no password (Low)

Omarchy removes `pam_gnome_keyring` from the SDDM stack to keep a "passwordless default keyring" (`install/login/sddm.sh`). Secrets stored through the Secret Service have no protection at rest on this machine, whose disk is not encrypted, and any process running as the owner can read them.

**Fix:** keep the owner's keyring empty here: no browser sign-ins and no saved passwords on the SER5's desktop. It is one more reason the owner account runs no agents.

### F13 — Predictable world-readable files in `/tmp` (Low)

The update transcript is always `/tmp/omarchy-update.log` (`bin/omarchy-update:58`); debug and log-upload helpers use fixed names too. Another local user can read them, or create them first and make the owner's write fail.

**Fix:** `PrivateTmp` for the agent's user manager, so it neither sees nor can pre-create them.

### F14 — Outbound calls to Omarchy services (Info)

NetworkManager's connectivity check is plain HTTP to `ping.omacom.io` (`etc/NetworkManager/conf.d/omarchy-connectivity.conf`); the bar checks for updates every six hours; the speed test uses Omarchy's service; `omarchy-upload-log` posts logs to `logs.omarchy.org` when the user runs it. None carry secrets. After Phase 4 they leave through the VPN.

### F15 — No sysctl hardening beyond Arch defaults (Info)

The shipped sysctl files tune ARP, inotify, TCP and memory reclaim only (`etc/sysctl.d/`). `kptr_restrict`, `kexec_load_disabled`, redirect and source-route handling, and similar are left at defaults. Unprivileged user namespaces and `io_uring` are on.

**Fix:** a conservative drop-in. User namespaces stay on deliberately: bubblewrap-based agent sandboxes need them.

### F16 — Package upgrades overwrite some `/etc` files (Info)

`omarchy-settings` copies `faillock.conf`, `nsswitch.conf`, `cups-browsed.conf`, `plymouthd.conf` and the skeleton `.bashrc` into place on every upgrade (`docs/file-layout.md:204-211`, "Why `etc-overrides/` exists"). Migrations run with sudo on each update and can change system state.

**Fix:** every control in this repository lives in its own file that Omarchy does not ship, and the sanity check re-verifies effective state after each update.

### F17 — The design assumes one user per machine (Info)

A second user is possible: `useradd -m` seeds a full desktop configuration from `/etc/skel`, `omarchy-provision-user` finishes it when run as that user, and migrations are written so that a second user's run does not repeat machine-wide work. Two things assume a single owner:

- The login screen (`default/sddm/omarchy/Main.qml`) has only a password field and logs in the last user. There is no way to pick another account.
- `omarchy-provision-user` links Omarchy's own agent skill into every agent CLI's configuration. That skill teaches an agent to change the system with `sudo` and `pkexec`.

None of this is a vulnerability. In the plan, `agent` does not get an Omarchy desktop at all: it gets a minimal home and a virtual display, never appears on the login screen, and Omarchy's per-user setup is not run for it, so the skill is never linked.

## 4b. Changes in 4.6.0

Reviewed on 2026-12-04, when 4.6.0 reached the stable channel during the reinstall: `git diff v4.5.0 v4.6.0` of [omacom/omarchy](https://github.com/omacom/omarchy), read for every file cited above, and all 208 migrations added between the tags grepped for `ufw`, `sshd`, `sudoers`, `systemctl enable`/`unmask`, `sysctl`, `sddm`, `autologin`, `polkit`, `pam`, `/etc/systemd/user`, `mise`, `linger` and `useradd`, with every hit read. Migrations run on an installed machine during `omarchy update`. Citations in this section are at tag `v4.6.0`; those in §3 and §4 stay at `v4.5.0`.

**Unchanged for this machine.** No migration touches sshd, UFW rules, `su`, faillock, or the services Phase 2 masks. `bin/omarchy-setup-security-sshd` only gains input validation. `install/config/firewall.sh:40-56` now applies its rules once, at install, behind a stamp file. Migration `1795788620` turns CUPS into socket activation only where `cups.service` is enabled; masked, it is skipped. The update guard hook and `omarchy-update-pacman` are unchanged.

**Login: SDDM is replaced by greetd (F4, F17).** Migration `1795834060` installs `greetd`, `seatd` and `sway`, runs `omarchy-system-login --from-sddm`, enables `greetd` and disables `sddm`. `--from-sddm` carries autologin over only if `/etc/sddm.conf.d/autologin.conf` still names a user (`bin/omarchy-system-login:71-89`); Phase 2 has deleted it. Automatic login is now an `[initial_session]` section of `/etc/greetd/config.toml`, written by `omarchy-system-login <user> --autologin` and removed by `--no-autologin`. Phase 2 runs `--no-autologin` when the section is present, and the sanity check fails on it as on SDDM's file. The login screen is `default/splash/greeter`, for one user; `Main.qml` and `install/login/sddm.sh` are gone. Plymouth is replaced by Omarchy's own splash in the initramfs (`etc/mkinitcpio.conf.d/00-omarchy-hooks.conf:45`); the migration rebuilds it and asks for a reboot.

**sudo (S4, F2).** Two new rules without a password for `wheel`: `etc/sudoers.d/omarchy-chromium-claude`, one command with no argument that writes the Claude browser extension's manifest into the system-wide Chromium, Chrome and Edge extension folders (`bin/omarchy-install-chromium-claude:21-39`), which every browser profile on the machine then loads, the agent's included (Phase 2 refuses it with `/etc/sudoers.d/zz-ser5-deny-chromium-claude`, sorted after Omarchy's file, since sudo applies the last matching rule); and `etc/sudoers.d/omarchy-theme-splash`, four hex colours for the boot splash. `omarchy-sudo-passwordless` and its revoke hook are unchanged.

**polkit (F5).** `default/polkit/org.omarchy.pkg-add-curated.policy` lets any user in an active local session run `omarchy-pkg-add-curated` as root without a password, for one of 32 named packages (`allow_active=yes`, not limited to `wheel`). `agent` has no session on a seat, and the repository's `00-ser5-agent-deny.rules` refuses it every action before any policy default applies.

**Agent CLIs (F8).** `etc/mise/conf.d/omarchy-tools.toml` no longer declares tools, and the four-hourly self-update through mise is gone. Migration `1795441383` turns the agent CLIs a user had into pacman packages and always installs `playwright-cli`, `uv` and `nodejs`. Installed this way, an agent CLI is on every account's `PATH`, `agent`'s included. The policy files of Phase 3 stay, with an empty list; the sanity check warns when one of `agent_cli_packages` (`vars.yml`) is installed, and when the Claude extension manifest is present.

**For every user.** Migrations `1795441383`, `1795791370` and `1796127612` put `~/.local/state/omarchy/agent-accounts/bin` and mise's shims ahead of `/usr/bin` in `PATH` through `/etc/security/pam_env.conf`. Both are in the user's own home, so an account can only shadow commands for itself; `sudo` keeps its own `secure_path`. New `/etc/systemd/user` drop-ins (`session.slice.d`, `app-models.slice`, `user@.service.d/20-omarchy-memory.conf`) do not loosen the agent's sandbox; `app.slice.d/10-oomd.conf` keeps its path, so the agent's mask of it still applies.

**Other.** `99-omarchy-desktop.conf` sets `kernel.split_lock_mitigate = 0`, which lets any local process, `agent`'s included, slow the other cores with split locks. Phase 2 sets it back to `1` in `99-zz-ser5-hardening.conf`, which sorts after Omarchy's file. Migration `1795784791` caps the journal at 100M and vacuums it once; the journald drop-in of Phase 7, `ser5-size.conf`, sorts after it. Secure Boot now ships, opt-in, through `omarchy-boot-secure`, which needs a move from Limine to systemd-boot (F6: "planned, not shipped" no longer holds; not used here).

**A failed update.** On this machine the first `omarchy update` refreshed the package lists and stopped before upgrading anything, which left 319 packages behind lists one release ahead. Packages installed afterwards came from the newer lists: `x11vnc` then failed to start for want of OpenSSL 4. Each abort path of `omarchy-update` (the guard hook, the passwordless-sudo revoke hook, a package conflict answered "no" by `--noconfirm`) fires after the lists are refreshed. INSTALL now checks that `pacman -Qu` is empty after the update.

## 5. Findings that also affect the current Debian SER5

These come from Mullvad and Tailscale, not from Omarchy. They were found while checking how the existing design would port.

### M1 — Any local user can control Mullvad and read the account number (Medium)

Mullvad's daemon is driven through a Unix socket that, in the project's own words, everyone can access by default; `MULLVAD_MANAGEMENT_SOCKET_GROUP` restricts it to a group. On the current server the unprivileged `service` user — the one running Hermes and its messaging gateways — can run `mullvad account get`, `mullvad disconnect` and `mullvad lockdown-mode set off`.

`mullvad-exclude` is also setuid root by design, so any user can start a process outside the tunnel.

**Fix (both machines):** a systemd drop-in setting the socket group to the admin group; `mullvad-exclude` restricted to that group, or not used at all.

### M2 — UFW does not reliably restrict tailnet traffic (Low)

In its default mode Tailscale inserts its own accept rule for everything arriving on `tailscale0` ahead of the host firewall's chains. The current repository's rule "allow only TCP 2222 on `tailscale0`" is therefore probably not what limits tailnet access; and its `mullvadTailscale` table marks all tailnet traffic as accepted by Mullvad's firewall. Actual exposure today is small because only `sshd` listens on a non-loopback address.

Confirm with `sudo iptables -S INPUT | head -3`, run on the Debian server, and a port probe run from another tailnet device such as the Mac.

**Fix (both machines):** a dedicated nftables chain that drops everything on `tailscale0` except the SSH port — a drop in any chain is final — plus a tailnet access policy that grants only that port.

### M3 — Tailscale reachability depends on which daemon started last (Medium, availability)

This is the likely cause of the tailnet drops on the Debian server. It is read from the Mullvad 2026.5 source and has not been confirmed on that machine.

- **Start order.** `mullvad-exclude` uses the cgroup v1 `net_cls` group that the Mullvad daemon creates. If the group does not exist yet, the wrapper starts the program anyway, unexcluded and without an error. `tailscaled` is ordered after `network-pre.target` and the 2026.5 daemon after `network.target`, so after every reboot `tailscaled` starts first.
- **Rule order.** The daemon adds its policy-routing rules with no priority (`talpid-routing/src/unix/linux.rs`, `all_rules`), and clears and re-adds them when it sets up routing. The kernel gives such a rule a priority just ahead of the existing ones. When Mullvad's rules were added last they sit ahead of Tailscale's (5210–5270) and Tailscale's own traffic is routed into the tunnel; when Tailscale's were added last, that traffic is routed to the network card, where the kill switch drops it unless the process is excluded.
- **Accept rule.** Mullvad's firewall accepts packets carrying its split-tunnel connection mark in every policy, including the blocked one (`talpid-core/src/firewall/linux.rs`), provided its exclusion group exists.

The two orderings combine: the node works or not depending on the last reboot, reconnect or restart.

Confirm with these commands, run on the Debian server:

```bash
cat /proc/$(pidof tailscaled)/cgroup
ip rule
systemctl show -p ActiveEnterTimestamp tailscaled mullvad-daemon
```

**Fix (both machines):** stop using the wrapper. `tailscaled` marks its own sockets with `0x80000`, which only root can set. One fixed nftables rule matches that mark and applies Mullvad's two documented marks; the connection mark passes the kill switch and the packet mark skips Mullvad's routing table in either rule order. The rule is a constant, so it can be loaded before the network starts and needs no ordering on either daemon. A match on the service's cgroup was considered and rejected: the cgroup's identifier changes on every service restart.

## 6. Live verification checklist

These commands run on the SER5 itself, in a terminal there or over SSH, before anything is changed. The `preflight` deploy step, run from the Mac, collects the same data into a report on the Mac.

```bash
omarchy-version; omarchy-version-channel; uname -r
sudo passwd -S root laurent                       # F3: expect root "P" (has a password)
ls -l /etc/sddm.conf.d/                            # F4 (4.5.0): autologin.conf present until the second boot only
cat /etc/greetd/config.toml                        # F4 (4.6.0): no [initial_session] section
sudo ls -l /etc/sudoers.d/; sudo sudo -l -U laurent # F2, S4
getent group wheel docker input                    # S3
grep -n pam_wheel /etc/pam.d/su /etc/pam.d/su-l    # F3, F5: expect commented out
grep -n faillock /etc/pam.d/system-auth /etc/pam.d/polkit-1
cat /usr/share/polkit-1/rules.d/50-default.rules   # F5: admin identities
systemctl list-unit-files --state=enabled --no-pager
sudo ss -tulpn                                     # F9
sudo ufw status verbose; sudo nft list ruleset | head -80
sudo sshd -T | grep -Ei 'port|permitroot|passwordauth|allowusers|forwarding'
sysctl kernel.kptr_restrict kernel.unprivileged_userns_clone kernel.yama.ptrace_scope \
       kernel.io_uring_disabled fs.protected_regular fs.protected_symlinks
lsblk -o NAME,FSTYPE,MOUNTPOINTS; cat /proc/cmdline # F6: no crypto_LUKS line
stat -c '%a %U:%G %n' /home/*                       # expect 700
find / -xdev -perm -4000 -type f 2>/dev/null        # setuid inventory
mise ls 2>/dev/null; pacman -Qm                     # F8: installed agent CLIs, foreign packages
```

## 7. Sources

- Omarchy, Omarchy ISO, Omarchy packages: repositories and revisions in [§1](#1-scope-and-method).
- Mullvad VPN app: [README, environment variables](https://github.com/mullvad/mullvadvpn-app/blob/main/README.md); [CHANGELOG](https://github.com/mullvad/mullvadvpn-app/blob/main/CHANGELOG.md); [issue 10563, split tunneling and cgroups](https://github.com/mullvad/mullvadvpn-app/issues/10563); [Split tunneling with Linux (advanced)](https://mullvad.net/en/help/split-tunneling-with-linux-advanced); source at tag 2026.5: [firewall](https://github.com/mullvad/mullvadvpn-app/blob/2026.5/talpid-core/src/firewall/linux.rs), [routing rules](https://github.com/mullvad/mullvadvpn-app/blob/2026.5/talpid-routing/src/unix/linux.rs), [`mullvad-exclude`](https://github.com/mullvad/mullvadvpn-app/blob/2026.5/mullvad-exclude/src/main.rs), [daemon unit](https://github.com/mullvad/mullvadvpn-app/blob/2026.5/dist-assets/linux/mullvad-daemon.service).
- Arch Linux packages: [`mullvad-vpn` and `mullvad-vpn-daemon` in `extra`](https://archlinux.org/packages/?q=mullvad); [`tailscale` in `extra`](https://archlinux.org/packages/?q=tailscale).
- Tailscale: [netfilter modes](https://tailscale.com/kb/1593/netfilter-modes).
