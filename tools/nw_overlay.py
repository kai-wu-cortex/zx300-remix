"""Local Wampy user-data payload and application overlay builder for Remix."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'installer'), str(ROOT / 'tools')]
from nw_remix.payload import build
from nw_remix.stage import prepare


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['check', 'build', 'stage'])
    p.add_argument('--wampy', type=Path, required=True, help='official Wampy NSIS asset (read only)')
    p.add_argument('--nw-source', type=Path, required=True)
    p.add_argument('--bundle', type=Path, required=True)
    p.add_argument('--output', type=Path, help='new private PC directory')
    p.add_argument('--package', type=Path, help='output of build')
    p.add_argument('--stock-image', type=Path, help='public, hash-pinned Sony 2.02 system.img')
    p.add_argument('--reader', type=Path, help='trusted local 7-Zip executable with Ext support')
    args = p.parse_args()
    from nw_remix.wampy import inspect_asset
    from nw_remix.upstream import check_source
    check_source(args.nw_source)
    reference = inspect_asset(args.wampy, args.bundle)
    if args.action == 'check':
        print(json.dumps(reference, indent=2))
        return 0 if reference['reference_matches'] else 2
    if not reference['reference_matches']:
        p.error('Incompatible Wampy executable or display runtime. No files written.')
    if args.output is None:
        p.error('build and stage require a fresh --output directory')
    if args.action == 'build':
        if args.stock_image or args.reader or args.package:
            p.error('build takes no device or base inputs')
        report = build(args.nw_source, args.bundle, args.output)
    else:
        if args.stock_image is None or args.reader is None or args.package is None:
            p.error('stage requires --stock-image, --reader and --package')
        report = prepare(args.nw_source, args.bundle, args.package, args.stock_image,
                         args.reader, args.wampy, args.output)
    (args.output / 'wampy-reference.json').write_text(json.dumps(reference, indent=2), encoding='utf8')
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    sys.exit(main())
