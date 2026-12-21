# FreeType ARM condition-code correction

The fixed Sony Qt 5.3.2 source archive contains an ARM `FT_MulFix_arm`
inline-assembly block that executes `adds` without declaring the `cc` clobber.
The previous rebuilt plugin used ARM instruction mode, enabling this block;
the previously installed plugin recorded Thumb mode, in which this particular block
is disabled. The archive itself remains unchanged.

With the fixed compiler and `-O2`, the original real `psh_globals_set_scale`
blue-zone loop compares its count at offset `+0x1e4`, then executes four
flag-changing multiplications, then branches at `+0x294`. That branch uses
the last arithmetic flags instead of the loop count. The saved crash context
was in this loop with a count of one and an out-of-range index. The first
668 bytes of the recompiled original function match the failed plugin.

`freetype-arm-cc.patch` only adds the missing `"cc"` clobber. The corrected
real ARM function places the loop comparison at `+0x280`, after the last
`adds` at `+0x26c`, before the same conditional branch. No Sony interface,
font structure, audio path, or installation check is changed.

The build binds the original archive, the exact original header, the exact
patch, and the corrected header hashes in `sources.json`. The patch is a
tracked build input. `qt-patches.json` records the correction, while both
input snapshots and compilation dependency checks cover the corrected bytes.

Host checks:

```text
python tools/test_build_wampy_platform.py
python tests/wampy/check_freetype_cc_assembly.py --before original-pshinter.s --after corrected-pshinter.s
```

Generate both assembly files from the same recorded `pshinter.c` compilation
command, replacing only `-c/-o` with `-S/-o` and removing the dependency-output
arguments. The corrected run uses the pinned corrected header. The checker
requires the original code to demonstrate the defect and the corrected code
to consume the loop comparison; supplying the original twice must fail.
These are source/code-generation checks, not GUI startup acceptance. A full
fresh build, exact-artifact load check, and stable GUI startup are still required.
