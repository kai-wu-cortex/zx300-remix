#!/bin/sh
# udhcpc hook for temporary PAN tests. No DNS configuration writes.
set -eu
B=/system/xbin/busybox
case "${interface:-}" in bnep[0-9]*) ;; *) exit 2;; esac
case "${1:-}" in
    bound|renew)
        test -n "${ip:-}" && test -n "${subnet:-}"
        $B ifconfig "$interface" "$ip" netmask "$subnet"
        # Radio test refuses to overwrite an existing default route.
        if test -n "${router:-}"; then
            # Sony /bin/sh mishandles the combined && ! pipeline expression.
            # Keep this positive pipeline in its own conditional.
            if $B ip route show | $B grep -q '^default '; then
                :
            else
                set -- $router
                $B ip route add default via "$1" dev "$interface"
            fi
        fi
        umask 077
        printf 'interface=%s\nip=%s\nsubnet=%s\nrouter=%s\ndns=%s\n' "$interface" "$ip" "$subnet" "${router:-}" "${dns:-}" > /tmp/zx300-pan-r22/lease.txt
        ;;
    deconfig) :;;
esac
