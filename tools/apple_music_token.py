#!/usr/bin/env python3
"""Local ES256 signing and optional provisioning for the Apple Music catalog."""
import argparse
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import time

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils

ROOT = Path(__file__).resolve().parents[1]
TOKEN_DIR = "/data/rockbox-zx300/apple-music"
STORE = ("cn", "us", "hk", "tw", "gb", "jp")


class SetupError(Exception):
    pass


def load_key(path, key_id=None):
    match = re.search(r"_([A-Z0-9]{10})[.]p8$", path.name)
    if key_id is None and match:
        key_id = match[1]
    if not re.fullmatch(r"[A-Z0-9]{10}", key_id or "") or (match and key_id != match[1]):
        raise SetupError("Supply the Key ID matching the .p8 file.")
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
        raise SetupError("Expected a local P-256 key file.")
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
        raise SetupError("Expected an Apple P-256 key.")
    return key, key_id


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=")


def make_token(key, key_id, team, lifetime, now):
    if not re.fullmatch(r"[A-Z0-9]{10}", team) or not re.fullmatch(r"[A-Z0-9]{10}", key_id):
        raise SetupError("Check the 10-character Team ID and Key ID.")
    if not 60 <= lifetime <= 15777000:
        raise SetupError("Invalid token duration.")
    header = {"alg": "ES256", "kid": key_id}
    claims = {"iss": team, "iat": now, "exp": now+lifetime}
    signing = b".".join(b64(json.dumps(x, separators=(",", ":")).encode()) for x in (header, claims))
    algorithm = ec.ECDSA(hashes.SHA256())
    signature = key.sign(signing, algorithm)
    key.public_key().verify(signature, signing, algorithm)
    r, s = utils.decode_dss_signature(signature)
    return signing + b"." + b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))


def check_catalog(token, store):
    """No redirects, proxies, traffic logs, response bodies or files."""
    if store not in STORE:
        raise SetupError("Unknown storefront.")
    counts = []
    for route, query in (("charts", ""), ("search", "&term=music")):
        conn = http.client.HTTPSConnection("api.music.apple.com", timeout=15)
        try:
            conn.request("GET", f"/v1/catalog/{store}/{route}?types=songs&limit=1{query}",
                         headers={"Authorization": "Bearer " + token.decode("ascii")})
            reply = conn.getresponse()
            if reply.status != 200:
                raise SetupError(f"Apple {route} returned HTTP {reply.status}. No token installed.")
            data = reply.read(524289)
            if len(data) > 524288:
                raise SetupError("Unexpected Apple response length.")
            songs = json.loads(data)["results"]["songs"]
            rows = (songs[0] if route == "charts" else songs)["data"]
            if not isinstance(rows, list) or not rows or rows[0].get("type") != "songs":
                raise SetupError("Apple response did not contain songs.")
            counts.append(len(rows))
        finally:
            conn.close()
    return counts


def verified_device(adb, work):
    """Only renew an installed, verified source build with the new worker."""
    sys.path.insert(0, str(ROOT / "installer"))
    import source_upgrade as source
    device = source.unique(adb.absolute())
    _, meta = source.load_plan(device, work)
    link = source.verified_link(work, meta)
    source.token(link["id"], 16)
    source.need(device.digest("/data/zx300-remix-source-" + link["id"] + "/result") == link["result"])
    for name, marker in (("cloud-music", b"apple-catalog"), ("launcher", b"apple/"),
                         ("sony-cloud-body.js", b"ZX300SonyAppleEntry")):
        index, row = next((i, r) for i, r in enumerate(meta["rows"]) if r["path"].endswith("/"+name))
        source.need(marker in source.readfile(work/"new"/str(index)))
        source.need(device.digest("/"+row["path"]) == row["after"])
    return device


def provision(device, token):
    """ADB push takes a filename. Keep the short-lived local file private."""
    digest = hashlib.sha256(token).hexdigest()
    pending = TOKEN_DIR + "/.new-" + secrets.token_hex(10)
    target = TOKEN_DIR + "/developer-token"
    guards = f"""umask 077
test "$($B id -u)" = 0
test ! -L /data/rockbox-zx300
test -d /data/rockbox-zx300
test ! -L {TOKEN_DIR}
test -d {TOKEN_DIR} || $B mkdir -m 700 {TOKEN_DIR}
test "$($B stat -c %u:%a {TOKEN_DIR})" = 0:700
test ! -L {target}
if test -e {target}; then
  test -f {target}
  test "$($B stat -c %u:%a:%h {target})" = 0:600:1
fi"""
    device.shell(guards + f"\ntest ! -e {pending}\ntest ! -L {pending}")
    with tempfile.TemporaryDirectory(prefix="zx-apple-") as tmp:
        path = Path(tmp)/"catalog.jwt"
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            out.write(token)
        try:
            device.push(path, pending)
            device.shell(guards + f"""
test -f {pending}
test ! -L {pending}
$B chmod 600 {pending}
test "$($B stat -c %u:%a:%h {pending})" = 0:600:1
test "$($B sha256sum {pending} | $B cut -d ' ' -f1)" = {digest}
$B mv -f {pending} {target}""")
        except Exception:
            device.shell(f"test ! -f {pending} || $B rm -f {pending}")
            raise
    if device.digest(target) != digest:
        raise SetupError("Token readback failed. Verify the USB connection.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", required=True, type=Path)
    parser.add_argument("--key-id", help="Defaults to the ID suffix of AuthKey_XXXXXXXXXX.p8")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check-key", action="store_true", help="Local key check only")
    group.add_argument("--team-id")
    group.add_argument("--team-file", type=Path, help="Local text file holding just the Team ID")
    parser.add_argument("--store", choices=STORE, default="cn")
    parser.add_argument("--days", default=30, type=int)
    parser.add_argument("--install", type=Path, metavar="VERIFIED_SOURCE_ARCHIVE",
                        help="Explicitly provision the verified ZX300, without a reboot")
    parser.add_argument("--adb", type=Path)
    args = parser.parse_args()
    if bool(args.install) != bool(args.adb) or (args.install and args.check_key):
        parser.error("Provisioning needs both --install and --adb plus a Team ID.")
    if not 1 <= args.days <= 180:
        parser.error("Choose 1 to 180 days.")
    try:
        key, kid = load_key(args.key, args.key_id)
        if args.check_key:
            print("ES256 key and Key ID format OK. No API call.")
            return 0
        team = args.team_id or args.team_file.read_text(encoding="utf-8-sig").strip()
        token = make_token(key, kid, team, 86400*args.days if args.install else 600, int(time.time()))
        counts = check_catalog(token, args.store)
        print("Apple catalog OK. Charts %d, search %d." % tuple(counts))
        if args.install:
            device = verified_device(args.adb, args.install.resolve())
            provision(device, token)
            print(f"Developer token installed and verified for {args.days} days.")
        return 0
    except SetupError as exc:
        print(exc, file=sys.stderr)
    except Exception as exc:
        # Network errors, exceptions and paths can contain identifying details.
        print("Apple Music setup stopped:", type(exc).__name__, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
