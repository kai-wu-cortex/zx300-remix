/* SPDX-License-Identifier: MIT. Keep cross builds and build_launcher.sh in sync. */
#ifndef ZX300_VAR_SWAP_CONFIG_H
#define ZX300_VAR_SWAP_CONFIG_H
#ifndef ZX300_VAR_SWAP
#if defined(ZX300_LAB_VAR_SWAP)
#define ZX300_VAR_SWAP ZX300_LAB_VAR_SWAP
#elif defined(ZX300_RUST_LITE) && !defined(ZX300_LAB_ZRAM)
#define ZX300_VAR_SWAP 1
#else
#define ZX300_VAR_SWAP 0
#endif
#endif
#if ZX300_VAR_SWAP && defined(ZX300_LAB_ZRAM)
#error "Never combine file swap and lab zram"
#endif
#endif
