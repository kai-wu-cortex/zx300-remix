#!/system/xbin/busybox sh
# Sourced by the PAN manager and its recovery path. Only a live cloud-music
# worker receives a timed wake lock and, on the ZX300 hotplug governor, CPU1.
# The manager's watchdog restores the original governor value after a crash.
STREAM_SYS=${ZX300_STREAM_SYS:-/sys}
STREAM_HOTPLUG="$STREAM_SYS/devices/system/cpu/cpufreq/hotplug/is_cpu_hotplug_disable"
STREAM_LIMIT="$STREAM_SYS/devices/system/cpu/cpufreq/hotplug/cpu_num_limit"
STREAM_GOVERNOR="$STREAM_SYS/devices/system/cpu/cpu0/cpufreq/scaling_governor"
STREAM_CPU1="$STREAM_SYS/devices/system/cpu/cpu1/online"
STREAM_WAKE="$STREAM_SYS/power/wake_lock"
STREAM_UNWAKE="$STREAM_SYS/power/wake_unlock"

stream_hotplug_restore() {
    session=$1
    record="$session/stream-hotplug-before"
    test -f "$record" || return 0
    old=$($B cat "$record" 2>/dev/null || true)
    current=$($B cat "$STREAM_HOTPLUG" 2>/dev/null || true)
    test "$old" = 0 || return 1
    if test "$current" = 1; then
        printf '0\n' > "$STREAM_HOTPLUG" || return 1
        test "$($B cat "$STREAM_HOTPLUG" 2>/dev/null || true)" = 0 || return 1
    fi
    test "$current" = 0 || test "$current" = 1 || return 1
    $B rm -f "$record"
}

stream_cpu_release() {
    session=$1
    if test -f "$session/stream-wake-owned"; then
        printf zx300_pan_stream > "$STREAM_UNWAKE" 2>/dev/null || true
        $B rm -f "$session/stream-wake-owned"
    fi
    stream_hotplug_restore "$session"
}

stream_cpu_update() {
    session=$1
    if test "$2" != 1; then stream_cpu_release "$session"; return; fi
    # A timeout also releases this lock if both the manager and watchdog die.
    if printf 'zx300_pan_stream 5000000000' > "$STREAM_WAKE" 2>/dev/null; then
        $B touch "$session/stream-wake-owned"
    fi
    # A one-core limit can be imposed by thermal or platform policy. Never
    # fight it with a userspace cpu_up request.
    if test "$($B cat "$STREAM_LIMIT" 2>/dev/null || true)" != 2; then
        stream_hotplug_restore "$session" || true
        return 0
    fi
    if test ! -f "$session/stream-hotplug-before"; then
        test "$($B cat "$STREAM_GOVERNOR" 2>/dev/null || true)" = hotplug || return 0
        test -w "$STREAM_HOTPLUG" && test -w "$STREAM_CPU1" || return 0
        test "$($B cat "$STREAM_HOTPLUG" 2>/dev/null || true)" = 0 || return 0
        # Record the original before touching sysfs. The recovery watchdog
        # can restore it even if the manager is killed between these writes.
        printf '0\n' > "$session/stream-hotplug-before" || return 0
        if ! printf '1\n' > "$STREAM_HOTPLUG"; then
            $B rm -f "$session/stream-hotplug-before"
            return 0
        fi
    fi
    if test "$($B cat "$STREAM_HOTPLUG" 2>/dev/null || true)" != 1; then
        stream_hotplug_restore "$session" || true
        return 0
    fi
    if test "$($B cat "$STREAM_CPU1" 2>/dev/null || true)" = 0; then
        printf '1\n' > "$STREAM_CPU1" || stream_hotplug_restore "$session" || true
    fi
}
