#!/system/xbin/busybox sh
# Sourced by the PAN manager and restore worker. The launcher owns the timed
# wake lock. Ask the hotplug governor for a floor only during dark streaming.
STREAM_SYS=${ZX300_STREAM_SYS:-/sys}
STREAM_POLICY="$STREAM_SYS/devices/system/cpu/cpufreq/hotplug"
STREAM_BASE="$STREAM_POLICY/cpu_num_base"
STREAM_GOVERNOR="$STREAM_SYS/devices/system/cpu/cpu0/cpufreq/scaling_governor"
STREAM_SCREEN="$STREAM_SYS/class/leds/lcd-backlight/brightness"

stream_cpu_release() {
    test -f "$1/stream-base-before" || return 0
    read -r saved_base < "$1/stream-base-before" || return 1
    test "$saved_base" = 1 || return 1
    read -r current_base < "$STREAM_BASE" || return 1
    case "$current_base" in
        2) printf '1\n' > "$STREAM_BASE" || return 1
           read -r current_base < "$STREAM_BASE" || return 1
           test "$current_base" = 1 || return 1 ;;
        0|1) ;; # The system has already changed it.
        *) return 1 ;;
    esac
    "$B" rm -f "$1/stream-base-before"
}

stream_cpu_needed() {
    # Use shell builtins on the one-second path. No process-name polling.
    read -r locks < "$STREAM_SYS/power/wake_lock" || return 1
    case " $locks " in *" zx300_pan_stream "*) ;; *) return 1 ;; esac
    read -r brightness < "$STREAM_SCREEN" && test "$brightness" = 0 || return 1
    read -r governor < "$STREAM_GOVERNOR" && test "$governor" = hotplug || return 1
    read -r limit < "$STREAM_POLICY/cpu_num_limit" && test "$limit" = 2 || return 1
    read -r disabled < "$STREAM_POLICY/is_cpu_hotplug_disable" && test "$disabled" = 0 || return 1
    test -w "$STREAM_BASE" && read -r current_base < "$STREAM_BASE"
}

stream_cpu_update() {
    if ! stream_cpu_needed 2>/dev/null; then
        stream_cpu_release "$1" || return 1
        return 0
    fi
    # A pre-existing full floor belongs to Sony. Never claim it or change
    # cpu_num_limit, the governor, CPU frequencies or individual online bits.
    test "$current_base" = 1 || return 0
    if test ! -f "$1/stream-base-before"; then
        printf '1\n' > "$1/stream-base.tmp" || return 1
        "$B" mv "$1/stream-base.tmp" "$1/stream-base-before" || return 1
    fi
    printf '2\n' > "$STREAM_BASE" || return 1
    read -r current_base < "$STREAM_BASE" && test "$current_base" = 2
}
