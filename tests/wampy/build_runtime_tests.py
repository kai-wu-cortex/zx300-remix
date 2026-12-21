#!/usr/bin/env python3
"""Build two standalone ARM QtCore regressions. No ADB or runtime execution.

Use the patched Wampy directory containing Provider.cpp/OwnerThreadStart.h and
the same Qt headers/library/toolchain as the candidate platform plugin.
The generated fixtures use the real production header and exact function bodies.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
FUNCTIONS = {
    '@@CURRENT_PLAY_STATE@@': 'void Provider::CurrentPlayState(PlayState play_state) const',
    '@@OWNER_PLAY_STATE@@': 'void Provider::OwnerPlayState(int play_state) const',
}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def plain(path):
    need(path.is_file() and not path.is_symlink(), 'Expected a plain file: ' + str(path))
    return path.resolve()


def extract_function(text, signature):
    """Return one exact definition, balancing braces outside comments/literals."""
    need(text.count(signature) == 1, 'Expected one definition: ' + signature)
    start = text.index(signature)
    cursor = start + len(signature)
    while cursor < len(text) and text[cursor].isspace():
        cursor += 1
    need(cursor < len(text) and text[cursor] == '{', 'Missing function body')
    depth, state = 0, 'code'
    while cursor < len(text):
        char, pair = text[cursor], text[cursor:cursor + 2]
        if state == 'line':
            if char == '\n':
                state = 'code'
        elif state == 'block':
            if pair == '*/':
                state = 'code'
                cursor += 1
        elif state in ('"', "'"):
            if char == '\\':
                cursor += 1
            elif char == state:
                state = 'code'
        elif pair in ('//', '/*'):
            state = 'line' if pair == '//' else 'block'
            cursor += 1
        elif char in ('"', "'"):
            state = char
        elif char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
            if depth == 0:
                return text[start:cursor + 1]
        cursor += 1
    raise ValueError('Unterminated function body: ' + signature)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('wampy-source', 'qt-headers', 'qt-core', 'zig', 'moc', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args(argv)
    source, qt = args.wampy_source.resolve(), args.qt_headers.resolve()
    core, zig, moc = (plain(path) for path in (args.qt_core, args.zig, args.moc))
    provider, owner = (plain(source / name) for name in ('Provider.cpp', 'OwnerThreadStart.h'))
    inputs = [plain(HERE / name) for name in
              ('build_runtime_tests.py', 'AlwaysCheck.h', 'owner-eventloop.cpp', 'callback-eventloop.cpp.in')]
    inputs += [provider, owner, core, zig, moc]
    out = args.out.resolve()
    need(not out.exists(), 'Output must be new; preserve previous test evidence')
    for parent in (source, qt, core.parent, zig.parent, moc.parent, HERE):
        need(out != parent and parent not in out.parents, 'Output must be outside input directories')
    before = {str(path): digest(path) for path in inputs}
    out.mkdir(parents=True)
    (out / 'AlwaysCheck.h').write_bytes((HERE / 'AlwaysCheck.h').read_bytes())
    (out / 'OwnerThreadStart.h').write_bytes(owner.read_bytes())
    (out / 'owner-eventloop.cpp').write_bytes((HERE / 'owner-eventloop.cpp').read_bytes())
    callback = (HERE / 'callback-eventloop.cpp.in').read_text(encoding='utf-8')
    production = provider.read_text(encoding='utf-8')
    function_hashes = {}
    for token, signature in FUNCTIONS.items():
        need(callback.count(token) == 1, 'Missing or duplicate fixture substitution')
        actual = extract_function(production, signature)
        function_hashes[signature] = hashlib.sha256(actual.encode('utf-8')).hexdigest()
        callback = callback.replace(token, actual)
    (out / 'callback-eventloop.cpp').write_text(callback, encoding='utf-8', newline='\n')
    includes = [qt / rel for rel in ('qtbase/include', 'qtbase/include/QtCore',
                                    'qtbase/mkspecs/linux-arm-gnueabi-g++')]
    need(all(path.is_dir() for path in includes), 'Qt 5.3 header layout is incomplete')
    env = os.environ.copy()
    env['ZIG_LOCAL_CACHE_DIR'] = str(out / 'zig-local-cache')
    env['ZIG_GLOBAL_CACHE_DIR'] = str(out / 'zig-global-cache')
    report = dict(schema='WAMPY-QTCORE-TEST-BUILD1', runtime_verified=False,
                  device_access=False, canary_exit=90, normal_exit=0,
                  input_sha256=before, extracted_function_sha256=function_hashes,
                  qt_headers=str(qt), commands=[], artifacts=[])

    def run(command, name):
        result = subprocess.run(command, cwd=out, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)
        (out / (name + '.txt')).write_bytes(result.stdout)
        report['commands'].append(dict(command=command, exit_code=result.returncode))
        write_json(out / 'manifest.json', report)
        need(result.returncode == 0, 'Build step failed; inspect ' + str(out / (name + '.txt')))

    run([str(moc), str(out / 'callback-eventloop.cpp'), '-o', str(out / 'callback-eventloop.moc')], 'moc')
    for name in ('callback', 'owner'):
        cpp, binary = out / (name + '-eventloop.cpp'), out / (name + '-eventloop-arm')
        command = [str(zig), 'c++', '-target', 'arm-linux-gnueabihf.2.19', '-mcpu=cortex_a7',
                   '-std=c++11', '-O1', '-fPIC', '-DQT_POINTER_SIZE=4',
                   '-Wno-enum-constexpr-conversion', '-Wno-gnu-inline-cpp-without-extern']
        for include in includes:
            command += ['-I', str(include)]
        command += ['-MD', '-MF', str(out / (name + '.d')), str(cpp), str(core),
                    '-Wl,--allow-shlib-undefined', '-o', str(binary)]
        run(command, name + '-link')
        report['artifacts'].append(dict(name=binary.name, sha256=digest(binary), bytes=binary.stat().st_size))
    need(before == {str(path): digest(path) for path in inputs}, 'Test inputs changed during build')
    report['build_complete'] = True
    write_json(out / 'manifest.json', report)
    print('Two ARM test binaries built; no runtime execution or device access.')


if __name__ == '__main__':
    main()
