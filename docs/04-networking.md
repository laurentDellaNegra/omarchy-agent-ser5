# 04 — Mullvad and the firewall table

Phase 4. Playbook: `playbooks/30-vpn.yml`. Run with `./deploy.sh vpn`.

All outbound traffic leaves through Mullvad, and nothing leaves when the tunnel is down.

## What it sets up

| Item | Setting |
|---|---|
| Package | `mullvad-vpn-daemon` from Arch `extra`: daemon and CLI, no desktop app, no AUR |
| Tunnel | Connects at boot (`auto-connect`), lockdown on, local network allowed so LAN SSH keeps working |
| DNS | The servers in `mullvad_dns_servers` (Quad9), asked through the tunnel; see "DNS" below |
| Control socket | Restricted to `wheel`. `agent` cannot read the account number or switch the VPN off (audit M1) |
| `mullvad-exclude` | Mode `4750 root:wheel`, kept that way after upgrades by a pacman hook. Nothing here uses it |
| IPv6 | Off for the machine, on for loopback: a sysctl file, and `ipv6.method disabled` in every Wi-Fi and cable profile of NetworkManager |
| Firewall table | `inet ser5`, loaded before the network by `ser5-firewall.service` |

The sysctl file alone does not keep IPv6 off. NetworkManager turns it back on for each interface it brings up, unless the connection profile says `disabled`, and it has no machine-wide default for that. The playbook therefore sets every existing Wi-Fi and cable profile. A profile added later, such as another Wi-Fi network, gets IPv6 again until `./deploy.sh vpn` is run; the sanity check fails as soon as an interface other than loopback has an IPv6 address.

The playbook connects first, checks that LAN SSH still answers from the Mac, and only then turns lockdown on. It ends by asking Mullvad's check service where traffic leaves from, once as root and once as `agent`.

## Firewall layers

| Layer | Owner | Role |
|---|---|---|
| UFW | Omarchy | Default-deny inbound; SSH from the LAN subnet, and from the tailnet interface |
| `inet mullvad` | Mullvad daemon | Kill switch |
| Tailscale's chains | `tailscaled` | Its own traffic |
| `inet ser5` | This repository | The four jobs below |

`/etc/ser5/ser5.nft` holds constants only. It does not depend on Mullvad or Tailscale running, or on which started first.

1. **Guard.** On the tailnet interface: established traffic, TCP 2222 and ping are accepted, the rest dropped. A drop is final whatever another table accepts.
2. **Bridge in.** Traffic arriving from the tailnet gets the mark Mullvad's kill switch accepts.
3. **Bridge out.** Replies to the tailnet, and `tailscaled`'s own traffic, get that mark and the one that makes routing skip Mullvad's table.
4. **Agent egress.** Packets from UID 1100 may leave on loopback or `wg0-mullvad` only. This holds when Mullvad is disconnected and when lockdown is off. One exception makes the tunnel work at all: kernel WireGuard keeps the sending socket on the encrypted packet, so the agent's traffic leaves towards the relay still carrying UID 1100. Those packets are UDP and carry Mullvad's routing mark, which WireGuard sets and the agent cannot; the rule accepts exactly that.

The agent rules also log: one line per new connection (`ser5-agent-conn:`) and one per refused packet (`ser5-agent-drop:`), both rate limited. Phase 7 reads them.

`nftables.service` stays disabled. It would load Arch's sample ruleset, and flush every table, Mullvad's included, when stopped.

## The two marks

Mullvad documents two marks for manual split tunnelling:

| Mark | Value | Effect |
|---|---|---|
| Connection mark | `0x00000f41` | The kill switch accepts the connection, in every state including "blocked" |
| Packet mark | `0x6d6f6c65` | Routing skips Mullvad's table |

They are an interface Mullvad publishes, unlike the internals of `mullvad-exclude`. The watchdog and the sanity check verify that Mullvad's table still accepts the first one.

## DNS

`systemd-resolved` resolves every name, for `agent` too, and asks the servers in `mullvad_dns_servers` through the tunnel. Mullvad's firewall refuses DNS to any other server.

Mullvad's own resolver, on the relay at `10.64.0.1`, was the setting until 2026-12-12. That day it answered SERVFAIL for whole domains, for minutes at a time and on two relays, while the tunnel lost no packet. Claude Code then stops with `ENOTFOUND` while `ping google.com` still works, which looks like a fault of the machine and is not.

| `mullvad_dns_servers` | What it means |
|---|---|
| `9.9.9.9`, `149.112.112.112` (the setting) | Quad9, independent of the relay. It sees the queries, arriving from Mullvad's exit address, and refuses names known for malware |
| `9.9.9.10`, `149.112.112.10` | Quad9 again, refusing nothing |
| `[]` | Mullvad's own resolver. Queries stay on the relay, and so does a fault of its resolver |

After a change, run `./deploy.sh vpn`. The sanity check fails when Mullvad's setting and `vars.yml` differ.

The watchdog looks up the names in `watchdog_dns_names` every two minutes and logs the ones that stop resolving ([05-remote-access.md](05-remote-access.md)). When a program cannot find a host, **on the SER5:**

```bash
grep DNS: /var/log/ser5/net-watchdog.log
```

```bash
mullvad dns get
```

```bash
mullvad reconnect
```

The last command moves to another relay, which helps when the fault is on the relay.

## Everyday commands

**On the SER5:**

```bash
mullvad status
```

```bash
sudo nft list table inet ser5
```

```bash
sudo systemctl reload ser5-firewall
```

## Recovery

Lockdown blocks everything except the LAN and the tailnet when the tunnel is down. If Mullvad cannot connect (expired account, relay trouble), the SER5 has no internet but you still reach it.

**On the SER5**, at its own screen or over LAN SSH, to get internet back without the VPN:

```bash
sudo mullvad lockdown-mode set off
```

```bash
sudo mullvad disconnect
```

`agent` stays offline in that state: its firewall rule only allows the tunnel. Turn both back on afterwards:

```bash
sudo mullvad connect
```

```bash
sudo mullvad lockdown-mode set on
```

## If the Mullvad app's marks ever stop working

The fallback is a Mullvad WireGuard configuration on the kernel driver, with routing rules at fixed priorities and a kill switch in `inet ser5`. It costs automatic relay failover, key rotation and the `mullvad` CLI, so it is not built until the acceptance test of Phase 5 says it is needed.
