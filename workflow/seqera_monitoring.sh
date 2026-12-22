#!/usr/bin/env bash
# Credentials stay in the owner's cluster-local private file, never a package.
wigits_seqera_credentials() {
    local secret="${MOHCC_SEQERA_ENV_FILE:-$HOME/.config/mohcc/seqera.env}"
    [[ -f "$secret" && "$(stat -c %a "$secret")" == 600 && "$(stat -c %u "$secret")" == "$(id -u)" ]] || {
        echo 'Seqera requires an owner-owned mode-600 ~/.config/mohcc/seqera.env' >&2; return 2;
    }
    # Never echo this file or run the launcher with shell tracing.
    source "$secret"
    [[ -n "${TOWER_ACCESS_TOKEN:-}" && "${TOWER_WORKSPACE_ID:-}" == 208589473373456 ]] || {
        echo 'Seqera token or approved MOHCC workspace binding is missing' >&2; return 2;
    }
    export TOWER_ACCESS_TOKEN TOWER_WORKSPACE_ID
}
