"""Check actual ARM pshinter.c assembly, without executing a font or device code.

Pass the before/after compiler assembly from the same frozen compilation command.
The source correction must repair condition-flag liveness in the real blue-zone loop.
"""
import argparse
import json
import re
from pathlib import Path


def blue_loop(text):
    start = text.index('psh_globals_set_scale:')
    body = text[start:text.index('.Lfunc_end', start)]
    labels = {}
    instructions = []
    inline_asm = False
    for raw in body.splitlines():
        line = raw.strip()
        if line.startswith('@APP'):
            inline_asm = True
        elif line.startswith('@NO_APP'):
            inline_asm = False
        elif re.match(r'^\.LBB[0-9_]+:', line):
            labels[line.split(':', 1)[0]] = len(instructions)
        elif raw.startswith('\t') and line and not line.startswith(('.', '@')):
            instructions.append((line.split('@', 1)[0].strip(), inline_asm))
    matches = []
    for end, (instruction, _) in enumerate(instructions):
        branch = re.fullmatch(r'bne\s+(\.LBB[0-9_]+)', instruction)
        if not branch or branch[1] not in labels:
            continue
        begin = labels[branch[1]]
        if begin >= end:
            continue
        loop = instructions[begin:end + 1]
        if sum(bool(re.match(r'smull\s', row[0])) for row in loop) != 4:
            continue
        # Select the actual four-coordinate blue-zone loop, not another branch.
        if not any(re.match(r'ldr\s+(?:r12|ip), \[r5, #12\]', row[0]) for row in loop):
            continue
        flag_writes = [(row, inside) for row, inside in loop if
                       re.match(r'(?:cmp|cmn|tst|teq|adds|subs|ands|movs|adcs|sbcs)\s', row)]
        if not flag_writes:
            raise ValueError('loop has no known flag producer')
        last, inside = flag_writes[-1]
        matches.append({'multiply_count': 4, 'last_flag_writer': last,
                        'flag_writer_in_inline_asm': inside,
                        'count_controls_branch': bool(re.fullmatch(r'cmp\s+r1, r4', last)) and not inside})
    if len(matches) != 1:
        raise ValueError('expected exactly one actual blue-zone loop')
    return matches[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', type=Path, required=True)
    parser.add_argument('--after', type=Path, required=True)
    args = parser.parse_args()
    before = blue_loop(args.before.read_text())
    after = blue_loop(args.after.read_text())
    if before['count_controls_branch'] or not before['flag_writer_in_inline_asm']:
        raise SystemExit('before assembly did not demonstrate the reported defect')
    if not after['count_controls_branch']:
        raise SystemExit('after assembly still consumes arithmetic condition flags')
    print(json.dumps({'before': before, 'after': after,
                      'scope': 'actual ARM code generation; no runtime or GUI acceptance'}, indent=2))


if __name__ == '__main__':
    main()
