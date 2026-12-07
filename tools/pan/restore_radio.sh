#!/bin/sh
# Shared idempotent cleanup, scoped to a unique test session directory.
set -eu
B=/system/xbin/busybox
session=$1
case "$session" in /tmp/zx300-pan-r22/session-*) ;; *) exit 2;; esac
# A completed session must never stop or restart a later session's radio.
test ! -f "$session/done" || exit 0
$B mkdir "$session/restoring" 2>/dev/null || exit 0
if test -r "$session/child"; then
    read pid stamp < "$session/child"
    current=$($B awk '{print $22}' "/proc/$pid/stat" 2>/dev/null || true)
    if test "$current" = "$stamp" && test -n "$stamp"; then
        kill -9 "$pid" 2>/dev/null || true
        for n in 1 2 3 4 5 6 7 8 9 10; do
            test ! -d "/proc/$pid" && break
            $B usleep 100000
        done
    fi
fi
if test -f "$session/resolv.owned" && $B cmp -s /tmp/resolv.conf "$session/resolv.installed"; then
    if test -f "$session/resolv.before"; then
        $B cp -p "$session/resolv.before" /tmp/resolv.conf
    else
        $B rm -f /tmp/resolv.conf
    fi
fi
start mtkbt || true
if test -r "$session/resume"; then
    while read pid stamp; do
        current=$($B awk '{print $22}' "/proc/$pid/stat" 2>/dev/null || true)
        if test "$current" = "$stamp" && test -n "$stamp"; then kill -CONT "$pid" 2>/dev/null || true; fi
    done < "$session/resume"
fi
$B touch "$session/done"
$B rmdir /tmp/zx300-pan-r22/lock 2>/dev/null || true
