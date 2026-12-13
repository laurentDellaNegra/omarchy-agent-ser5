# Install

Steps in the order they are run. The reasoning is in [PLAN.md](PLAN.md); each phase has a guide in [docs/](docs/).

## Where each command runs

Two computers are involved, and every command below is labelled with one of them:

| Label | Meaning |
|---|---|
| **On the Mac** | In a terminal on your Mac, inside this repository's folder unless the step says otherwise |
| **On the SER5** | In a terminal on the SER5 itself, using its own keyboard and screen, logged in as `laurent` |

A command labelled **On the SER5** can also be typed in an SSH session from the Mac, once SSH works. Where it must be the SER5's own screen, the step says so.

Keep a keyboard and screen on the SER5 until Phase 5 has passed its acceptance test.

### Settings on the Mac

The commands on the Mac read two settings from the terminal. Each is set once with `export` and then stays set for that terminal window only.

| Setting | Meaning | Set in |
|---|---|---|
| `SER5_IP` | The SER5's address on the LAN | Phase 0, step 7 |
| `SER5_SSH_PORT` | The SSH port to connect to. Leave it unset while SSH is on port 22; every phase from 3 on needs it set to `2222` | Phase 2, step 4 |

A new terminal window or tab starts without them. Set them again there before running anything.

**On the Mac**, to see what is set:

```bash
echo "SER5_IP=$SER5_IP SER5_SSH_PORT=${SER5_SSH_PORT:-22}"
```

## Phase 0 — Install Omarchy

The SER5 is installed from the Omarchy 4.5.0 ISO, updated at once to 4.6.0, the latest stable release, and without disk encryption (decision D2 in [PLAN.md](PLAN.md)). It then starts by itself after a reboot or a power cut. What that exposes if the machine is taken is in PLAN.md §4.8.

**If the SER5 already runs an encrypted Omarchy:** encryption is chosen in the installer and cannot be switched off afterwards, so install again. In the firmware, allow booting from USB again, then go through this phase from step 3. The installation erases the drive, including the baseline snapshot and the SSH host keys, so Phase 1 is run again too, and the Mac has to forget the old host key.

**On the Mac**, with `SER5_IP` set to the address the SER5 had:

```bash
ssh-keygen -R "$SER5_IP"
```

1. **Firmware.** *On the SER5, in its firmware setup.* Set an administrator password. Turn Secure Boot off; Omarchy does not boot with it. Set the machine to power on after a power loss.

2. **Download and verify the ISO.** Take the stable ISO from omarchy.org; it installs 4.5.0, and the update in step 4 brings 4.6.0. If the update brings a later release, Phase 1 stops at its version check and says what to review. The signature is the ISO's URL with `.sig` added. Verification needs GnuPG.

   **On the Mac**, in the folder holding the downloads:

   ```bash
   gpg --keyserver keys.openpgp.org --recv-keys 40DFB630FF42BCFFB047046CF0134EE680CAC571
   ```

   **On the Mac:**

   ```bash
   gpg --verify omarchy-<version>.iso.sig omarchy-<version>.iso
   ```

   The output must say `Good signature` and show the fingerprint above.

3. **Install.** *On the SER5.* Boot the USB stick and answer the installer:

   | Question | Answer |
   |---|---|
   | User | `laurent` |
   | Host name | `omarchy-ser5` |
   | Password | Long and random, from your password manager |
   | Disk | The whole internal drive |
   | Encryption | Off. The installer encrypts by default: when it asks you to confirm formatting the disk, press `Ctrl + C`. It switches to an installation without encryption; confirm that one |

4. **First boot.** Omarchy logs you in automatically this one time. Plug in Ethernet and open a terminal.

   **On the SER5:**

   ```bash
   omarchy update
   ```

   Read the end of its output: it must finish without an error. An update that stops after refreshing the package lists leaves them newer than the installed packages, and anything installed later can then fail to start, as `x11vnc` did on 2026-12-04 (it needed OpenSSL 4 on a system still on 3). Check that nothing is left to upgrade:

   **On the SER5:**

   ```bash
   pacman -Qu
   ```

   It must print nothing. Otherwise run `omarchy update` again and read why it stops.

   Reboot. From this second boot on, the login screen asks for your password; from 4.6.0 it is greetd, which replaced SDDM. Then check the release and the disk.

   **On the SER5:**

   ```bash
   omarchy-version
   ```

   It must print `4.6.0` followed by a package revision, such as `4.6.0-1`.

   **On the SER5:**

   ```bash
   lsblk -o NAME,FSTYPE,MOUNTPOINTS
   ```

   No line may show `crypto_LUKS`. If one does, the installation was encrypted: repeat step 3.

5. **Enable SSH with your key.** Use the key held in Proton Pass. First print its public line.

   **On the Mac:**

   ```bash
   cat ~/.ssh/public-keys/proton-client.pub
   ```

   Then authorize it, with that line between the quotes.

   **On the SER5:**

   ```bash
   omarchy-setup-security-sshd --key="ssh-ed25519 AAAA... you@mac"
   ```

6. **Note the address and the host key.** Leave both on the SER5's screen for the next step.

   **On the SER5:**

   ```bash
   ip -br addr
   ```

   **On the SER5:**

   ```bash
   for f in /etc/ssh/ssh_host_*_key.pub; do ssh-keygen -lf "$f"; done
   ```

7. **First connection.** Unlock Proton Pass first. In the router, reserve the address from step 6 for the SER5 (a DHCP reservation, also called a static lease): without it the address can change after a shutdown, and the Mac then no longer finds the SER5 or knows its host key. Set the SER5's address once, replacing `<LAN-IP>` with the address from step 6; every later command on the Mac reuses it.

   **On the Mac:**

   ```bash
   export SER5_IP=<LAN-IP>
   ```

   Then connect. Compare the fingerprint SSH shows on the Mac with the one on the SER5's screen before accepting it. The options make SSH offer the Proton Pass key and no other, as the deployment does.

   **On the Mac:**

   ```bash
   ssh -o IdentityAgent=~/.ssh/proton-pass-ssh-agent.sock -o IdentityFile=~/.ssh/public-keys/proton-client.pub -o IdentitiesOnly=yes laurent@$SER5_IP
   ```

8. **Firmware again.** *On the SER5, in its firmware setup.* Disable booting from USB.

Done when the key-based login from the Mac works on port 22 and the fingerprint matched.

## Phase 1 — Preflight

Preflight checks that the SER5 is what this repository expects and records its state. It reads only, apart from one Snapper snapshot named `ser5 baseline before hardening` that is never cleaned up automatically.

Every command in this phase runs on the Mac, with Proton Pass unlocked. Nothing is typed on the SER5. `SER5_IP` must be set in the terminal (see [Settings on the Mac](#settings-on-the-mac)).

1. Dry run. It runs every check and skips the snapshot. It asks for the sudo password of `laurent` on the SER5.

   **On the Mac:**

   ```bash
   ./deploy.sh preflight --check
   ```

2. Read the report, which is written on the Mac in this repository's `reports/` folder. The table at the top lists each check as `PASS`, `WARN` or `FAIL`. A `FAIL` stops the run. A `WARN` is a difference from the plan that needs a decision, not an error.

3. Real run, which adds the snapshot.

   **On the Mac:**

   ```bash
   ./deploy.sh preflight
   ```

The report stays on the Mac and is not committed. It contains no passwords or keys, but it does describe the SER5 in detail.

Done when preflight passes and the report agrees with [docs/00-security-audit.md](docs/00-security-audit.md). Differences are corrected in the audit and the plan before Phase 2 is written against them.

## Phase 2 — Core hardening

Run only after preflight has passed. It is applied in two runs, so the SSH port never moves while you depend on it. Stay near the SER5: its own screen is the way back in if SSH goes wrong.

What it changes on the SER5:

| Area | Change |
|---|---|
| SSH | Port `2222`, keys only, only `laurent`, no root login, no forwarding except to the agent display's VNC port `127.0.0.1:5900` (Phase 3), repeated failures from one address are blocked for a while |
| Firewall | SSH accepted from the LAN subnet only and rate limited; port 22 and the LocalSend port closed (second run) |
| Root | Password locked; `su` limited to the `wheel` group |
| Login | Automatic desktop login removed for good. The login screen is the only lock on your desktop, since no disk passphrase is asked |
| Services | Avahi, CUPS, Bluetooth and Docker stopped and masked |
| Sleep | Suspend and hibernation disabled |
| Kernel | A short list of hardening settings |
| Updates | A weekly report of pending updates and known-vulnerable packages; nothing is installed automatically |

It installs three packages on the SER5: `pacman-contrib` and `arch-audit` for the report, and `ghostty-terminfo` so that `sudo` works in an SSH session from Ghostty on the Mac. Without it, root does not know the terminal type `xterm-ghostty` that such a session announces. The lists of services and kernel settings are in `vars.yml` on the Mac; remove a line there to keep printing or Bluetooth.

`SER5_IP` must be set in the terminal, and `SER5_SSH_PORT` must not be set yet: the first two steps go through port 22. The deployment prints the target address and port on its first lines; check them.

1. Dry run on the current port.

   **On the Mac:**

   ```bash
   ./deploy.sh core --check
   ```

2. First run. Afterwards sshd on the SER5 listens on both 22 and 2222.

   **On the Mac:**

   ```bash
   ./deploy.sh core
   ```

3. Open a new session on the new port and confirm it works. Do not skip this. A new terminal window does not know the address yet, so set it there first.

   **On the Mac**, in a new terminal window:

   ```bash
   export SER5_IP=<LAN-IP>
   ```

   **On the Mac**, in that same window:

   ```bash
   ssh -p 2222 -o IdentityAgent=~/.ssh/proton-pass-ssh-agent.sock -o IdentityFile=~/.ssh/public-keys/proton-client.pub -o IdentitiesOnly=yes laurent@$SER5_IP
   ```

4. Second run, through the new port. Back in the first terminal window, switch the deployment to port 2222. From now on every deployment uses this port, so set it in any new terminal as well.

   **On the Mac:**

   ```bash
   export SER5_SSH_PORT=2222
   ```

   Then run it. It closes port 22, removes the LocalSend rules and prints the sanity report.

   **On the Mac:**

   ```bash
   ./deploy.sh core
   ```

5. Reboot the SER5, log in at its own screen as `laurent`, and run the check again there.

   **On the SER5**, at its own screen:

   ```bash
   sudo ser5-sanity-check
   ```

Done when the report shows no `FAIL` after the reboot, SSH answers only on 2222, and the login at the SER5's screen still works.

To see the latest update report at any time.

**On the SER5:**

```bash
sudo cat /var/lib/private/ser5-update-report/latest.txt
```

### If something goes wrong

- **SSH on 2222 does not answer after the first run.** Port 22 is still open. Fix the cause from an SSH session on port 22 or at the SER5's screen, then repeat the first run from the Mac. If `SER5_SSH_PORT` was already set to 2222 in that terminal, clear it first with `unset SER5_SSH_PORT`.
- **Locked out of SSH entirely.** Log in at the SER5's own screen. The three commands below put SSH back to the state Omarchy set up.

  **On the SER5**, at its own screen:

  ```bash
  sudo rm /etc/ssh/sshd_config.d/00-ser5-hardening.conf
  ```

  ```bash
  sudo systemctl restart sshd
  ```

  ```bash
  sudo ufw limit 22/tcp
  ```

- **The SER5 does not boot or the desktop is broken.** *On the SER5, at boot.* Pick the snapshot `ser5 baseline before hardening` in the Limine boot menu.
- **Emergency shell.** With the root password locked, systemd's emergency shell on the SER5 cannot be entered. Recovery is through a snapshot in the boot menu, or by re-enabling USB boot in the firmware.

## Phase 3 — The `agent` user and its display

From here on every deployment goes through port 2222, so `SER5_SSH_PORT=2222` must be set in the terminal along with `SER5_IP`. These phases have no dry run.

What it changes on the SER5:

| Area | Change |
|---|---|
| Account | `agent`, UID 1100, no password, no groups, no SSH; its services start at boot |
| Privilege | polkit refuses it everything; no setuid program works for it |
| Isolation | Its own `/tmp`; it cannot see your processes, your home, `/root` or `/boot` |
| Network | No private range and no tailnet address is reachable for it |
| Resources | Memory, CPU and task limits |
| Display | A virtual display, started at boot, with no session on the screen |
| Commands | `ser5-agent-shell` and `ser5-agent-run`, for you |
| Tools | Omarchy's agent CLIs disabled for `agent`; the self-updating ones disabled for you |

With the settings in `vars.yml` it installs two packages on the SER5: `xorg-server-xvfb`, the virtual display, and `x11vnc`, to watch and use that display from the Mac. Hyprland is not used for it: version 0.56 cannot run without a screen for a user with no session (validation V4). Details: [docs/02-agent-user.md](docs/02-agent-user.md), [docs/03-agent-display.md](docs/03-agent-display.md).

1. Deploy. It ends with the sanity report.

   **On the Mac:**

   ```bash
   ./deploy.sh agent
   ```

   If it stops at the virtual display, the message shows the display's log.

2. Open a terminal as `agent` and look around. Type `exit` to leave.

   **On the SER5**, at its screen or in an SSH session:

   ```bash
   sudo ser5-agent-shell
   ```

3. Start a browser on the virtual display and take a screenshot of it.

   **On the SER5:**

   ```bash
   sudo ser5-agent-run chromium https://example.org
   ```

   **On the SER5**, in a second terminal:

   ```bash
   sudo ser5-agent-run import -window root png:- > ~/agent-screen.png
   ```

   Open `~/agent-screen.png` on the SER5's desktop: it shows the page. Nothing appeared on your own screen. Leave the browser open for the next step.

4. Watch and use the same display from the Mac. Leave this tunnel running; it maps the SER5's VNC port to port 5901 on the Mac, because macOS Screen Sharing refuses its own port 5900.

   **On the Mac:**

   ```bash
   ssh -N -p 2222 -L 5901:127.0.0.1:5900 -o IdentityAgent=~/.ssh/proton-pass-ssh-agent.sock -o IdentityFile=~/.ssh/public-keys/proton-client.pub -o IdentitiesOnly=yes laurent@$SER5_IP
   ```

   **On the Mac**, in another terminal:

   ```bash
   open vnc://127.0.0.1:5901
   ```

   Screen Sharing asks for a password. It was made on the SER5 by the deployment and never leaves it; print it there and type it in (you may let the Mac keep it in its keychain):

   **On the SER5:**

   ```bash
   sudo cat /etc/ser5/agent-vnc/password
   ```

   The browser's page appears and takes your mouse and keyboard. Close the window and stop the tunnel with Ctrl+C, then close the browser with Ctrl+C in the SER5's first terminal.

5. Reboot the SER5 and do not log in at its screen. Then check from the Mac that the display came up by itself.

   **On the Mac:**

   ```bash
   ssh -p 2222 -o IdentityAgent=~/.ssh/proton-pass-ssh-agent.sock -o IdentityFile=~/.ssh/public-keys/proton-client.pub -o IdentitiesOnly=yes laurent@$SER5_IP
   ```

   **On the SER5**, in that SSH session:

   ```bash
   sudo ser5-sanity-check
   ```

Done when the report shows no `FAIL`, the screenshot shows the page, the Mac's Screen Sharing shows and drives it, and your own desktop is unchanged. The line about the internet exit appears in Phase 4.

## Phase 4 — Mullvad

Stay near the SER5 for this phase: if LAN SSH is lost, its own screen is the way back. Have your Mullvad account number ready; the command asks for it without showing it, and it is not stored on the Mac.

What it changes on the SER5:

| Area | Change |
|---|---|
| Package | `mullvad-vpn-daemon` from the standard Arch repository |
| VPN | Connected at boot, lockdown on, local network allowed, Quad9 DNS asked through the tunnel |
| Control | Only `wheel` can use the `mullvad` command; `mullvad-exclude` restricted to `wheel` |
| IPv6 | Off, except loopback |
| Firewall | The table `inet ser5`, loaded before the network at every boot |
| `agent` | May leave only through the tunnel |

Details: [docs/04-networking.md](docs/04-networking.md).

1. Deploy.

   **On the Mac:**

   ```bash
   ./deploy.sh vpn
   ```

   It connects, checks that LAN SSH still answers, and only then turns lockdown on. It stops before entering the account if `agent` can reach Mullvad's control socket.

2. Confirm LAN SSH from a new terminal.

   **On the Mac**, in a new terminal window (set `SER5_IP` there first):

   ```bash
   ssh -p 2222 -o IdentityAgent=~/.ssh/proton-pass-ssh-agent.sock -o IdentityFile=~/.ssh/public-keys/proton-client.pub -o IdentitiesOnly=yes laurent@$SER5_IP
   ```

3. Reboot the SER5 and run the check.

   **On the SER5:**

   ```bash
   sudo ser5-sanity-check
   ```

Done when the report shows no `FAIL` after the reboot, and its section "Where traffic leaves from" names Mullvad for both the machine and `agent`.

If SSH is lost, **on the SER5**, at its own screen:

```bash
sudo mullvad lockdown-mode set off
```

## Phase 5 — Tailscale

This phase replaces the retired Debian server on your tailnet. Details, the reasoning and the tailnet policy: [docs/05-remote-access.md](docs/05-remote-access.md).

1. **In the Tailscale admin console**, in a browser on the Mac:
   - Machines: remove the old `ser5`, so the name is free.
   - Access controls: remove the default rule that lets every device reach every other (`"*"` to `"*:*"`), define `tag:ser5`, and grant your devices TCP 2222 on it. The policy in the document above does all three and keeps your own devices reaching each other.
   - Settings, Keys: generate an auth key with the tag `tag:ser5`, not reusable, not ephemeral. Copy it.

2. Deploy. It asks for the key without showing it. The key is not stored on the Mac, and on the SER5 it passes through a root-only file that is deleted at once.

   **On the Mac:**

   ```bash
   ./deploy.sh tailscale
   ```

   It stops if `tailscaled` cannot reach the tailnet through Mullvad's lockdown, and prints the routing and firewall state. That would be the fix not working on this machine (validation V3 in [PLAN.md](PLAN.md), section 7); keep the output.

   It ends by printing the SER5's tailnet name and its SSH host key fingerprints. Keep them on screen.

3. Replace the host key your Mac trusts for `ser5`. The Mac's `ser5` entry refuses unknown keys, so the old one is removed and the new one accepted once, after comparing.

   **On the Mac:**

   ```bash
   ssh-keygen -R "[$(ssh -G ser5 | awk '$1 == "hostname" { print $2 }')]:2222"
   ```

   **On the Mac:**

   ```bash
   ssh -o StrictHostKeyChecking=ask ser5
   ```

   Compare the fingerprint it shows with the ED25519 line printed in step 2 before typing `yes`. Repeat this step on each Mac that uses `ssh ser5`.

4. Run the acceptance test. It is the table in [docs/05-remote-access.md](docs/05-remote-access.md), run from the Mac on a network other than the LAN, such as a phone hotspot. For each line, note the routing rules.

   **On the SER5:**

   ```bash
   ip rule
   ```

Done when all ten lines of the acceptance test hold. The reboots in it are started over SSH, with nobody at the SER5. Until then keep the keyboard and screen on the SER5.

## Phase 6 — Scheduled checks

1. Schedule the sanity check: daily, three minutes after every start, and five minutes after every package update.

   **On the Mac:**

   ```bash
   ./deploy.sh verify
   ```

2. Prove the check notices a broken control. Add `agent` to `wheel`, run the check, and undo it.

   **On the SER5:**

   ```bash
   sudo gpasswd -a agent wheel
   ```

   ```bash
   sudo ser5-sanity-check
   ```

   The report must show a `FAIL` for the `wheel` group. Then:

   ```bash
   sudo gpasswd -d agent wheel
   ```

3. Update and reboot, then read the report the schedule produced.

   **On the SER5:**

   ```bash
   omarchy update
   ```

   The check runs three minutes after the start. Wait five, then **on the SER5:**

   ```bash
   cat /var/log/ser5/sanity-latest.txt
   ```

Done when the scheduled report shows no `FAIL` after an update and a reboot. The routine from here on is in [docs/06-operations.md](docs/06-operations.md).

## Phase 7 — Agent monitoring

Records what `agent` does and writes what needs your attention to a log file on the SER5. Nothing is sent anywhere, and no package is installed. Details: [docs/08-agent-monitoring.md](docs/08-agent-monitoring.md).

1. Deploy. It ends by trying `sudo` as `agent` and checking that the attempt was refused and written to the log.

   **On the Mac:**

   ```bash
   ./deploy.sh monitor
   ```

2. Watch the log while you try a few things as `agent`.

   **On the SER5**, in one terminal:

   ```bash
   tail -f /var/log/ser5/agent-notify.log
   ```

   **On the SER5**, in a second terminal:

   ```bash
   sudo ser5-agent-run ls /home/laurent
   ```

   ```bash
   sudo ser5-agent-run curl -sS -m 5 http://192.168.1.1
   ```

   ```bash
   sudo ser5-agent-run curl -sS -o /dev/null https://example.org
   ```

   The first two each write one line within a few seconds. The third writes none: it is allowed. A line identical to one written in the last 60 seconds, by the sanity check for instance, is not repeated; a count follows instead when the minute is over. Replace `192.168.1.1` with your router's address if it differs.

3. Read the summary; the allowed request shows there.

   **On the SER5:**

   ```bash
   sudo ser5-agent-report --hours 1
   ```

Done when the three commands behave as described and `sudo ser5-sanity-check` shows no `FAIL` in its "Agent monitoring" section.

## Phase 8 — Claude Code

Claude Code runs as `agent` and you drive it from the Claude app or claude.ai/code, through Remote Control. It needs a claude.ai subscription. Details: [docs/09-claude-code.md](docs/09-claude-code.md).

1. Deploy. It installs the package, the settings `agent` cannot change and the service. The service waits for the login of step 2.

   **On the Mac:**

   ```bash
   ./deploy.sh claude
   ```

2. Log in to claude.ai as `agent`. Do not paste the address or the code anywhere else: they give access to your account.

   **On the SER5:**

   ```bash
   sudo ser5-agent-shell
   ```

   ```bash
   cd ~/work && claude
   ```

   Choose the login with a claude.ai subscription, open the address in a browser on the Mac, paste the code back, and accept to trust the folder. Type `/exit`.

3. Answer Remote Control's own question, once.

   **On the SER5**, still in the agent's terminal:

   ```bash
   claude remote-control --name ser5
   ```

   Answer `y`. When it says it is connected, stop it with Ctrl-C, then leave the agent's terminal with `exit`.

4. Deploy again. This time it starts the service and checks that it stays up.

   **On the Mac:**

   ```bash
   ./deploy.sh claude
   ```

5. Open the Claude app on your phone, or claude.ai/code, pick `ser5`, and ask it to run `id`. The answer names `agent`.

6. Restart the SER5 and, without logging in at its screen, wait two minutes. `ser5` is back in the app.

7. Try the browser. Open the agent's display from the Mac over VNC (Phase 3), then ask Claude, in a session: "open https://example.org in the browser and tell me the title of the page". Approve the tool it asks for. A Chromium window opens on the display and Claude answers "Example Domain".

8. Optional: give `agent` access to some of your GitHub repositories. Make a fine-grained token on github.com, limited to those repositories, with the permissions listed in [docs/09-claude-code.md](docs/09-claude-code.md). Then enter it as `agent`, at the prompt `gh` opens for it. Never write the token after the command: it is refused there, and recorded.

   **On the SER5:**

   ```bash
   sudo ser5-agent-shell
   ```

   ```bash
   gh auth login --hostname github.com --git-protocol https --insecure-storage
   ```

   Choose "Paste an authentication token", paste the token at the prompt, where it is not shown, and press Enter. Answer yes if it offers to authenticate Git.

   ```bash
   gh auth setup-git
   ```

   ```bash
   gh auth status
   ```

   The last command names your account. Leave with `exit`, then ask Claude, in a session, to clone one of the repositories.

Done when steps 6 and 7 work and `sudo ser5-sanity-check` shows no `FAIL` in its "Claude Code" section.

The login expires. The sanity check warns when it has; [docs/09-claude-code.md](docs/09-claude-code.md) says how to renew it.
