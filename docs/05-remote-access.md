# 05 — Tailscale through lockdown

Phase 5. Playbook: `playbooks/40-remote-access.yml`. Run with `./deploy.sh tailscale`.

Tailscale gives you SSH to the SER5 from anywhere, with no port opened on the router. It has to keep working under Mullvad's lockdown, across reboots, reconnects and restarts of either daemon.

## Why it used to drop

Read from the Mullvad 2026.5 source; see audit finding M3.

1. **Start order.** `mullvad-exclude` silently does nothing when the Mullvad daemon has not prepared its exclusion group yet. Since 2026.5, `tailscaled` starts first after every reboot, so it ran unexcluded.
2. **Rule order.** Mullvad adds its routing rules with no fixed priority and re-adds them on reconnect, so they land ahead of or behind Tailscale's depending on who connected last. Tailscale's own traffic was sent into the tunnel or to the network card accordingly.

## The fix

`tailscaled` marks every packet it sends with `0x80000`, and only root can set that mark. One rule in `inet ser5` matches it and applies Mullvad's two marks ([04-networking.md](04-networking.md)). The kill switch then accepts the traffic, and routing skips Mullvad's table wherever that table's rule sits.

- `tailscaled` runs as shipped. There is no wrapper and no drop-in.
- The table is loaded before the network, by a unit with no ordering on either daemon.
- Mullvad accepts the mark in every state, so tailnet SSH works when the tunnel itself is down.

## Tailscale settings

| Setting | Value | Why |
|---|---|---|
| Name | `ser5` | Takes over from the retired Debian server |
| Tag | `tag:ser5` | A tagged node's key does not expire |
| `--accept-dns` | off | Mullvad's DNS stays in charge |
| `--accept-routes` | off | No route from the tailnet is installed |
| Tailscale SSH | off | OpenSSH on 2222 is the only way in |
| Operator | unset | Changing Tailscale needs sudo |

## Tailnet policy

In the Tailscale admin console, under Access controls. Your devices may reach TCP 2222 on the SER5; the SER5 is granted nothing, so a compromise of it does not reach your other devices.

A new tailnet starts with one rule that lets every device reach every other on every port: `"src": ["*"]`, `"dst": ["*:*"]`, under `acls`. That rule has to go. While it is there, the SER5 reaches your Mac, your NAS and the rest, and they reach every port `tailscaled` answers on the SER5. The policy below replaces it; its first grant keeps your own devices reaching each other.

```json
{
  "tagOwners": {
    "tag:ser5": ["autogroup:admin"]
  },
  "grants": [
    {
      "src": ["autogroup:member"],
      "dst": ["autogroup:self"],
      "ip": ["*"]
    },
    {
      "src": ["autogroup:member"],
      "dst": ["tag:ser5"],
      "ip": ["tcp:2222"]
    }
  ]
}
```

`autogroup:self` is the devices each user owns. A device that carries a tag, or one shared from another tailnet, needs a grant of its own. Keep the other sections your policy has (`ssh`, `nodeAttrs`). Check that nothing has `tag:ser5` as a source, and nothing uses `"*"` as a destination. Create the auth key under Settings, Keys: reusable off, ephemeral off, tag `tag:ser5`.

## What limits tailnet access on the SER5

Tailscale accepts everything arriving on its interface ahead of UFW's chains (audit M2). The limit is the guard chain in `inet ser5`: SSH and ping in, the rest dropped. The UFW rule for 2222 on `tailscale0` is kept so access does not depend on Tailscale's own rule.

The guard chain is not the whole limit. `tailscaled` answers one port itself, its peer API, before the packet reaches the kernel, so no firewall rule on the SER5 sees it. The tailnet policy does not close it either. Measured with Tailscale 1.104 and a policy that grants only TCP 2222: a device allowed to reach the SER5 still connects to that port, gets a greeting page, and is refused the rest (file transfer, DNS and the debug pages answer 403). The port number changes when `tailscaled` restarts.

What the policy does settle is which devices reach the SER5 at all, and that the SER5 reaches none of them. The sanity check reads the policy as `tailscaled` received it and fails when peers may reach anything but port 2222.

## The watchdog

`ser5-net-watchdog.timer` runs every two minutes.

| Check | If it fails |
|---|---|
| `inet ser5` is loaded | Reloads it |
| Mullvad's table accepts the mark | Logs an error once an hour; it cannot repair this |
| `tailscaled` is connected | After three failures in a row, restarts it. If it needs a login, says so and does not restart |
| The names in `watchdog_dns_names` resolve, asked past the local cache while the tunnel is up | Logs one `WARN` line when a name stops resolving and one `INFO` line when it resolves again; it cannot repair this ([04-networking.md](04-networking.md), "DNS") |

Each repair is one `ACTION` line. The target is none: the sanity check reports the count, and the names that stopped resolving in the last 24 hours.

**On the SER5:**

```bash
cat /var/log/ser5/net-watchdog.log
```

## Acceptance test

Run it from a Mac that is off the LAN, for example on a phone hotspot. It is the test for whether the fix holds; INSTALL.md has the steps.

| # | Action on the SER5 | Must hold |
|---|---|---|
| 1 | Five reboots in a row, started over SSH, with nobody at the SER5 | `ssh ser5` answers within three minutes each time |
| 2 | `mullvad reconnect`, five times | An SSH session opened before stays up or reconnects at once |
| 3 | Restart `mullvad-daemon`, then `tailscaled`; then the other order | Same |
| 4 | `mullvad disconnect` with lockdown on | `ssh ser5` still works; the SER5 has no internet |
| 5 | Unplug the network for one minute | Recovers alone |
| 6 | From the Mac, probe another port on the SER5's tailnet address; from the SER5, ping the Mac's tailnet address | No answer either way. The one exception is the port `tailscaled` itself listens on (`ss -ltn` on the SER5 shows it): it answers with a greeting page and nothing else |
| 7 | As `agent`, reach a tailnet address | Refused |
| 8 | Leave it for 24 hours | The watchdog log shows no `ACTION` |
| 9 | `omarchy update` and reboot | Line 1 again |
| 10 | Pull the power cable, wait ten seconds, plug it back | The SER5 starts by itself; line 1 again |

Record `ip rule` at each step. Both orders of the Mullvad and Tailscale rules should appear at least once; that is the proof the fix does not depend on the order.

If your Mac runs the Mullvad app, connect it and check `ssh ser5` from there too. A drop there is the Mac's kill switch, not the SER5.

## If the SER5 drops off the tailnet

1. Reach it over the LAN: `ssh -p 2222 laurent@<LAN-IP>` with the Proton Pass key options from INSTALL.md.
2. **On the SER5:** `sudo ser5-sanity-check` and read the Tailscale and watchdog sections.
3. **On the SER5:** `tailscale status`, `mullvad status`, `ip rule`.
