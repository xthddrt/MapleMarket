#!/bin/bash
# This PC's Claude without the desktop app, with the app's conversation as its past (owner, 2026-12-17, linux-home-2: "set up
# a remote-control no app version of this session on this pc ... my main goal is to be able to close the app on this computer
# so that it is still fully communicatable from another one"). Run by linux/claude-session.service: Claude Code under Remote
# Control as NAME-NA (claude.ai/code, the phone app, the other PCs' sessions), always, the app open or closed.
#   * Its first start takes a copy of the app's conversation NAME (--fork-session): it knows everything said there until
#     then. From then on it's a conversation of its own, gone on with after every restart: what is said in one isn't in the
#     other. The Minis' linux/claude-remote-control.service starts an empty conversation each time instead.
#   * Never the app's own conversation (until 2026-12-17 08:03 it was, handed over as the app closed and opened): the app
#     opened at 08:02:12, HOME-2-NA was stopped in the middle of a reply, and a session that is stopped is archived (owner:
#     "home-2-na just archived itself out of no where. when i was working on it"). Two processes writing one conversation
#     lose messages, so one conversation can't be in both.
# Needs Claude Code in ~/.local/bin, signed in once (linux/MINI_PC_MEMORY.md 3.1 and 3.2).
#   linux/claude_session.sh            the loop (the service)
#   linux/claude_session.sh --status   its conversation, and whether it runs
#   linux/claude_session.sh --which    the app's conversation a first start would copy
# A new copy of the app's conversation: the service stopped, the .id file (--status names it) moved aside, the service started.
# MM_CLAUDE_NAME: the session's name in the app. MM_CLAUDE_RC_NAME: its name here, the app's plus -NA (no app) by default, as
# the Minis' and HOME-1's.
NAME=${MM_CLAUDE_NAME:?the name of the session in the app}
RC_NAME=${MM_CLAUDE_RC_NAME:-$NAME-NA}
DIR=${MM_CLAUDE_DIR:-$HOME/MapleMarket}
CLAUDE=${MM_CLAUDE_BIN:-$HOME/.local/bin/claude}
RUN=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/claude-session${MM_CLAUDE_RC_NAME:+-$RC_NAME}
IDF=${MM_CLAUDE_ID_FILE:-$HOME/.config/claude-session/$RC_NAME.id}
LOOK_S=3
say() { echo "$(date '+%F %T') $*"; }

# "conversation model effort permission-mode" of the app's session of that name (the app's own list, read only), the newest
# one not archived
which_session() {
    python3 - "$NAME" <<'P'
import glob, json, os, sys
best = None
for f in glob.glob(os.path.expanduser("~/.config/Claude/claude-code-sessions/*/*/local_*.json")):
    try:
        d = json.load(open(f, encoding="utf-8"))
    except (OSError, ValueError):
        continue
    if d.get("title") == sys.argv[1] and not d.get("isArchived") and d.get("cliSessionId"):
        best = max(best or (0,), (d.get("lastActivityAt") or os.path.getmtime(f) * 1000, d["cliSessionId"],
                                  d.get("model") or "-", d.get("effort") or "-", d.get("permissionMode") or "-"))
if best is None:
    sys.exit(f"no session named {sys.argv[1]!r} in the app")
print(*best[1:])
P
}
own_id() {   # its own conversation's id, made once
    [ -s "$IDF" ] || { mkdir -p "$(dirname "$IDF")" && python3 -c 'import uuid; print(uuid.uuid4())' > "$IDF"; }
    cat "$IDF"
}
written() { compgen -G "$HOME/.claude/projects/*/$1.jsonl" >/dev/null; }   # (that conversation is on the disk)

child=""
start_ours() {
    local id app model effort mode how cmd
    id=$(own_id); [ -n "$id" ] || return 1
    read -r app model effort mode <<<"$(which_session)"
    # (--name: the conversation's own saved name, the app's, wins over --remote-control's without it: on 2026-12-17 it came up
    #  as HOME-2. --no-chrome: its first start asks about Claude in Chrome otherwise, on a screen nobody sees)
    cmd=("$CLAUDE")
    if written "$id"; then cmd+=(--resume "$id"); how="its conversation ${id:0:8} gone on with"
    elif [ -n "$app" ]; then cmd+=(--resume "$app" --fork-session --session-id "$id"); how="a copy of the app's ${app:0:8}, as ${id:0:8}"
    else cmd+=(--session-id "$id"); how="a new conversation ${id:0:8}: none named $NAME in the app"; fi
    cmd+=(--name "$RC_NAME" --remote-control "$RC_NAME" --no-chrome)
    [ "${model:--}" != - ] && cmd+=(--model "$model"); [ "${effort:--}" != - ] && cmd+=(--effort "$effort")
    [ "${mode:--}" != - ] && cmd+=(--permission-mode "$mode")
    mkdir -p "$RUN" && chmod 700 "$RUN"; [ -p "$RUN/keys" ] || mkfifo -m 600 "$RUN/keys"
    exec 3<>"$RUN/keys"   # (its keyboard: printf '\r' > $RUN/keys answers a question on its screen)
    cd "$DIR" || return 1
    # (a terminal of its own: it draws one even when nobody looks. MM_CLAUDE_SCREEN: a file to keep what it draws, to look
    #  into a start that fails. Its AppArmor label: the one the app's sessions have, which lets a display's sandbox start)
    local aa=(); aa-exec -p claude-desktop -- true 2>/dev/null && aa=(aa-exec -p claude-desktop --)
    TERM=xterm-256color "${aa[@]}" script -qefc "stty rows 50 cols 160; exec $(printf '%q ' "${cmd[@]}")" \
        "${MM_CLAUDE_SCREEN:-/dev/null}" <&3 >/dev/null 2>&1 &
    child=$!; started=$(date +%s)
    say "$RC_NAME started: $how${model:+, $model}"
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
    --status) id=$(cat "$IDF" 2>/dev/null)
              echo "$RC_NAME: $(pgrep -f "^$CLAUDE .*--remote-control $RC_NAME( |\$)" >/dev/null && echo runs || echo "doesn't run")," \
                   "conversation ${id:-none yet} ($IDF)"; exit ;;
esac

trap 'stop_ours; exit 0' TERM INT
fails=0; next=0; started=0
while :; do
    if [ -n "$child" ] && ! kill -0 "$child" 2>/dev/null; then
        wait "$child"; rc=$?; child=""
        [ $(( $(date +%s) - started )) -gt 300 ] && fails=0
        fails=$(( fails + 1 )); wait_s=$(( fails > 5 ? 300 : fails * 10 ))   # (a start that keeps failing: not a busy loop)
        next=$(( $(date +%s) + wait_s )); say "it ended by itself (code $rc): again in $wait_s s"
    elif [ -z "$child" ] && [ "$(date +%s)" -ge "$next" ]; then
        start_ours || next=$(( $(date +%s) + 60 ))
    fi
    sleep "$LOOK_S" & wait $!
done
