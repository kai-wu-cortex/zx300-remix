#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
out="$root/build/pan-r22"
python3 - "$root" <<'PYGEN'
from pathlib import Path
import sys,json
p=Path(sys.argv[1])/'tools/pan'
(p/'cloud_verify_page.h').write_text('/* Generated from cloud_verify_page.html; run tools/build_cloud_music.sh. */\nstatic const char verify_html[] =\n'+''.join(json.dumps(l,ensure_ascii=False)+'\n' for l in (p/'cloud_verify_page.html').read_text().splitlines(True))+';\n')
PYGEN
/opt/zx300-toolchain/bin/zx300-gcc -std=c11 -Os -Wall -Wextra -Werror \
    -mcpu=cortex-a7 -mfpu=vfpv3-d16 -mfloat-abi=hard \
    -I"$out/https-arm/include" -I"$out/cjson-1.7.19" \
    "$root/tools/pan/cloud_music.c" "$out/cjson-1.7.19/cJSON.c" \
    -L"$out/https-arm/lib" -lcurl -lmbedtls -lmbedx509 -lmbedcrypto \
    -pthread -lm -o "$out/cloud-music"
/opt/zx300-toolchain/bin/zx300-strip "$out/cloud-music"
