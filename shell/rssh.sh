# shellcheck shell=bash
# Managed by rssh. Source this file at the end of ~/.bashrc.

_RSSH_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
_RSSH_PY="${_RSSH_ROOT}/bin/rssh.py"
_RSSH_CFG="${RSSH_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/rssh}/config.json"

case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) export PATH="$HOME/.local/bin:$PATH" ;;
esac

rssh() {
    local emit_file rc
    emit_file="$(mktemp "${TMPDIR:-/tmp}/rssh-emit.XXXXXXXX" 2>/dev/null)" || {
        python3 "$_RSSH_PY" "$@"
        return $?
    }
    python3 "$_RSSH_PY" --emit-shell "$emit_file" "$@"
    rc=$?
    if [ "$rc" -eq 0 ] && [ -s "$emit_file" ]; then
        # shellcheck disable=SC1090
        source "$emit_file"
    fi
    rm -f -- "$emit_file"
    return "$rc"
}

_rssh_complete() {
    local cur
    COMPREPLY=()
    cur="${COMP_WORDS[COMP_CWORD]}"
    if [ "$COMP_CWORD" -eq 1 ]; then
        COMPREPLY=( $(compgen -W "menu list status add rm connect config --ros1 --ros2 --no-ros --auto --no-color --version" -- "$cur") )
        return 0
    fi
    case "${COMP_WORDS[1]}" in
        connect|rm)
            if [ "$COMP_CWORD" -eq 2 ] && [ -r "$_RSSH_CFG" ]; then
                local names
                names="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("\n".join(p.get("name","") for p in d.get("presets",[]) if p.get("name")))' "$_RSSH_CFG" 2>/dev/null)"
                COMPREPLY=( $(compgen -W "$names" -- "$cur") )
            fi
            ;;
    esac
}
complete -F _rssh_complete rssh 2>/dev/null || true

_rssh_auto_popup() {
    # Guard: interactive local tty only, not inside SSH, not bash -i -c, once per shell
    [[ $- == *i* ]] || return 0
    [[ -t 0 && -t 1 ]] || return 0
    [[ -z "${BASH_EXECUTION_STRING-}" ]] || return 0
    [[ -z "${SSH_TTY-}${SSH_CONNECTION-}" ]] || return 0
    [[ -z "${_RSSH_SHOWN-}" ]] || return 0
    [[ -z "${RSSH_NO_AUTO-}" ]] || return 0
    [[ -n "${TERM-}" && "${TERM-}" != "dumb" ]] || return 0

    # Zero-fork check for auto_popup: false in config.json
    if [[ -r "$_RSSH_CFG" ]]; then
        local cfg_text
        cfg_text="$(< "$_RSSH_CFG")"
        if [[ "$cfg_text" =~ \"auto_popup\"[[:space:]]*:[[:space:]]*false ]]; then
            return 0
        fi
    fi

    _RSSH_SHOWN=1
    rssh
}

_rssh_auto_popup
