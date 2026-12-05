# Script — "Give it the computer. Keep the keys."

An explainer of this repository's setup, about 2 min 10 s, 1920×1080 at 30 fps.
Built with [every-frame-is-code](https://github.com/kiselas/every-frame-is-code) (MIT): every frame is drawn in code by `film.html` on top of `vendor/film.js`, and rendered to MP4 by that project's `render/render.mjs`.

## Thesis

An AI agent gets a whole computer — a screen, a browser, the internet — and still cannot touch anything that is yours: every way out of its account is closed, and every attempt is written down where it cannot reach.

**Question the hook asks:** how do you hand a computer over and keep control?

## Spine

"How it works", told in the order the phases are deployed, with one complication (Tailscale dropping under Mullvad's lockdown) and its fix.

## Through-line

- **A count:** the phase strip in the bar, 0 to 7, one per `./deploy.sh` phase plus the manual install.
- **A state readout** in the bar: `SSH` (`:22` → `:22 :2222` → `:2222`), `VPN`, `TAILNET` (`UP` → `DOWN` → `UP`, the reversal), `REFUSED` (0 → 4).
- **A motif:** the agent's probe. In the second shot its reach lines cross every wall. In each later chapter one of them is stopped. In the last shot the same four lines are drawn again: three end in a cross, one leaves through the tunnel.

## Visual system

- The frame is a tiling desktop, as on Omarchy: a bar, a text tile on the left, a picture tile on the right. The picture tile is a window onto one diagram of the machine; the camera moves inside it and nothing is redrawn between shots.
- Colors are Tokyo Night, Omarchy's default theme: `night` for the build, `alarm` for the three bars where remote access drops, `day` for the recap and the ending.
- One accent color, used for the agent, for what it is refused, and for the payoff words. Green is used only for what is allowed.
- Type: Archivo 800 for statements, JetBrains Mono for everything else.
- Each shot's terminal line is a real command from `INSTALL.md`, with a prompt saying where it runs: `mac`, `ser5` or `agent`.

| Transition | Meaning |
|---|---|
| cut | the next step of the same phase |
| dip | a new chapter |
| flash | an answer (the plan, the fix, the recap) |
| punch | the problem |

## Shots

Tempo map: 96 BPM, then 104 (bar 8), 110 (bar 21), 114 (bar 32), 118 (bar 39), 120 (bar 49), 124 (bar 56). 62 bars, 2 min 15 s.

| # | Chapter | Shot | Bars | Statement | Picture (what it proves) | State change | In | Terminal |
|---|---|---|---|---|---|---|---|---|
| 1 | 0 · The question | `hook` | 3 | AN AI AGENT WANTS A WHOLE **COMPUTER.** | an empty machine; the agent waits outside it | — | — | — |
| 2 | | `ask` | 3 | HAND ONE OVER AND STILL **KEEP CONTROL?** | the agent hops in; its reach crosses every wall: root, your files, your LAN, the internet | — | cut | — |
| 3 | | `title` | 2 | ONE BOX. TWO USERS. **SEVEN PHASES.** | the desktop opens; the Mac and its link to the box | bar appears | flash | `mac $ ./deploy.sh <phase> [--check]` |
| 4 | I · The box | `install` | 3 | PHASE 0: INSTALL OMARCHY. IT **STARTS ALONE.** | port 22 opens for the Mac; a power symbol, "starts by itself" | phase 0 | dip | `mac $ gpg --verify omarchy.iso.sig omarchy.iso` |
| 5 | | `preflight` | 2 | PHASE 1: **LOOK FIRST.** | a scan line crosses the box, PASS tags, the baseline snapshot | phase 1 | cut | `mac $ ./deploy.sh preflight --check` |
| 6 | II · The walls | `run1` | 2 | RUN ONE: SSH ALSO ON **2222.** | a second door opens next to 22 | phase 2, SSH `:22 :2222` | dip | `mac $ ./deploy.sh core` |
| 7 | | `run2` | 2 | RUN TWO: **22 CLOSES.** | the link moves to 2222, then 22 is sealed | SSH `:2222` | cut | `mac $ SER5_SSH_PORT=2222 ./deploy.sh core` |
| 8 | | `keys` | 2 | KEYS ONLY. ONLY **LAURENT.** | a key passes the door; a password bounces off it | — | cut | `mac $ ssh -p 2222 laurent@$SER5_IP` |
| 9 | | `off` | 2 | EVERYTHING ELSE: **OFF.** | Avahi, CUPS, Bluetooth, Docker struck through | — | cut | `ser5 $ sudo ser5-sanity-check` |
| 10 | III · The agent | `agent` | 2 | NOW ADD **AGENT.** | its room is drawn with a second, dashed wall; the agent appears | phase 3 | dip | `mac $ ./deploy.sh agent` |
| 11 | | `sudo` | 2 | IT ASKS FOR ROOT: **REFUSED.** | the probe stops at the room's wall | REFUSED 1 | cut | `agent $ sudo -n true` |
| 12 | | `home` | 2 | IT LOOKS FOR YOUR FILES: **NOT THERE.** | the probe stops; laurent's room is hatched out | REFUSED 2 | cut | `agent $ ls /home/laurent` |
| 13 | | `limits` | 2 | IT RUNS WILD: **CAPPED.** | three meters rise and stop at their caps | — | cut | `ser5 $ systemctl show user-1100.slice` |
| 14 | | `display` | 3 | IT GETS A SCREEN. A **VIRTUAL** ONE. | a dashed screen, a browser on it, a pointer, a screenshot | — | cut | `ser5 $ sudo ser5-agent-run chromium https://example.org` |
| 15 | IV · The way out | `tunnel` | 3 | ONE WAY OUT: **THE TUNNEL.** | the internet above, the lockdown wall, one tube through it | phase 4, VPN on | dip | `mac $ ./deploy.sh vpn` |
| 16 | | `lan` | 2 | IT TRIES THE LAN: **DROPPED.** | the probe stops at the box's wall, short of the router | REFUSED 3 | cut | `agent $ curl -m 5 http://192.168.1.1` |
| 17 | | `allowed` | 2 | THE INTERNET, VIA THE TUNNEL: **ALLOWED.** | the probe goes up the tube and arrives | — | cut | `agent $ curl https://example.org` |
| 18 | V · The twist | `remote` | 2 | YOU WANT IN, FROM **ANYWHERE.** | a second Mac, the tailnet link to door 2222 | phase 5, TAILNET up | dip | `mac $ ./deploy.sh tailscale` |
| 19 | | `drop` | 3 | BUT LOCKDOWN KEPT **DROPPING IT.** | tailscaled's packets die on the lockdown wall; the link breaks | TAILNET down | punch | `mac $ ssh ser5` → timed out |
| 20 | | `mark` | 3 | THE FIX: ONE **PACKET MARK.** | a gate opens in the wall for marked packets; the link heals | TAILNET up | flash | `ser5 $ sudo nft list table inet ser5` |
| 21 | | `order` | 2 | NO START ORDER. **NO RACE.** | the whole picture, steady; the watchdog dial | — | cut | `ser5 $ ip rule` |
| 22 | VI · The witness | `check` | 2 | EVERY DAY, IT **ATTACKS** ITSELF. | the three refused probes replay at once; each earns a PASS | phase 6 | dip | `mac $ ./deploy.sh verify` |
| 23 | | `log` | 3 | EVERY REFUSAL IS **WRITTEN DOWN.** | the log, outside the agent's room, types the three lines | phase 7 | cut | `ser5 $ tail -f /var/log/ser5/agent-notify.log` |
| 24 | | `reach` | 2 | WHERE AGENT **CAN'T REACH.** | the probe toward the log stops at the room's wall | REFUSED 4 | cut | `agent $ cat /var/log/ser5/agent-notify.log` |
| 25 | VII · The keys | `recap` | 2 | — | eight earlier shots, one per beat, in the day theme | — | flash | — |
| 26 | | `end` | 4 | GIVE IT THE COMPUTER. **KEEP THE KEYS.** | the second shot again: the same four reach lines, three stopped, one through the tunnel | — | fade | `mac $ ./deploy.sh core --check` |

## Sources

Every claim comes from this repository. Nothing in the film is measured on the machine.

| Claim in the film | Source |
|---|---|
| Seven deploy phases; phase 0 is manual | `deploy.sh`, `INSTALL.md` |
| Disk not encrypted, so the SER5 starts by itself after a reboot or a power cut; ISO signature verified | `INSTALL.md` Phase 0, `PLAN.md` D2 and §4.8 |
| Preflight reads only, writes a report, takes one snapshot | `INSTALL.md` Phase 1 |
| SSH moves to 2222 in two runs; 22 closes in the second, made through 2222 | `INSTALL.md` Phase 2, `vars.yml` `ssh_port` |
| Keys only, only `laurent`, no root login, LAN subnet only | `INSTALL.md` Phase 2 |
| Avahi, CUPS, Bluetooth, Docker masked; root locked; autologin removed; sleep disabled | `vars.yml` `disabled_units`, `INSTALL.md` Phase 2 |
| `agent`: UID 1100, no password, no groups, no SSH | `INSTALL.md` Phase 3, `vars.yml` |
| No sudoers entry, polkit denies everything, `NoNewPrivileges` | `PLAN.md` §4.2 |
| `/home/laurent`, `/root`, `/boot` inaccessible | `PLAN.md` §4.2, `vars.yml` `agent_inaccessible_paths` |
| `MemoryMax` 60%, `CPUQuota` 800%, `TasksMax` 4096 | `vars.yml` |
| Headless Hyprland, 1920×1080, no login session | `PLAN.md` §4.3, `vars.yml` |
| Mullvad, lockdown on, IPv6 off; UID 1100 leaves on `lo` or `wg0-mullvad` only | `INSTALL.md` Phase 4, `PLAN.md` §4.2, `vars.yml` |
| Tailscale, `tag:ser5`, TCP 2222 only | `PLAN.md` §4.4, `vars.yml` |
| Why it dropped: the last daemon to connect decided the route | `PLAN.md` §4.4, "Causes of the drops". Read from Mullvad's source, not confirmed on a machine |
| The fix: a rule matching `tailscaled`'s packet mark `0x80000`, in a table loaded before the network; a watchdog every two minutes | `PLAN.md` §4.4, `vars.yml` `tailscale_fwmark` |
| Sanity check runs daily and after every update, with probes run as `agent` | `PLAN.md` §4.6, `INSTALL.md` Phase 6 |
| Log line format; `root:wheel` 0750; rotation at 5 MB; nothing leaves the box | `docs/08-agent-monitoring.md`, `files/ser5-agent-monitor.py`, `vars.yml`, `PLAN.md` §4.7 |
| Status on the end card: phases 2 to 7 written, not yet run on the machine | `README.md`, Status |

## Rebuild

From a checkout of every-frame-is-code, with `npm install` run once in its `render/` folder (Node, Google Chrome and ffmpeg required):

```bash
node render/render.mjs /path/to/this/repo/video/film.html /path/to/this/repo/video/omarchy-agent-ser5.mp4 --loudnorm
```

Opening `film.html` in Chrome plays it live: Space pauses, the arrow keys step through shots, `S` turns the sound on.
