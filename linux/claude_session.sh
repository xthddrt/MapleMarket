#!/bin/bash
# One Claude conversation, with the desktop app or without it (owner, 2026-12-17, linux-home-2: "my main goal is to be able
# to close the app on this computer so that it is still fully communicatable from another one ... i can still use app to do
# stuff whenever i want i just open it again and open that one session"). Run by linux/claude-session.service:
#   * the app closed (File > Quit or Ctrl+Q; its window closed leaves it running): Claude Code goes on with the app's own
#     conversation, under Remote Control as NAME-NA (claude.ai/code, the phone app, the other PCs' sessions), without the
#     app's memory;
#   * the app open: stopped within 3 s, the conversation the app's again. Never both at once: two processes writing one
#     conversation lose messages.
# The Minis' linux/claude-remote-control.service starts a new conversation each time; this one carries the app's on.
# Needs Claude Code in ~/.local/bin, signed in once (linux/MINI_PC_MEMORY.md 3.1 and 3.2).
#   linux/claude_session.sh            the loop (the service)
#   linux/claude_session.sh --which    the conversation it would carry on
#   linux/claude_session.sh --status   who has it now
# MM_CLAUDE_NAME: the session's name in the app. MM_CLAUDE_RC_NAME: its name without the app, under Remote Control, where the
# other sessions and the phone find it: the app's name plus -NA (no app) by default, as the Minis' and HOME-1's (owner,
# 2026-12-17: "i don't see the home-2-NA session up anywhere").
NAME=${MM_CLAUDE_NAME:?the name of the session in the app}
RC_NAME=${MM_CLAUDE_RC_NAME:-$NAME-NA}
DIR=${MM_CLAUDE_DIR:-$HOME/MapleMarket}
CLAUDE=${MM_CLAUDE_BIN:-$HOME/.local/bin/claude}
RUN=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/claude-session
LOOK_S=3
say() { echo "$(date '+%F %T') $*"; }

# the app, or a session process it started that hasn't ended yet
app_open() {
    pgrep -f '^/usr/lib/claude-desktop/claude-desktop( |$)' >/dev/null ||
        pgrep -f "^$HOME/.config/Claude/claude-code/.*/claude " >/dev/null
}

# "conversation model effort permission-mode" of the app's session of that name, or of its name without the app should the app
# take that one over (the app's own list, read only), the newest one not archived
which_session() {
    python3 - "$NAME" "$RC_NAME" <<'P'
import glob, json, os, sys
best = None
for f in glob.glob(os.path.expanduser("~/.config/Claude/claude-code-sessions/*/*/local_*.json")):
    try:
        d = json.load(open(f, encoding="utf-8"))
    except (OSError, ValueError):
        continue
    if d.get("title") in sys.argv[1:] and not d.get("isArchived") and d.get("cliSessionId"):
        best = max(best or (0,), (d.get("lastActivityAt") or os.path.getmtime(f) * 1000, d["cliSessionId"],
                                  d.get("model") or "-", d.get("effort") or "-", d.get("permissionMode") or "-"))
if best is None:
    sys.exit(f"no session named {sys.argv[1]!r} in the app")
print(*best[1:])
P
}

child=""
start_ours() {
    local id model effort mode; read -r id model effort mode <<<"$(which_session)"
    [ -n "$id" ] || return 1
    # (--name: the conversation's own saved name, the app's, wins over --remote-control's without it: on 2026-12-17 it came up
    #  as HOME-2. --no-chrome: its first start asks about Claude in Chrome otherwise, on a screen nobody sees)
    local cmd=("$CLAUDE" --resume "$id" --name "$RC_NAME" --remote-control "$RC_NAME" --no-chrome)
    [ "$model" != - ] && cmd+=(--model "$model"); [ "$effort" != - ] && cmd+=(--effort "$effort")
    [ "$mode" != - ] && cmd+=(--permission-mode "$mode")
    mkdir -p "$RUN" && chmod 700 "$RUN"; [ -p "$RUN/keys" ] || mkfifo -m 600 "$RUN/keys"
    exec 3<>"$RUN/keys"   # (its keyboard: printf '\r' > $RUN/keys answers a question on its screen)
    cd "$DIR" || return 1
    # (a terminal of its own: it draws one even when nobody looks. MM_CLAUDE_SCREEN: a file to keep what it draws, to look
    #  into a start that fails. Its AppArmor label: the one the app's sessions have, which lets a display's sandbox start)
    local aa=(); aa-exec -p claude-desktop -- true 2>/dev/null && aa=(aa-exec -p claude-desktop --)
    TERM=xterm-256color "${aa[@]}" script -qefc "stty rows 50 cols 160; exec $(printf '%q ' "${cmd[@]}")" \
        "${MM_CLAUDE_SCREEN:-/dev/null}" <&3 >/dev/null 2>&1 &
    child=$!; started=$(date +%s)
    say "the app is closed: Claude Code has \"$NAME\" as $RC_NAME (conversation ${id:0:8}, $model)"
}
stop_ours() {
    [ -n "$child" ] || return 0
    local c; c=$(pgrep -P "$child" | head -1)
    kill -TERM ${c:-$child} 2>/dev/null
    for _ in $(seq 20); do kill -0 ${c:-$child} 2>/dev/null || break; sleep 0.5; done
    kill -KILL ${c:-$child} 2>/dev/null; kill -TERM "$child" 2>/dev/null; wait "$child" 2>/dev/null; child=""
}

case "$1" in
    --which) which_session; exit ;;
    --status) if app_open; then echo "the app has it"; elif pgrep -f "^$CLAUDE --resume .* --remote-control $RC_NAME" >/dev/null
              then echo "Claude Code has it, without the app"; else echo "nobody has it"; fi; exit ;;
esac

trap 'stop_ours; exit 0' TERM INT
say "watching: the app $(app_open && echo open || echo closed)"
fails=0; next=0; started=0
while :; do
    if app_open; then
        [ -n "$child" ] && { say "the app is open: handed back to it"; stop_ours; }
        fails=0; next=0
    elif [ -n "$child" ] && ! kill -0 "$child" 2>/dev/null; then
        wait "$child"; rc=$?; child=""
        [ $(( $(date +%s) - started )) -gt 300 ] && fails=0
        fails=$(( fails + 1 )); wait_s=$(( fails > 5 ? 300 : fails * 10 ))   # (a start that keeps failing: not a busy loop)
        next=$(( $(date +%s) + wait_s )); say "it ended by itself (code $rc): again in $wait_s s"
    elif [ -z "$child" ] && [ "$(date +%s)" -ge "$next" ]; then
        start_ours || next=$(( $(date +%s) + 60 ))
    fi
    sleep "$LOOK_S" & wait $!
done
