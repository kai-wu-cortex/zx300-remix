#!/bin/sh
set -eu
project=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec "$project/build/astrapod-simulator/rockboxui" --root "$project/build/nano-r21-simdisk" --nobackground --zoom 1
