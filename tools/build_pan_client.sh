#!/bin/sh
# Run inside zx300-build-env. Sources pinned in docs/blueangel-pan-r22.md.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
bt=${ZX300_BTSTACK:-"$root/build/pan-r22/btstack"}
out=${ZX300_PAN_OUT:-"$root/build/pan-r22"}
cc=${ZX300_CC:-/opt/zx300-toolchain/bin/zx300-gcc}
test "$(git -C "$bt" rev-parse HEAD)" = 80847419689c627717684551d3dde0e8c47299cf
mkdir -p "$out"
# Preserve upstream notices; change only the device-node path for Sony Linux.
sed 's@"/dev/net/tun"@"/dev/tun"@' "$bt/platform/posix/btstack_network_posix.c" > "$out/btstack_network_zx300.c"
"$cc" -std=c11 -D_GNU_SOURCE -O2 -Wall -Wextra -Werror \
    -mcpu=cortex-a7 -mfpu=vfpv3-d16 -mfloat-abi=hard \
    -I"$root/tools/pan" -I"$bt/src" -I"$bt/platform/posix" \
    "$root/tools/pan/pan_client.c" "$root/tools/pan/mtk_transport.c" \
    "$bt/src/btstack_memory.c" "$bt/src/btstack_linked_list.c" \
    "$bt/src/btstack_memory_pool.c" "$bt/src/btstack_run_loop.c" \
    "$bt/src/btstack_util.c" "$bt/src/btstack_tlv.c" \
    "$bt/src/hci.c" "$bt/src/hci_cmd.c" "$bt/src/hci_dump.c" \
    "$bt/src/hci_event.c" "$bt/src/hci_event_builder.c" \
    "$bt/src/l2cap.c" "$bt/src/l2cap_signaling.c" \
    "$bt/src/ad_parser.c" "$bt/platform/posix/btstack_run_loop_posix.c" \
    "$bt/src/classic/bnep.c" "$bt/src/classic/sdp_client.c" "$bt/src/classic/sdp_util.c" \
    "$bt/src/classic/sdp_server.c" "$bt/src/classic/pan.c" \
    "$bt/src/classic/btstack_link_key_db_tlv.c" "$bt/platform/posix/btstack_tlv_posix.c" \
    "$out/btstack_network_zx300.c" \
    -pthread -ldl -o "$out/zx300-pan-client"
