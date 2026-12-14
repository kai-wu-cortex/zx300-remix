#!/usr/bin/env python3
"""Build or verify the 0.5.8 public application files, offline.

    python tools/public_payload.py build original-full.zip overlay.zip fresh-directory
    python tools/public_payload.py verify fresh-directory

Inputs are the pinned, assembled 0.4.0 public distribution and a ZIP with
exactly 13 reviewed application binaries/scripts under payload/. No device
image, profile, credential, history, or recovery archive is an input. These
ZIPs are application data only. They do not authorize a firmware route.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import stat
import sys
import tempfile
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
from first_install import archive, layout

VERSION = "0.5.8"
SOURCE = "8ef18a4cec197061fc8a58873e0c677f6cfcaaae"
BASE_SHA = "b31a2219ff74f061198c5fe1d4976e9b1a5ec3b477300b83334bc5e85e55ae13"
BASE_CORE = "5de67fafc6a35d1f54d2e037682b167c669b5ac955cc32c321a3ec986203a1bd"
OVERLAY_SHA = "79002d3ce1943b181943d1a94c36634dcbef442ed99948a6a530bc91dcc99605"
# Independent of ZIP compression. Binds all target paths, modes, sizes and hashes.
INVENTORY_SHA = "6866fb0eb730c70f5da6fe4d06ef1799e66523b7131a5fbd656eef58f0403f6f"
RUNTIME_LOCK = ROOT / "installer/first_install/runtime.lock.json"
BASE = "system/vendor/rockbox-zx300/"
DESCRIPTION = BASE + "firmware-updater.json"
CHECKS = BASE + "firmware-checksums.sha256"
POWER = BASE + "network/stream_power.sh"
VERIFY = BASE + "firmware-verify.sh"
OVERLAY = {BASE + n for n in (
    "launcher", "sony-cloud-body.js", "network/client", "network/state",
    "network/cloud-music", "network/cloud-player", "network/networkctl.sh",
    "network/restore.sh", "network/service.sh", "network/watchdog.sh"
)} | {layout.WAMPY, VERIFY, POWER}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def release_description():
    # This path is already owned by Remix. Its old local bootstrap description
    # must not be propagated or interpreted as a successful installation.
    return canonical(dict(schema=2, kind="application-release", version=VERSION,
                          source_commit=SOURCE)) + b"\n"


def checksums(files):
    return "".join(f"{files[n]['sha256']}  /{n}\n" for n in sorted(files) if n != CHECKS).encode()


def metadata(data, mode):
    return dict(size=len(data), mode=mode, sha256=archive.sha(data))


def manifest(files, runtime, core_digest=None):
    result = dict(schema=2, kind="first-install-core", version=VERSION,
                  source_commit=SOURCE, files=files, runtime=runtime)
    if core_digest:
        result.update(kind="first-install-complete", source_core_sha256=core_digest)
    return result


@contextmanager
def pinned(path, digest):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular input ZIP")
    with path.open("rb") as fp:
        h = hashlib.sha256()
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            h.update(chunk)
        if h.hexdigest() != digest:
            raise ValueError("Unrecognized input ZIP digest")
        fp.seek(0)
        with zipfile.ZipFile(fp) as source:
            yield source


def inventory(base, overlay, runtime):
    # The old ZIP is only a byte source: it lacks stream_power.sh and cannot
    # pass today's installer. Require exact identity before using any files.
    old = json.loads(base.read("manifest.json"))
    if (old.get("kind") != "first-install-complete" or old.get("schema") != 2 or
            old.get("source_core_sha256") != BASE_CORE or old.get("runtime") != runtime):
        raise ValueError("Wrong public base or runtime")
    files = old["files"]
    if set(layout.REQUIRED) - files.keys() != {POWER} or files.keys() & {CHECKS, DESCRIPTION, VERIFY}:
        raise ValueError("Unexpected public base inventory")
    expected = {"payload/" + name for name in OVERLAY}
    if len(overlay.infolist()) != len(expected) or set(overlay.namelist()) != expected:
        raise ValueError("Wrong public overlay members")
    additions = {}
    for name in sorted(OVERLAY):
        entry = overlay.getinfo("payload/" + name)
        mode = entry.external_attr >> 16
        if not stat.S_ISREG(mode) or stat.S_IMODE(mode) not in (0o644, 0o755):
            raise ValueError("Invalid overlay file mode")
        data = overlay.read(entry)
        additions[name] = data
        files[name] = metadata(data, stat.S_IMODE(mode))
    additions[DESCRIPTION] = release_description()
    files[DESCRIPTION] = metadata(additions[DESCRIPTION], 0o644)
    additions[CHECKS] = checksums(files)
    files[CHECKS] = metadata(additions[CHECKS], 0o644)
    if archive.sha(canonical(files)) != INVENTORY_SHA:
        raise ValueError("Public inventory mismatch")
    return files, additions


def write_zip(path, document, base, additions):
    def put(name, data, mode):
        # ZipInfo defaults to 1980-01-01 and never inherits host paths or timestamps.
        info = zipfile.ZipInfo(name)
        info.create_system = 3
        info.external_attr = (stat.S_IFREG | mode) << 16
        dest.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)

    with zipfile.ZipFile(path, "x") as dest:
        for name, spec in sorted(document["files"].items()):
            data = additions[name] if name in additions else base.read("payload/" + name)
            if metadata(data, spec["mode"]) != spec:
                raise ValueError("Public input file mismatch")
            put("payload/" + name, data, spec["mode"])
        put("manifest.json", canonical(document) + b"\n", 0o644)


def verify_envelope(source, files):
    # Reject unchecked ZIP prefixes, suffixes or local metadata. This format
    # uses regular ASCII names, no ZIP64 records, extra fields or comments.
    expected = ["payload/" + name for name in sorted(files)] + ["manifest.json"]
    if source.namelist() != expected or source.comment:
        raise ValueError("Noncanonical ZIP layout")
    offset, directory_size = 0, 0
    for item in source.infolist():
        mode = 0o644 if item.filename == "manifest.json" else files[item.filename[8:]]["mode"]
        length = len(item.filename.encode("ascii"))
        if (item.comment or item.extra or item.flag_bits or item.internal_attr or
                item.create_system != 3 or item.date_time != (1980, 1, 1, 0, 0, 0) or
                item.compress_type != zipfile.ZIP_DEFLATED or item.header_offset != offset or
                item.external_attr != (stat.S_IFREG | mode) << 16):
            raise ValueError("Noncanonical public ZIP entry")
        offset += 30 + length + item.compress_size
        directory_size += 46 + length
    if Path(source.filename).stat().st_size != offset + directory_size + 22:
        raise ValueError("Unaccounted ZIP bytes")


def verify(directory):
    core, full = directory / "core.zip", directory / "full.zip"
    if directory.is_symlink() or any(p.is_symlink() or not p.is_file() for p in (core, full)):
        raise ValueError("Missing regular output ZIP")
    runtime = json.loads(RUNTIME_LOCK.read_text(encoding="utf-8"))
    complete = archive.inspect(full)
    files = complete["files"]
    if archive.sha(canonical(files)) != INVENTORY_SHA:
        raise ValueError("Unexpected public application inventory")
    core_files = {name: spec for name, spec in files.items() if name not in runtime["files"]}
    core_sha = archive.file_sha(core)
    if (archive.inspect(core, False) != manifest(core_files, runtime) or
            complete != manifest(files, runtime, core_sha)):
        raise ValueError("Wrong application metadata or core binding")
    for path, doc in ((core, manifest(core_files, runtime)), (full, complete)):
        with zipfile.ZipFile(path) as source:
            if (source.read("manifest.json") != canonical(doc) + b"\n" or
                    source.read("payload/" + DESCRIPTION) != release_description() or
                    source.read("payload/" + CHECKS) != checksums(files)):
                raise ValueError("Noncanonical public metadata")
            verify_envelope(source, doc["files"])
    return dict(kind="application-files-only", version=VERSION, source_commit=SOURCE,
                flashable=False, base_sha256=BASE_SHA, overlay_sha256=OVERLAY_SHA,
                core_sha256=core_sha, full_sha256=archive.file_sha(full),
                inventory_sha256=INVENTORY_SHA, files=len(files), core_files=len(core_files),
                runtime_files=len(runtime["files"]), checksum_rows=len(files)-1,
                payload_bytes=sum(v["size"] for v in files.values()))


def build(base, overlay, directory):
    if directory.exists() or directory.is_symlink():
        raise FileExistsError("Use a fresh destination directory")
    runtime = json.loads(RUNTIME_LOCK.read_text(encoding="utf-8"))
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory.parent) as temp:
        stage = Path(temp) / "result"
        stage.mkdir()
        with pinned(base, BASE_SHA) as original, pinned(overlay, OVERLAY_SHA) as patch:
            files, changes = inventory(original, patch, runtime)
            selected = {k: v for k, v in files.items() if k not in runtime["files"]}
            core = stage / "core.zip"
            write_zip(core, manifest(selected, runtime), original, changes)
            write_zip(stage / "full.zip", manifest(files, runtime, archive.file_sha(core)),
                      original, changes)
        report = verify(stage)
        report["zlib"] = zlib.ZLIB_RUNTIME_VERSION
        (stage / "report.json").write_bytes(canonical(report) + b"\n")
        stage.rename(directory)
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    make = commands.add_parser("build")
    make.add_argument("base", type=Path)
    make.add_argument("overlay", type=Path)
    make.add_argument("directory", type=Path)
    commands.add_parser("verify").add_argument("directory", type=Path)
    args = parser.parse_args()
    result = verify(args.directory) if args.action == "verify" else build(args.base, args.overlay, args.directory)
    print(json.dumps(result, indent=2))
