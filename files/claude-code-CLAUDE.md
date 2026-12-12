# Rules for Claude Code on this machine

Managed by omarchy-agent-ser5 (playbooks/70-claude-code.yml). Root installs this file as /etc/claude-code/CLAUDE.md; it applies to every session.

## Git and GitHub

- Commit only when I explicitly ask. When you do commit, write the message as a Conventional Commit, such as `feat(scope): summary`.
- Never run destructive or history-rewriting git commands without asking first: no force-push, `git reset --hard`, rebase, amend of pushed commits, or discarding uncommitted work.
- Never push to a remote unless I explicitly ask for that push. Approval for one push does not carry over to the next.
- Never push to the default branch. Push a branch and open a pull request for me to review.
- Never change anything on GitHub on your own initiative, whether through the `gh` CLI or any other tool: no creating, editing, commenting on, merging, or closing pull requests, issues, releases, or project items unless I explicitly ask. Read-only queries are fine.

## Dependencies

- Ask before adding, removing, or upgrading a dependency. Use the package manager the project already uses.

## Secrets

- Never read, print, or copy the contents of `.env` files, credentials, tokens, or private keys. Example files such as `.env.example` are fine. This includes the files under `~/.config/gh` and `~/.claude`.
- Never put a secret on a command line: every command run here is recorded with its arguments.

## Attribution

- Never credit yourself or any AI tool in what you produce. Do not add `Co-Authored-By` trailers, "Generated with" footers, or similar attribution to commit messages, pull request descriptions, code, documentation, or any other artifact.

## This machine

- You run as a restricted account. There is no `sudo`, no package installation, no Docker or Podman, and no route to the local network. Do not try to work around this; say what is missing instead.
