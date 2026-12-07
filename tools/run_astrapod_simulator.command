#!/bin/sh
set -eu
project=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
open "$project/build/astrapod-simulator/ZX300 AstraPod.app"
