#!/usr/bin/env bash
set -euo pipefail

# Static checks that need no target machine.
# Always runs: shell syntax, Ansible syntax, the agent monitor's unit tests.
# Runs when installed: shellcheck, yamllint, ansible-lint.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.."

status=0
run() {
    echo "==> $*"
    "$@" || status=1
}
optional() {
    if command -v "$1" >/dev/null 2>&1; then
        run "$@"
    else
        echo "==> skipped: $1 is not installed"
    fi
}

scripts=(deploy.sh tests/lint.sh)
shopt -s nullglob
playbooks=(playbooks/[0-9]*.yml)

for script in "${scripts[@]}"; do
    run bash -n "$script"
done

for playbook in "${playbooks[@]}"; do
    run ansible-playbook --syntax-check -e @vars.yml "$playbook"
done

run python3 -m py_compile files/ser5-agent-monitor.py
run python3 tests/test_agent_monitor.py

optional shellcheck "${scripts[@]}"
optional yamllint -d '{extends: default, rules: {line-length: disable}}' vars.yml inventory.yml playbooks
optional ansible-lint "${playbooks[@]}"

if [[ $status -ne 0 ]]; then
    echo "==> FAILED"
    exit 1
fi
echo "==> OK"
