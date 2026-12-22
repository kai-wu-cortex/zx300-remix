# Archived platform transaction rollback tests

Run these tests from `installer/tests/retained_platform/`.
No author-specific path, device archive, account data or installation driver is
included. Tests use synthetic transactions and files. The runtime refuses device
selection. Python 3.11+ and Bash with the ordinary GNU file utilities are needed;
the shell suite also requires a filesystem supporting hard links.

Pass two explicit source trees:

- `--base`: the unchanged pre-repair source checkout (review baseline commit
  `3e383191a8ae4daba167898bf45cefbb9aff9331`). Its real legacy modules, entry
  script and fixed engine/verifier byte-vector tests supply the baseline.
- `--overlay`: the reviewed overlay containing `installer/*.py` and its
  SHA-256 `manifest.json`. The test loader checks those module bytes before use.
  Generate it from the current checkout using `export_overlay.py`; this only
  copies the nine fixed source modules and calculates their checksums. It does
  not generate installation or runtime acceptance evidence.

```sh
python -B export_overlay.py --source /path/to/current-checkout --out /path/to/new-test-overlay
python -B test_retained_repair.py --base /path/to/baseline --overlay /path/to/new-test-overlay
python -B test_retained_engine.py --base /path/to/baseline --overlay /path/to/new-test-overlay --bash /path/to/bash
python -B test_retained_inode_model.py
```

The first command runs integration tests, including ordinary repair preparation,
archived plan loading, inherited platform evidence, canonical inode witnesses and actual
`finish()` rollback/cross-boot rejection paths. Only low-level device responses
are synthetic. It does not mint a successful receipt for a failed old transaction.

The second runs nine isolated tests. Historical files and inode links are seeded
in a temporary directory. The production engine only generates rollback scripts.
To repeat only the ninth
guard test, append
`--test test_current_guard_tracks_prewrite_mixed_and_foreign_engine`.
Unix ownership and the remount predicate are explicit models on Windows;
hardlinks, inode/link counts, rename, copy, file hashes and shell failures are
real host filesystem/process operations. This is **not** a real ext4 remount,
power-loss, DSO mapping or device reboot test.

The third runs eight namespace-model tests. This model is narrower than the
installer: before-pinned rollback can restore the initial namespace. The actual
transaction's existing directory, state and host request prevent a new apply;
the namespace alone is not a replay guard.

The exported overlay manifest describes source modules, not an installation
or runtime attestation. Old test outputs and device transactions are never removed.
