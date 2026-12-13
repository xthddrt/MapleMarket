#!/bin/bash
# Compressed swap in RAM (zram) on a game PC: the setting chosen on 2026-12-12 (owner: "lets choose a setting that is
# definately safe but with the most memory benefits. and not risking cpu bandwith"), first on linux-B and mini-1.
#   linux/zram.sh                  what this PC has now (read-only)
#   linux/zram.sh --check          exit 0 when it is set as below, else each difference and exit 1 (read-only)
#   sudo linux/zram.sh --apply     install zram-tools and set it: now and at every boot, no reboot (the owner's sudo)
#   sudo linux/zram.sh --undo      zram off, the swap settings back to Ubuntu's (the package stays installed)
#
# The setting, and why:
#   ALGO=zstd       ~3:1 (linux-B 12-12: 2.2:1 during a game's restart, 4:1 after) against lz4's ~2:1. Its CPU is spent
#                   only while pages move in or out, which is near nothing while a game scrapes.
#   PERCENT=50      zram holds up to half the RAM's size in pages (3.8 GB on 8 GB), which take a third of that in RAM.
#                   More takes RAM from the games and CPU for compressing (MULTI_DISPLAY_PERFORMANCE.md, work-1).
#   PRIORITY=100    zram is used before the disk swap file, which stays as overflow (never removed).
#   vm.swappiness=100, vm.page-cluster=0 (/etc/sysctl.d/99-zram.conf): with swap in RAM, moving idle pages out is
#                   cheap, and a page comes back alone (no read-ahead, which only pays on a disk).
#   vm.compaction_proactiveness=0 (same file): the kernel stops moving pages around ahead of time to make big free
#                   blocks (kcompactd, ~1% of a core on linux-B with zram; nothing a game asks for needs them ready;
#                   it still compacts when an allocation needs it). Owner, 2026-12-12: "make it less cpu draining but
#                   the exact same scraper outcome".
# What it did: MINI_PC_MEMORY.md.
set -u
PATH=$PATH:/usr/local/sbin:/usr/sbin:/sbin   # sysctl, swapon, zramctl (a service's session may have no sbin in its PATH)
CONF=/etc/default/zramswap SYSCTL=/etc/sysctl.d/99-zram.conf
WANT_ALGO=zstd WANT_PERCENT=50 WANT_PRIORITY=100 WANT_SWAPPINESS=100 WANT_PAGE_CLUSTER=0 WANT_COMPACTION=0
MODE=${1:-status}

conf() { grep -E "^$1=" "$CONF" 2>/dev/null | tail -1 | cut -d= -f2; }
zram_prio() { awk '$1=="/dev/zram0" {print $5}' /proc/swaps; }

differences() {   # each way this PC differs from the setting, one a line
    dpkg -s zram-tools >/dev/null 2>&1 || { echo "zram-tools not installed"; return; }
    [ "$(conf ALGO)" = $WANT_ALGO ] || echo "$CONF: ALGO=$(conf ALGO) (want $WANT_ALGO)"
    [ "$(conf PERCENT)" = $WANT_PERCENT ] || echo "$CONF: PERCENT=$(conf PERCENT) (want $WANT_PERCENT)"
    [ "$(conf PRIORITY)" = $WANT_PRIORITY ] || echo "$CONF: PRIORITY=$(conf PRIORITY) (want $WANT_PRIORITY)"
    systemctl is-enabled -q zramswap 2>/dev/null || echo "zramswap.service not enabled (not on at boot)"
    if [ -z "$(zram_prio)" ]; then echo "no /dev/zram0 in use as swap"
    else
        grep -q "\[$WANT_ALGO\]" /sys/block/zram0/comp_algorithm 2>/dev/null ||
            echo "/dev/zram0 compresses with $(grep -o '\[[a-z0-9-]*\]' /sys/block/zram0/comp_algorithm) (want $WANT_ALGO)"
        [ "$(zram_prio)" = $WANT_PRIORITY ] || echo "/dev/zram0 swap priority $(zram_prio) (want $WANT_PRIORITY)"
    fi
    [ "$(sysctl -n vm.swappiness)" = $WANT_SWAPPINESS ] || echo "vm.swappiness=$(sysctl -n vm.swappiness) (want $WANT_SWAPPINESS)"
    [ "$(sysctl -n vm.page-cluster)" = $WANT_PAGE_CLUSTER ] || echo "vm.page-cluster=$(sysctl -n vm.page-cluster) (want $WANT_PAGE_CLUSTER)"
    [ "$(sysctl -n vm.compaction_proactiveness)" = $WANT_COMPACTION ] ||
        echo "vm.compaction_proactiveness=$(sysctl -n vm.compaction_proactiveness) (want $WANT_COMPACTION)"
    [ -f $SYSCTL ] || echo "$SYSCTL missing (the swap settings would not last a reboot)"
}

case "$MODE" in
status)
    echo "zram-tools: $(dpkg -s zram-tools >/dev/null 2>&1 && echo installed || echo 'not installed')"
    echo "$CONF: ALGO=$(conf ALGO) PERCENT=$(conf PERCENT) PRIORITY=$(conf PRIORITY)"
    echo "vm.swappiness=$(sysctl -n vm.swappiness) vm.page-cluster=$(sysctl -n vm.page-cluster) vm.compaction_proactiveness=$(sysctl -n vm.compaction_proactiveness)"
    swapon --show
    command -v zramctl >/dev/null && zramctl
    left=$(differences); [ -z "$left" ] && echo "set as linux/zram.sh wants" || { echo "differs:"; echo "$left" | sed 's/^/  /'; }
    ;;
--check)
    left=$(differences); [ -z "$left" ] && exit 0
    echo "$left"; exit 1
    ;;
--apply)
    [ "$(id -u)" = 0 ] || { echo "needs root: sudo $0 --apply"; exit 1; }
    [ -z "$(differences)" ] && { echo "already set"; exit 0; }
    dpkg -s zram-tools >/dev/null 2>&1 || DEBIAN_FRONTEND=noninteractive apt-get install -y -q zram-tools || exit 1
    for kv in ALGO=$WANT_ALGO PERCENT=$WANT_PERCENT PRIORITY=$WANT_PRIORITY; do   # the package ships each line commented
        k=${kv%%=*}
        if grep -qE "^#?$k=" $CONF; then sed -i -E "0,/^#?$k=.*/s//$kv/" $CONF; else echo "$kv" >> $CONF; fi
    done
    printf 'vm.swappiness=%s\nvm.page-cluster=%s\nvm.compaction_proactiveness=%s\n' $WANT_SWAPPINESS $WANT_PAGE_CLUSTER \
        $WANT_COMPACTION > $SYSCTL
    sysctl -q -p $SYSCTL
    systemctl enable -q zramswap
    systemctl restart zramswap   # (with pages in zram already, a short stall while they move out)
    left=$(differences); [ -z "$left" ] && { echo "zram set"; zramctl; swapon --show; exit 0; }
    echo "still differs:"; echo "$left"; exit 1
    ;;
--undo)
    [ "$(id -u)" = 0 ] || { echo "needs root: sudo $0 --undo"; exit 1; }
    systemctl disable -q --now zramswap 2>/dev/null
    rm -f $SYSCTL
    sysctl -q -w vm.swappiness=60 vm.page-cluster=3 vm.compaction_proactiveness=20
    echo "zram off; vm.swappiness 60, vm.page-cluster 3, vm.compaction_proactiveness 20 (Ubuntu's); zram-tools stays installed"
    ;;
*) sed -n '2,7p' "$0"; exit 2 ;;
esac
