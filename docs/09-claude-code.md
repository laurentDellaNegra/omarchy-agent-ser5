# 09 — Claude Code for the agent

Phase 8. Playbook: `playbooks/70-claude-code.yml`. Run with `./deploy.sh claude`.

Claude Code runs as `agent`, inside its sandbox, and you drive it from the Claude app on a phone or from claude.ai/code. The Mac is not needed for that.

## What it sets up

| Item | Setting |
|---|---|
| Package | `claude-code` from Omarchy's repository. The program belongs to root, so `agent` cannot replace it. Its version changes only when you update the system |
| Managed settings | `/etc/claude-code/managed-settings.json`, from `claude_code_managed_settings` in `vars.yml`. It outranks what a user sets, `agent` cannot edit it, and it applies to every account |
| Service | `ser5-claude-remote.service`, a unit of the agent's own systemd manager. It starts at boot with nobody logged in and restarts by itself |
| Folder | `/home/agent/work`: sessions start there |
| Browser | Playwright MCP at the version in `vars.yml`, installed by root in `/usr/local/lib/ser5/playwright-mcp`. It drives the machine's Chromium on the agent's virtual display |
| MCP servers | `/etc/claude-code/managed-mcp.json`, from `claude_code_mcp_servers` in `vars.yml`: the only ones Claude Code uses |
| Rules | `/etc/claude-code/CLAUDE.md`, from `files/claude-code-CLAUDE.md`: read at the start of every session |
| GitHub | The `github-cli` package (`gh`) and the agent's Git identity, from `claude_code_git_name` and `claude_code_git_email`. The token is entered by hand |

The managed settings switch off Claude Code's self-update, its usage statistics and its crash reports, ask before each action, remove the mode that allows everything, and keep Claude Code's own name and session links out of commits and pull requests.

The rules file tells Claude to commit and push only when asked, to open a pull request instead of pushing to the default branch, and to keep secrets off command lines. They are instructions it reads, not a control: what `agent` cannot do is set by its confinement and by what its token allows.

Remote Control makes outbound connections only, through Mullvad like everything `agent` does. Nothing listens on the SER5 and the firewall is unchanged. Phase 7 records what Claude Code runs and connects to.

## What it cannot be made to do

Claude Code has the rights of `agent` and no more: no `sudo`, no package installation, no Docker or Podman, no route to the LAN or the tailnet, no access to `/home/laurent`. It cannot administer the SER5; that stays with `laurent`, by hand.

## Every day

Open the Claude app, or claude.ai/code, and pick `ser5`. Start a session or return to one, and approve the actions Claude asks about. Closing the app does not stop the work.

Remote Control stops by itself after about ten minutes without network; the service starts it again. After the SER5 restarts, the service comes back by itself; whether an open conversation survives a restart of the machine is not documented by Anthropic, the files always do.

## The login

Remote Control needs a login to claude.ai with a subscription. It is made once, by hand, as `agent`, and it expires: the sanity check warns when Claude Code no longer reports a login.

**On the SER5**, to log in again:

```bash
sudo ser5-agent-shell
```

```bash
cd ~/work && claude
```

Type `/login`, open the address it shows in a browser on the Mac, paste the code back, then `/exit` and `exit`. The service picks the new login up at its next restart:

```bash
sudo ser5-agent-run systemctl --user restart ser5-claude-remote.service
```

Your claude.ai account is now a way into the `agent` account. Protect it with two-factor authentication. In the Remote Control settings of claude.ai, "Trusted devices" limits it to devices you enrolled.

## Claude Code's own sandbox

`/sandbox`, in a session, runs each command in a bubblewrap sandbox: it writes only inside the session's folder and reaches only the domains you allow. It is not forced by the managed settings; it is a choice per folder.

| Mode | Effect |
|---|---|
| No sandbox | Each command asks for your approval and then runs with all of the agent's rights |
| Sandbox, regular permissions | The same questions; commands run confined |
| Sandbox, auto-allow | Commands that fit in the sandbox run without asking |

The agent's confinement protects the machine from `agent`. This sandbox protects what `agent` holds, its logins and tokens, from one command gone wrong. Two settings were removed from `agent_sandbox` so that it can start; `vars.yml` says why.

## The browser

Ask Claude, in a session, to open a page: it starts Chromium on the agent's virtual display and clicks, types and reads there through Playwright MCP. Each of its tools asks for your approval the first time.

To watch, or to step in for a CAPTCHA or a sign-in, open the display from the Mac over VNC ([03-agent-display.md](03-agent-display.md)). Claude does not solve CAPTCHAs, and Mullvad's addresses meet many.

| Item | Setting |
|---|---|
| Program | `@playwright/mcp`, installed from npm by root with `--ignore-scripts`. `agent` cannot change it, and it does not update itself: change `claude_code_playwright_version` and deploy |
| Browser | `/usr/bin/chromium`, the system package, with Chromium's own sandbox on. No browser is downloaded |
| Profile | `/home/agent/.config/ser5-playwright`, apart from the agent's everyday Chromium profile. Cookies and sign-ins made there stay there |
| Files it saves | `/home/agent/work/.playwright-mcp` |

The MCP server runs outside Claude Code's `/sandbox`, with all of the agent's rights, and its browser reaches the whole internet through Mullvad. A page can carry text written to mislead Claude: sign this browser in only to accounts made for the agent, and add each to the list below.

While `/etc/claude-code/managed-mcp.json` exists, no other MCP server can be added, from a session or with `claude mcp add`, by any account on the machine. To add one, put it in `claude_code_mcp_servers` and deploy. To do without the browser, empty `claude_code_playwright_version` and remove `playwright` from that list.

## GitHub

`agent` reaches GitHub with a fine-grained personal access token of your account, held by `gh`, which also answers Git's password question for `https://github.com` addresses.

Make the token on github.com: Settings, Developer settings, Personal access tokens, Fine-grained tokens.

| Field | Value |
|---|---|
| Expiration | 90 days or less |
| Repository access | Only select repositories: the ones `agent` works on |
| Contents | Read and write |
| Pull requests | Read and write |
| Metadata | Read-only; GitHub adds it |
| Everything else | No access. Without "Workflows", GitHub refuses a push that changes a GitHub Actions file, which keeps the secrets of your pipelines out of reach |

Anything running as `agent` can read the token. It can then read and change the selected repositories and nothing else. Review the pull requests before merging, and protect the default branch on GitHub where your plan allows it.

**On the SER5**, to enter or replace the token. Type the command exactly as it is, with nothing after it: a token written on the command line is refused, and Phase 7 has by then recorded it, so revoke it.

```bash
sudo ser5-agent-shell
```

```bash
gh auth login --hostname github.com --git-protocol https --insecure-storage
```

`gh` asks how to authenticate: choose "Paste an authentication token", paste the token at its prompt, where it is not shown, and press Enter. Answer yes if it offers to authenticate Git. `--insecure-storage` writes the token to `~/.config/gh/hosts.yml`, readable by `agent` alone: there is no keyring in the agent's session to unlock.

```bash
gh auth setup-git
```

```bash
gh auth status
```

The sanity check warns when GitHub no longer accepts the token. To add a repository, edit the token on github.com; nothing changes on the SER5.

## Credentials `agent` holds

Keep this list current. Everything on it must be revocable by itself.

| Credential | Where | How to revoke |
|---|---|---|
| Login to claude.ai | `/home/agent/.claude/.credentials.json` | claude.ai, Settings: log out of all sessions. On the SER5: `sudo ser5-agent-run claude auth logout` |
| GitHub token, fine-grained, for selected repositories | `/home/agent/.config/gh/hosts.yml` | github.com, Settings, Developer settings, Fine-grained tokens: revoke it. On the SER5: `sudo ser5-agent-run gh auth logout --hostname github.com` |
| Sign-ins made in the browser Claude drives | `/home/agent/.config/ser5-playwright` | On each site, end its sessions. On the SER5, delete the folder |

Never give `agent` your own SSH key or a token for all your repositories.

## Everyday commands

**On the SER5:**

```bash
sudo ser5-agent-run systemctl --user status ser5-claude-remote.service
```

```bash
sudo journalctl _UID=1100 _SYSTEMD_USER_UNIT=ser5-claude-remote.service -n 50
```

```bash
sudo ser5-agent-report --hours 24
```

To stop Remote Control until the next start of the machine:

```bash
sudo ser5-agent-run systemctl --user stop ser5-claude-remote.service
```

To remove it for good, uninstall the package and delete `/etc/systemd/user/ser5-claude-remote.service`, its link in `default.target.wants`, and `/etc/ser5/phases/claude`.

## Left out: the Claude extension for Chrome

Decided on 2026-12-05. The extension has to be signed in to claude.ai inside the agent's browser, and that web session opens the whole account, every conversation included, where Claude Code's own login only starts sessions. It would sit in the agent's profile, readable by anything running as `agent`. Playwright MCP already opens, clicks, fills and reads.

If a site ever needs it: the browser must already be running, since Claude Code does not start it; Anthropic names Chrome and Edge, not Chromium; and the Remote Control server takes `--chrome`. The managed settings already allow the extension next to the MCP list (`allowClaudeInChromeWithManagedMcp`), which installs nothing.
