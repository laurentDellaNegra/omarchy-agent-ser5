# 03 — The agent's virtual display

Phase 3, second half. Playbook: `playbooks/25-agent-display.yml`. Run with `./deploy.sh agent`.

The agent has to drive a browser and graphical applications. It gets a display that exists only in memory: a display server with no screen attached.

## What runs

`ser5-agent-display.service` is a unit of the agent's own systemd manager. It starts at boot through lingering, with nobody logged in. Applications the agent starts open there.

It is not a login. It uses no virtual terminal and receives no keyboard, mouse, audio, camera or USB device. There is nothing to lock, `agent` needs no password, and Omarchy's login screen and your desktop are untouched.

The unit files are in `/etc/systemd/user`, owned by root, with `ConditionUser=agent`: your own session skips them and the agent cannot edit them.

## Backends

`agent_display_backend` in `vars.yml`.

| Value | What it is | New packages |
|---|---|---|
| `xvfb` (used) | A virtual X server on display `:99` | `xorg-server-xvfb` |
| `hyprland` | Hyprland with a ten-line configuration of its own, `/etc/ser5/agent-display/hyprland.lua`. None of Omarchy's desktop is loaded | None |

`xvfb` is what most computer-use tooling expects (`xdotool`, X11 screenshots).

`hyprland` does not start with Hyprland 0.56 (validation V4, 2026-12-04). It asks Aquamarine for a headless backend, which has no GPU of its own and borrows the DRM backend's; the DRM backend needs an active session on the physical seat, which `agent` does not have and must not get. Nothing then can allocate a buffer, and Hyprland aborts with `CBackend::create() failed!`. The variable `HYPRLAND_HEADLESS_ONLY` this backend relied on is gone, and upstream still marks a headless-only mode as a to-do. The backend stays in the playbook for a later release that brings it back.

Rendering uses the GPU through its render node, which any local user may open; no device group is given to `agent`. Set `agent_display_software_rendering: true` to render on the CPU.

## Using it

The display's address is published to every unit of the agent's manager, so a command run with `ser5-agent-run` or in `ser5-agent-shell` opens on it without further setup.

**On the SER5**, start a browser as `agent`:

```bash
sudo ser5-agent-run chromium https://example.org
```

**On the SER5**, in a second terminal, take a screenshot of the virtual display into your own folder:

```bash
sudo ser5-agent-run import -window root png:- > ~/agent-screen.png
```

A browser that is only automated, never looked at, does not need the display at all: `chromium --headless=new`.

The agent's Chromium reads its flags from `~/.config/chromium-flags.conf` in the agent's home, written from `agent_chromium_flags` in `vars.yml`. The default, `--password-store=basic`, keeps it off the GNOME keyring: nobody is there to unlock it, and its unlock prompt crashed inside the agent's sandbox on 2026-12-04. There is no window manager on `xvfb`, so add `--start-maximized` when starting it by hand.

## Watching and taking over

From the Mac, you can see the agent's display and use it with your own mouse and keyboard: VNC sends input as well as the picture. This is how you step in when the agent is stuck on something only a person should handle, such as a CAPTCHA, a sign-in or a second-factor prompt. Then you leave the agent to carry on. What you do in its browser stays in its profile, cookies included.

On in this repository's `vars.yml`. The settings it needs:

```yaml
ssh_allow_tcp_forwarding: "local"
ssh_permit_open: "127.0.0.1:5900"
agent_display_vnc: true
```

After changing any of them, **on the Mac**:

```bash
./deploy.sh core
```

```bash
./deploy.sh agent
```

This installs one package on the SER5: `wayvnc` for the `hyprland` backend, `x11vnc` for `xvfb`. The VNC server listens on `127.0.0.1:5900`. You reach it through SSH, from home or through Tailscale.

It asks for a password, because macOS Screen Sharing cannot connect to a VNC server that asks for none: it loops on its own password prompt (found on 2026-12-04). The deployment makes an 8-character password on the SER5, once, in `/etc/ser5/agent-vnc/password` (root, group `agent`, mode 0640), and `x11vnc` reads it with `-passwdfile`. Print it on the SER5 with `sudo cat /etc/ser5/agent-vnc/password`. It adds nothing to the SSH tunnel's protection, since `agent` controls the display and can read the file; it is there for the Mac's built-in client. Delete the file and run `./deploy.sh agent` to make a new one.

**On the Mac**, leave this running. It maps the SER5's port 5900 to 5901 on the Mac, because macOS Screen Sharing refuses its own port 5900. `ser5` is the tailnet alias in `~/.ssh/config`; on the LAN, use `-p 2222` with the address and options of INSTALL.md instead:

```bash
ssh -N -L 5901:127.0.0.1:5900 ser5
```

Then, **on the Mac**:

```bash
open vnc://127.0.0.1:5901
```

A loopback port is open to every local user. The only ones are you and `agent`, and `agent` already controls this display, so reaching the port gives it nothing more. The sanity check fails if the server listens anywhere other than loopback.

Not yet tried on the machine: that `wayvnc` sends the picture and passes your input through on a Hyprland running with no screen. If it does not, switch to the `xvfb` backend, which uses `x11vnc`.

### What you type there, the agent can read

The browser is the agent's. It can take screenshots, read its own profile and cookies, log keystrokes and draw a page that only looks like a sign-in. Treat anything you enter there as given to the agent:

- Sign in only to accounts made for the agent, never to your own, and never to an account that unlocks others (your main email, a password manager, a bank).
- Do not paste a password you use anywhere else.

### Expect more CAPTCHAs

All of the agent's traffic leaves through Mullvad. Many sites treat VPN addresses as suspect and ask for a CAPTCHA, or block them outright, more often than they would at home.

Nothing in Phases 1 to 7 tells you that the agent is stuck. Raising that signal, a notification for example, belongs to the workload, in Phase 8.

## Not included

The Omarchy desktop for `agent`: bar, menus, theme. Tools that click and type for the agent (a Wayland or X11 automation tool) come with the workload, in Phase 8.
