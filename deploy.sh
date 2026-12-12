#!/usr/bin/env bash
set -euo pipefail

# Hardened Omarchy on the SER5 — run one deployment phase.
#
# Usage: ./deploy.sh <phase> [--check]
#
# Set once per terminal, on the Mac:
#   export SER5_IP=<LAN-IP>        the SER5's address on the LAN
#   export SER5_SSH_PORT=<port>    only once SSH has left port 22
#
# Phases, in order (see PLAN.md section 6 and INSTALL.md):
#   preflight   read-only checks, local report, one baseline snapshot
#   core        SSH, firewall, services, root, sysctl; run it twice
#   agent       restricted user, sandbox, virtual display
#   vpn         Mullvad with lockdown, firewall table; asks for the account number
#   tailscale   Tailscale through lockdown, watchdog; asks for an auth key
#   verify      schedules the sanity check: daily, after starts and updates
#   monitor     agent audit rules, notification log, report command
#   claude      Claude Code for the agent, with Remote Control; run it again
#               after the login to claude.ai
#
# --check   dry run, for preflight, core and verify. For preflight it runs
#           every probe and skips the snapshot.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

usage() {
    sed -n '4,25p' "$0" | sed 's/^# \{0,1\}//'
}

if [[ $# -lt 1 || $# -gt 2 ]]; then
    usage >&2
    exit 1
fi

PHASE="$1"
CHECK_FLAG=""
if [[ $# -eq 2 ]]; then
    if [[ "$2" != "--check" ]]; then
        echo "ERROR: Unknown argument: $2" >&2
        usage >&2
        exit 1
    fi
    CHECK_FLAG="--check"
fi

SSH_PORT_CONFIG="$(awk -F: '$1 == "ssh_port" { value=$2; sub(/#.*/, "", value); gsub(/^[[:space:]]+|[[:space:]]+$/, "", value); print value; exit }' vars.yml)"
ON_FINAL_PORT=false
if [[ "${SER5_SSH_PORT:-22}" == "$SSH_PORT_CONFIG" ]]; then
    ON_FINAL_PORT=true
fi

# Phases after core run through the final SSH port only.
require_final_port() {
    if [[ "$ON_FINAL_PORT" != "true" ]]; then
        echo "ERROR: Phase '$PHASE' runs after the SSH move, through port ${SSH_PORT_CONFIG}." >&2
        echo "Finish both core runs, then set the port in this terminal and run the command again:" >&2
        echo "    export SER5_SSH_PORT=${SSH_PORT_CONFIG}" >&2
        exit 1
    fi
}

# Phases that install and log in to a VPN cannot be simulated.
refuse_check() {
    if [[ -n "$CHECK_FLAG" ]]; then
        echo "ERROR: Phase '$PHASE' has no dry run: it depends on packages and logins that do not exist yet." >&2
        exit 1
    fi
}

# Asks for a secret without showing it. An empty answer is allowed.
read_secret() {
    local prompt="$1" value=""
    read -rsp "$prompt: " value || true
    printf '\n' >&2
    printf '%s' "$value"
}

EXTRA_ARGS=()
case "$PHASE" in
    preflight)
        PLAYBOOKS=(playbooks/00-preflight.yml)
        ;;
    core)
        PLAYBOOKS=(playbooks/10-system-hardening.yml)
        # The sanity check expects the finished state, so it waits for the second run.
        if [[ "$ON_FINAL_PORT" == "true" ]]; then
            PLAYBOOKS+=(playbooks/50-sanity-check.yml)
        fi
        ;;
    agent)
        require_final_port
        refuse_check
        PLAYBOOKS=(playbooks/20-agent-user.yml playbooks/25-agent-display.yml playbooks/50-sanity-check.yml)
        ;;
    vpn)
        require_final_port
        refuse_check
        PLAYBOOKS=(playbooks/30-vpn.yml playbooks/50-sanity-check.yml)
        ;;
    tailscale)
        require_final_port
        refuse_check
        PLAYBOOKS=(playbooks/40-remote-access.yml playbooks/50-sanity-check.yml)
        ;;
    verify)
        require_final_port
        PLAYBOOKS=(playbooks/50-sanity-check.yml)
        EXTRA_ARGS=(-e sanity_schedule=true)
        ;;
    monitor)
        require_final_port
        refuse_check
        PLAYBOOKS=(playbooks/60-agent-monitoring.yml playbooks/50-sanity-check.yml)
        ;;
    claude)
        require_final_port
        refuse_check
        PLAYBOOKS=(playbooks/70-claude-code.yml playbooks/50-sanity-check.yml)
        ;;
    -h | --help)
        usage
        exit 0
        ;;
    *)
        echo "ERROR: Unknown phase: $PHASE" >&2
        usage >&2
        exit 1
        ;;
esac

if [[ -z "${SER5_IP:-}" ]]; then
    echo "ERROR: SER5_IP is not set." >&2
    echo "Set it once in this terminal, then run the command again:" >&2
    echo "    export SER5_IP=<LAN-IP>" >&2
    exit 1
fi

# Secrets are asked for here, passed to Ansible in its environment only, and
# never written to a file on the Mac.
case "$PHASE" in
    vpn)
        if [[ -z "${MULLVAD_ACCOUNT_NUMBER:-}" ]]; then
            MULLVAD_ACCOUNT_NUMBER="$(read_secret "Mullvad account number (leave empty if the SER5 is already logged in)")"
        fi
        export MULLVAD_ACCOUNT_NUMBER
        ;;
    tailscale)
        if [[ -z "${TAILSCALE_AUTH_KEY:-}" ]]; then
            TAILSCALE_AUTH_KEY="$(read_secret "Tailscale auth key (leave empty if the SER5 is already logged in)")"
        fi
        export TAILSCALE_AUTH_KEY
        ;;
esac

BECOME_ARGS=("--ask-become-pass")
if [[ -n "${ANSIBLE_BECOME_PASSWORD_FILE:-}" ]]; then
    BECOME_ARGS=("--become-password-file" "$ANSIBLE_BECOME_PASSWORD_FILE")
fi

echo "==> Phase:  $PHASE"
echo "==> Target: ${SER5_IP}:${SER5_SSH_PORT:-22}"
if [[ -n "$CHECK_FLAG" ]]; then
    echo "==> Dry run mode"
fi

ANSIBLE_ARGS=("${BECOME_ARGS[@]}" "${PLAYBOOKS[@]}" -e @vars.yml)
if [[ ${#EXTRA_ARGS[@]} -gt 0 ]]; then
    ANSIBLE_ARGS+=("${EXTRA_ARGS[@]}")
fi
if [[ -n "$CHECK_FLAG" ]]; then
    ANSIBLE_ARGS+=("$CHECK_FLAG")
fi

ansible-playbook "${ANSIBLE_ARGS[@]}"

echo ""
case "$PHASE" in
    preflight)
        echo "==> Preflight complete. The report is in reports/."
        echo "    Compare it with docs/00-security-audit.md before the core phase."
        ;;
    core)
        if [[ -n "$CHECK_FLAG" ]]; then
            echo "==> Core dry run complete. Nothing was changed."
        elif [[ "$ON_FINAL_PORT" == "true" ]]; then
            echo "==> Core hardening is complete on port ${SSH_PORT_CONFIG}."
            echo "    1. Review every [FAIL] and [WARN] in the report above."
            echo "    2. Reboot the SER5, log in at its own screen, then run ON THE SER5:"
            echo "       sudo ser5-sanity-check"
        else
            echo "==> First core run done. The SSH move is NOT finished."
            echo "    sshd now listens on ${SER5_SSH_PORT:-22} and on ${SSH_PORT_CONFIG}."
            echo "    1. Keep this terminal and the SER5's own screen available."
            echo "    2. ON THE MAC, in a new terminal, open a session on the new port (Proton Pass key):"
            echo "       ssh -p ${SSH_PORT_CONFIG} -o IdentityAgent=~/.ssh/proton-pass-ssh-agent.sock -o IdentityFile=~/.ssh/public-keys/proton-client.pub -o IdentitiesOnly=yes laurent@${SER5_IP}"
            echo "    3. Then, ON THE MAC, in this terminal, switch to the new port and run the second"
            echo "       core deployment, which closes port ${SER5_SSH_PORT:-22}:"
            echo "       export SER5_SSH_PORT=${SSH_PORT_CONFIG}"
            echo "       ./deploy.sh core"
        fi
        ;;
    agent)
        echo "==> The agent user and its virtual display are set up."
        echo "    1. Review every [FAIL] and [WARN] in the report above."
        echo "    2. To open a terminal as the agent, ON THE SER5 (or over SSH):"
        echo "       sudo ser5-agent-shell"
        echo "    3. Reboot the SER5 and, without logging in at its screen, check over SSH"
        echo "       that the display came up by itself. ON THE SER5:"
        echo "       sudo ser5-sanity-check"
        ;;
    vpn)
        echo "==> Mullvad is connected with lockdown on."
        echo "    1. ON THE MAC, in a new terminal, confirm LAN SSH still works:"
        echo "       ssh -p ${SSH_PORT_CONFIG} -o IdentityAgent=~/.ssh/proton-pass-ssh-agent.sock -o IdentityFile=~/.ssh/public-keys/proton-client.pub -o IdentitiesOnly=yes laurent@${SER5_IP}"
        echo "    2. Reboot the SER5 and run ON THE SER5: sudo ser5-sanity-check"
        echo "    If SSH is lost, the way back is the SER5's own screen: sudo mullvad lockdown-mode set off"
        ;;
    tailscale)
        echo "==> Tailscale is up through Mullvad's lockdown."
        echo "    1. In the Tailscale admin console, check the machine is named and tagged as shown above."
        echo "    2. ON THE MAC, replace the trusted host key for ser5 (INSTALL.md, Phase 5), then: ssh ser5"
        echo "    3. Run the acceptance test in INSTALL.md from a network other than the LAN."
        ;;
    verify)
        if [[ -n "$CHECK_FLAG" ]]; then
            echo "==> Verify dry run complete. Nothing was changed."
        else
            echo "==> The sanity check now runs daily, after every start, and five minutes after every package update."
            echo "    Its last report, ON THE SER5: cat /var/log/ser5/sanity-latest.txt"
        fi
        ;;
    monitor)
        echo "==> Agent monitoring is on."
        echo "    Notifications, ON THE SER5:  tail -f /var/log/ser5/agent-notify.log"
        echo "    Summary of the last day:     sudo ser5-agent-report"
        ;;
    claude)
        echo "==> Claude Code is set up for the agent."
        echo "    1. Review every [FAIL] and [WARN] in the report above."
        echo "    2. If the report says the agent is not logged in to claude.ai, do the login"
        echo "       by hand (INSTALL.md, Phase 8), then run ./deploy.sh claude again."
        echo "    3. Otherwise open the Claude app or claude.ai/code and pick the SER5."
        ;;
esac
