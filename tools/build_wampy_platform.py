#!/usr/bin/env python3
"""Offline, fixed-input Wampy/Qt 5.3 platform build. Never accesses a device.

The output is a candidate, not an installation authorization. A separate real
loader test and review must bind this exact binary before ZXP-BUILD1 is issued.
Requires Python 3.8+, Git, and the explicitly supplied pinned host tools.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import tarfile
import zipfile

POLICY_DIR = Path(__file__).resolve().with_name('wampy-platform')
ARM = 'server/armv5-unknown-linux-gnueabihf/'
ENTRYPOINTS = ['qt_plugin_instance', 'qt_plugin_query_metadata']


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode()


def write_json(path, value):
    Path(path).write_bytes(canonical(value))


def plain(path):
    path = Path(path)
    need(path.is_file() and not path.is_symlink(), 'Not a plain input file: ' + str(path))
    return path.resolve()


def verify(path, digest):
    path = plain(path)
    need(sha(path) == digest, 'Input digest changed: ' + path.name)
    return path


def git_blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def apply_exact_patch(original, patch, *, allowed_paths=None):
    """Apply unified text hunks without fuzz, offsets, or filesystem effects."""
    result = dict(original)
    lines = patch.decode('utf-8').splitlines(True)
    at = 0
    changed = set()
    while at < len(lines):
        need(lines[at].startswith('--- '), 'Unexpected patch header')
        old = lines[at][4:].rstrip('\r\n')
        at += 1
        need(at < len(lines) and lines[at].startswith('+++ b/'), 'Unexpected patch target')
        name = lines[at][6:].rstrip('\r\n')
        allowed = (name.startswith(ARM) and '/' not in name[len(ARM):]
                   if allowed_paths is None else name in allowed_paths)
        need(allowed and name not in changed, 'Unexpected patch path')
        changed.add(name)
        need(old == 'a/' + name or (old == '/dev/null' and name not in result), 'Patch source mismatch')
        src = result.get(name, b'').decode('utf-8').splitlines(True)
        out = []
        pos = 0
        at += 1
        while at < len(lines) and lines[at].startswith('@@ '):
            match = re.fullmatch(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*\n', lines[at])
            need(match is not None, 'Malformed patch hunk')
            old_line = int(match[1])
            old_count = int(match[2] or 1)
            new_line = int(match[3])
            new_count = int(match[4] or 1)
            start = max(0, old_line - 1)
            need(pos <= start <= len(src), 'Overlapping or out-of-range patch')
            out.extend(src[pos:start])
            need(len(out) == max(0, new_line - 1), 'Patch new position mismatch')
            pos = start
            used = added = 0
            at += 1
            while at < len(lines) and not lines[at].startswith(('@@ ', '--- ')):
                line = lines[at]
                need(line and line[0] in ' +-','Unsupported patch line')
                if line[0] in ' -':
                    need(pos < len(src) and src[pos] == line[1:], 'Patch context differs')
                    pos += 1
                    used += 1
                if line[0] in ' +':
                    out.append(line[1:])
                    added += 1
                at += 1
            need((used, added) == (old_count, new_count), 'Patch hunk count differs')
        out.extend(src[pos:])
        result[name] = ''.join(out).encode('utf-8')
    return result


FT_CONFIG_PATH = 'qtbase/src/3rdparty/freetype/include/freetype/config/ftconfig.h'


def apply_freetype_cc_patch(qt, expected, patch_file, spec):
    """One reviewed source correction; preserve the pinned upstream archive."""
    need(set(spec) == {'path', 'before_sha256', 'after_sha256', 'patch_sha256'} and
         spec['path'] == FT_CONFIG_PATH, 'Unexpected FreeType patch policy')
    path = plain(qt / FT_CONFIG_PATH)
    need(expected.get(str(path)) == spec['before_sha256'], 'FreeType archive provenance differs')
    verify(path, spec['before_sha256'])
    verify(patch_file, spec['patch_sha256'])
    corrected = apply_exact_patch({FT_CONFIG_PATH: path.read_bytes()},
                                  patch_file.read_bytes(), allowed_paths={FT_CONFIG_PATH})
    need(set(corrected) == {FT_CONFIG_PATH}, 'Unexpected FreeType patch output')
    data = corrected[FT_CONFIG_PATH]
    need(hashlib.sha256(data).hexdigest() == spec['after_sha256'], 'FreeType correction differs')
    path.write_bytes(data)
    expected[str(path)] = spec['after_sha256']
    return dict(spec)


def extract_sources(archive_path, output, kind):
    """Only source files, bounded sizes, no links or tar extraction methods."""
    output.mkdir()
    seen = set()
    expected = {}
    with tarfile.open(archive_path, 'r:gz') as archive:
        for item in archive:
            parts = PurePosixPath(item.name).parts
            need(parts and not PurePosixPath(item.name).is_absolute() and '..' not in parts,
                 'Unsafe source archive path')
            if kind == 'qt':
                if parts[0] not in ('qtbase', 'qtdeclarative'):
                    continue
                selected = len(parts) >= 3 and parts[1] in ('src', 'include', 'mkspecs')
                rel = PurePosixPath(*parts)
            else:
                selected = len(parts) >= 3 and (parts[1] == 'src' or
                    parts[1:] in (('cmake', 'libprotobuf.cmake'), ('cmake', 'libprotobuf-lite.cmake')))
                rel = PurePosixPath(*parts[1:])
            if not selected or item.isdir():
                continue
            need(item.isfile() and item.size <= 32 * 1024**2, 'Non-file or oversized source member')
            name = str(rel)
            need(name not in seen, 'Duplicate source member')
            seen.add(name)
            target = output.joinpath(*rel.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            data = archive.extractfile(item).read()
            target.write_bytes(data)
            expected[str(target.resolve())] = hashlib.sha256(data).hexdigest()
    need(seen, 'No source files extracted')
    return expected


def snapshot(files):
    return {str(p.resolve()): sha(p) for p in sorted(set(files), key=lambda p: str(p))}


def output_location(path, protected):
    path = Path(path).resolve()
    need(not path.exists(), 'Output directory must be new; existing evidence is never overwritten')
    for parent in protected:
        parent = Path(parent).resolve()
        need(path != parent and parent not in path.parents, 'Output must not be inside a build input directory')
    return path


def tree_files(directory):
    result = []
    for path in Path(directory).rglob('*'):
        need(not path.is_symlink(), 'Linked input is not accepted')
        if path.is_file():
            result.append(path.resolve())
    return result


def tree_members(directories):
    return {str(Path(root).resolve()): sorted(str(p) for p in tree_files(root)) for root in directories}


def snapshot_subset(values, files):
    """Reuse already-read snapshot bytes; membership must match independently."""
    return {str(p.resolve()): values[str(p.resolve())] for p in files}


def protobuf_units(directory):
    """Read fixed CMake source lists as data, without executing CMake/scripts."""
    units = []
    for filename, variable, count in (('libprotobuf-lite.cmake', 'libprotobuf_lite_files', 32),
                                       ('libprotobuf.cmake', 'libprotobuf_files', 52)):
        text = (directory / 'cmake' / filename).read_text(encoding='utf-8')
        match = re.match(r'set\(' + variable + r'\s*\n(.*?)\n\)', text, re.DOTALL)
        need(match is not None, 'Missing fixed protobuf source list')
        current = []
        for line in match[1].splitlines():
            item = re.fullmatch(r'  \$\{protobuf_SOURCE_DIR\}/(src/[A-Za-z0-9_./]+\.cc)', line)
            need(item is not None and '..' not in PurePosixPath(item[1]).parts,
                 'Unexpected protobuf source-list syntax')
            current.append(plain(directory / item[1]))
        need(len(current) == count, 'Unexpected protobuf source count')
        units.extend(current)
    need(len(set(units)) == 84, 'Duplicate protobuf compilation unit')
    return units


def prefix_maps(roots):
    """Keep compiler-emitted __FILE__/debug paths independent of host folders."""
    flags = []
    for root, label in roots:
        for source in sorted(set((str(root.resolve()), root.resolve().as_posix()))):
            need('=' not in source and '\n' not in source, 'Unsupported build path')
            flags += ['-ffile-prefix-map=' + source + '=' + label,
                      '-fdebug-prefix-map=' + source + '=' + label]
    return flags


def verify_zig_package(archive_path, directory):
    """Pin compiler plus its libc/header/runtime sources, not only zig.exe."""
    seen = set()
    expected = {}
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            parts = PurePosixPath(member.filename).parts
            need(parts and '..' not in parts and not PurePosixPath(member.filename).is_absolute(), 'Unsafe compiler archive path')
            if member.is_dir():
                continue
            need(len(parts) >= 2 and member.file_size <= 512 * 1024**2, 'Unsupported compiler member')
            relative = PurePosixPath(*parts[1:])
            need(str(relative) not in seen, 'Duplicate compiler archive member')
            seen.add(str(relative))
            actual = plain(Path(directory).joinpath(*relative.parts))
            digest = hashlib.sha256()
            with archive.open(member) as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(chunk)
            need(sha(actual) == digest.hexdigest(), 'Compiler package member changed: ' + str(relative))
            expected[str(actual)] = digest.hexdigest()
    need('zig.exe' in seen or 'zig' in seen, 'Missing compiler executable')
    return expected


def feature_header(text):
    """Generate dependency propagation from Qt's pinned public feature table."""
    features = {}
    current = None
    for line in text.splitlines():
        if line.startswith('Feature: '):
            current = line.partition(':')[2].strip()
            need(re.fullmatch('[A-Z_0-9]+', current) and current not in features, 'Unexpected Qt feature')
            features[current] = []
        elif line.startswith('Requires:'):
            deps = line.partition(':')[2].split()
            need(current is not None and all(re.fullmatch('[A-Z_0-9]+', d) for d in deps), 'Unexpected Qt dependency')
            features[current] = deps
    ordered, visiting, done = [], set(), set()
    def visit(name):
        if name in done:
            return
        need(name not in visiting, 'Qt feature dependency cycle')
        visiting.add(name)
        for dep in features.get(name, []):
            visit(dep)
        visiting.remove(name)
        done.add(name)
        if name in features:
            ordered.append(name)
    for name in features:
        visit(name)
    lines = ['/* Generated from the pinned Qt 5.3 qfeatures.txt; no device configuration. */',
             '#ifndef QT_PLATFORM_FEATURE_DEPENDENCIES_H', '#define QT_PLATFORM_FEATURE_DEPENDENCIES_H']
    for name in ordered:
        if features[name]:
            test = ' || '.join('defined(QT_NO_' + d + ')' for d in features[name])
            lines += ['#if !defined(QT_NO_' + name + ') && (' + test + ')', '# define QT_NO_' + name, '#endif']
    return ('\n'.join(lines + ['#endif', ''])).encode('ascii')


def dependencies(path, cwd):
    data = Path(path).read_text(encoding='utf-8').replace('\\\n', ' ')
    # Clang's target may contain a Windows drive colon; the rule separator has
    # following whitespace. Dependencies use slash paths, escaping spaces only.
    match = re.search(r':\s', data)
    need(match is not None, 'Malformed compiler dependency report')
    body = data[match.end():]
    words = re.findall(r'(?:\\.|[^\s])+', body)
    result = []
    for word in words:
        word = re.sub(r'\\([ #:\\])', r'\1', word).replace('$$', '$')
        item = Path(word)
        if not item.is_absolute():
            item = Path(cwd) / item
        result.append(plain(item))
    need(result, 'Empty compiler dependency report')
    return result


def inspect_elf(path):
    data = Path(path).read_bytes()
    need(len(data) > 52, 'Truncated ELF')
    h = struct.unpack_from('<16sHHIIIIIHHHHHH', data)
    need(h[0][:7] == b'\x7fELF\x01\x01\x01' and h[1:4] == (3, 40, 1), 'Expected ARM ELF32 shared object')
    need(h[7] & 0xff000000 == 0x05000000 and h[7] & 0x400 and not h[7] & 0x200, 'Expected hard-float EABI5')
    need(h[11] == 40 and 0 < h[12] <= 4096 and h[6] + 40 * h[12] <= len(data), 'Invalid ELF section table')
    sections = [struct.unpack_from('<IIIIIIIIII', data, h[6] + i * 40) for i in range(h[12])]
    def string_table(section):
        need(0 <= section[6] < len(sections), 'Invalid ELF string link')
        s = sections[section[6]]
        need(s[1] == 3 and s[4] + s[5] <= len(data), 'Invalid string table')
        table = data[s[4]:s[4] + s[5]]
        def get(offset):
            need(0 < offset < len(table), 'String offset outside table')
            end = table.find(b'\0', offset)
            need(offset <= end <= offset + 1024, 'Unbounded ELF name')
            return table[offset:end].decode('ascii')
        return get
    dynamic = [s for s in sections if s[1] == 6]
    symbols = [s for s in sections if s[1] == 11]
    need(len(dynamic) == len(symbols) == 1, 'Missing unique dynamic tables')
    d = dynamic[0]
    get = string_table(d)
    needed = []
    for offset in range(d[4], d[4] + d[5], 8):
        tag, value = struct.unpack_from('<II', data, offset)
        if tag == 1:
            name = get(value)
            need(re.fullmatch(r'[A-Za-z0-9_+.-]+\.so(?:\.\d+)*', name) is not None and '..' not in name,
                 'Absolute/path-containing runtime dependency')
            needed.append(name)
    s = symbols[0]
    get = string_table(s)
    exports = []
    undefined = []
    for offset in range(s[4], s[4] + s[5], 16):
        name, _, _, info, other, index = struct.unpack_from('<IIIBBH', data, offset)
        if name:
            text = get(name)
            if index and info >> 4 in (1, 2) and other & 3 in (0, 3):
                exports.append(text)
            elif not index:
                undefined.append(text)
    need(sorted(exports) == ENTRYPOINTS, 'Unexpected/missing exported symbols')
    need(not any(x.startswith(('_ZNSt', '_ZSt', '__cxa')) and x not in ('__cxa_atexit', '__cxa_finalize') for x in undefined), 'Unisolated C++ runtime imports')
    need('__cxa_finalize' in undefined and any(s[1] == 15 and s[5] >= 4 for s in sections),
         'Missing shared-object C++ finalization at dlclose')
    return dict(bits=32, endian='little', machine='ARM', type='DYN', eabi=5,
                hard_float=True, needed=sorted(needed), exported_entrypoints=sorted(exports),
                undefined=sorted(undefined))


def allocated_sections(path):
    data = Path(path).read_bytes()
    h = struct.unpack_from('<16sHHIIIIIHHHHHH', data)
    sections = [struct.unpack_from('<IIIIIIIIII', data, h[6] + i * 40) for i in range(h[12])]
    strings = sections[h[13]]
    names = data[strings[4]:strings[4] + strings[5]]
    result = {}
    for section in sections:
        name, kind, flags, address, offset, size = section[:6]
        if flags & 2:
            end = names.find(b'\0', name)
            need(0 <= name < end, 'Invalid allocated section name')
            label = names[name:end].decode('ascii')
            need(label not in result, 'Duplicate allocated section')
            digest = None if kind == 8 else hashlib.sha256(data[offset:offset + size]).hexdigest()
            result[label] = dict(kind=kind, flags=flags, address=address, size=size, sha256=digest)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source-repository', 'wampy-source', 'qt-archive', 'protobuf-archive',
                 'zig', 'zig-archive', 'moc', 'rcc', 'protoc', 'runtime-libs', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--jobs', type=int, default=2)
    args = parser.parse_args(argv)
    need(1 <= args.jobs <= 8, 'Jobs outside supported range')
    build(args)


def build(args):
    policy_file = plain(POLICY_DIR / 'sources.json')
    policy = json.loads(policy_file.read_text(encoding='utf-8'))
    need(policy['schema'] == 'WAMPY-PLATFORM-SOURCES1', 'Unknown fixed source policy')
    patch_file = verify(POLICY_DIR / 'owner-thread.patch', policy['patch_sha256'])
    ft_patch = verify(POLICY_DIR / 'freetype-arm-cc.patch', policy['qt_freetype_cc']['patch_sha256'])
    repo = args.source_repository.resolve()
    def git(*words):
        return subprocess.check_output(['git', '-C', str(repo), *words]).decode().strip()
    commit, source_tree = git('rev-parse', 'HEAD'), git('rev-parse', 'HEAD^{tree}')
    need(re.fullmatch('[0-9a-f]{40}', commit) and re.fullmatch('[0-9a-f]{40}', source_tree), 'Unknown source identity')
    lifecycle = plain(POLICY_DIR / 'dso_lifecycle.c')
    source_files = [Path(__file__).resolve(), policy_file, patch_file, ft_patch, lifecycle]
    for p in source_files:
        rel = p.relative_to(repo).as_posix()
        published = subprocess.check_output(['git', '-C', str(repo), 'show', commit + ':' + rel])
        need(p.read_bytes() == published, 'Build code differs from the declared commit')
    need(not git('status', '--porcelain', '--untracked-files=no'), 'Tracked repository changes are not frozen')
    out = output_location(args.out, [args.zig.parent, args.wampy_source, args.runtime_libs, POLICY_DIR])
    out.mkdir(parents=True)
    qt_archive = verify(args.qt_archive, policy['qt_archive_sha256'])
    pb_archive = verify(args.protobuf_archive, policy['protobuf_archive_sha256'])
    tools = {name: verify(getattr(args, name), digest) for name, digest in policy['tool_sha256'].items()}
    zig = verify(args.zig, policy['zig_sha256'])
    zig_archive = verify(args.zig_archive, policy['zig_archive_sha256'])
    zig_expected = verify_zig_package(zig_archive, zig.parent)
    runtime = args.runtime_libs.resolve()
    runtime_files = {name: verify(runtime / name, digest) for name, digest in policy['runtime_sha256'].items()}
    original = {}
    original_paths = []
    for rel, digest in policy['wampy_git_blobs'].items():
        p = plain(args.wampy_source / rel)
        data = p.read_bytes()
        need(git_blob(data) == digest, 'Wampy source blob differs: ' + rel)
        original[rel] = data
        original_paths.append(p)
    patched = apply_exact_patch(original, patch_file.read_bytes())
    for rel, digest in policy['patched_sha256'].items():
        need(hashlib.sha256(patched[rel]).hexdigest() == digest, 'Patched source differs: ' + rel)
    staged = out / 'wampy'
    for rel, data in patched.items():
        target = staged / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    arm = staged / ARM
    (arm / 'Version.h').write_text('#define SOFTWARE_VERSION "1.14.1-remix-owner-thread"\n', encoding='utf-8')
    qt = out / 'qt-source'
    pb = out / 'protobuf-source'
    qt_expected = extract_sources(qt_archive, qt, 'qt')
    ft_correction = apply_freetype_cc_patch(qt, qt_expected, ft_patch, policy['qt_freetype_cc'])
    write_json(out / 'qt-patches.json', {'freetype_arm_cc': ft_correction})
    pb_expected = extract_sources(pb_archive, pb, 'protobuf')
    pb_units = protobuf_units(pb)
    qtbase, qtdecl = qt / 'qtbase', qt / 'qtdeclarative'
    # qconfig.h is generated by configure. Start with Qt's exact distributed
    # full-feature template; the explicit platform flags below mirror only the
    # reviewed original EGLFS/no-X11/no-GLib/evdev build configuration.
    shutil.copyfile(qtbase / 'src/corelib/global/qconfig-dist.h', qtbase / 'include/QtCore/qconfig.h')
    qt_expected[str((qtbase / 'include/QtCore/qconfig.h').resolve())] = sha(qtbase / 'src/corelib/global/qconfig-dist.h')
    features_file = qtbase / 'include/QtCore/qfeatures.h'
    features_file.write_bytes(feature_header((qtbase / 'src/corelib/global/qfeatures.txt').read_text(encoding='utf-8')))
    qt_expected[str(features_file.resolve())] = sha(features_file)
    ps, egl, ft = qtbase / 'src/platformsupport', qtbase / 'src/plugins/platforms/eglfs', qtbase / 'src/3rdparty/freetype'
    generated, objects, logs = out / 'generated', out / 'objects', out / 'logs'
    for p in (generated, objects, logs):
        p.mkdir()
    private = generated / 'QtPlatformSupport/private'
    private.mkdir(parents=True)
    for p in ps.rglob('*.h'):
        target = private / p.name
        data = '#include "' + p.as_posix() + '"\n'
        need(not target.exists() or target.read_text() == data, 'Ambiguous PlatformSupport header')
        target.write_text(data, encoding='utf-8')
    includes = [generated, generated / 'QtPlatformSupport', egl, arm, pb / 'src',
                staged / 'libs', staged / 'libs/glad/include', staged / 'libs/glad/include/KHR',
                qtbase / 'include', qtbase / 'include/QtCore', qtbase / 'include/QtGui', qtbase / 'include/QtNetwork',
                qtbase / 'include/QtCore/5.3.2', qtbase / 'include/QtCore/5.3.2/QtCore',
                qtbase / 'include/QtGui/5.3.2', qtbase / 'include/QtGui/5.3.2/QtGui',
                qtdecl / 'include', qtdecl / 'include/QtQml', qtdecl / 'include/QtQuick',
                qtbase / 'mkspecs/linux-arm-gnueabi-g++', ft / 'include', ft / 'src', ft / 'builds/unix',
                qtbase / 'src/3rdparty/harfbuzz/src', qtbase / 'src/3rdparty/harfbuzz-ng/include']
    defines = ['QT_POINTER_SIZE=4', 'QT_OPENGL_ES_2', 'QT_NO_GLIB', 'QT_NO_FONTCONFIG',
               'QT_NO_LIBUDEV', 'QT_NO_MTDEV', 'QT_VISIBILITY_AVAILABLE', 'QT_PLUGIN',
               'QT_NO_DEBUG', 'QT_SHARED', 'EGLFS_PLATFORM_HOOKS', 'MESA_EGL_NO_X11_HEADERS', 'SECOND_PASS=1']
    flags = ['-target', 'arm-linux-gnueabihf.2.19', '-mcpu=cortex_a7', '-O2', '-fPIC', '-fvisibility=hidden',
             '-Wno-gnu-inline-cpp-without-extern', '-Wno-enum-constexpr-conversion', '-Wno-inconsistent-missing-override']
    mapped_roots = [(repo, '/zx300/project'), (out, '/zx300/build'), (zig.parent, '/zx300/zig')]
    map_flags = prefix_maps(mapped_roots)
    flags += map_flags + ['-D' + d for d in defines]
    for p in includes:
        flags += ['-I', str(p)]
    env = os.environ.copy()
    env['ZIG_LOCAL_CACHE_DIR'] = str(out / 'zig-local-cache')
    env['ZIG_GLOBAL_CACHE_DIR'] = str(out / 'zig-global-cache')
    commands = []
    def run(command, name, cwd=out):
        with (logs / (name + '.txt')).open('wb') as stream:
            result = subprocess.run(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT)
        record = dict(command=command, cwd=str(cwd), exit_code=result.returncode)
        commands.append(record)
        need(result.returncode == 0, 'Build step failed: ' + name + '; preserve ' + str(out))
        return record
    run([str(tools['protoc']), '--proto_path=' + str(arm), '--cpp_out=' + str(arm), str(arm / 'command.proto')], 'protoc')
    for name in ('Controller', 'Provider', 'server'):
        run([str(tools['moc']), str(arm / (name + '.moc')), '-o', str(arm / ('moc_' + name + '.cpp'))], 'moc-' + name)
    moc_flags = ['-D' + d for d in defines] + sum((['-I', str(p)] for p in includes), [])
    run([str(tools['rcc']), '-name', 'cursor', str(egl / 'cursor.qrc'), '-o', str(generated / 'qrc_cursor.cpp')], 'rcc')
    run([str(tools['moc']), *moc_flags, str(egl / 'main.cpp'), '-o', str(generated / 'main.moc')], 'moc-egl')
    cpp = [egl / n for n in ('main.cpp', 'qeglfsintegration.cpp', 'qeglfswindow.cpp', 'qeglfsscreen.cpp', 'qeglfshooks_stub.cpp', 'qeglfscontext.cpp')]
    groups = {
        'eglconvenience': ['qeglconvenience', 'qeglpbuffer', 'qeglplatformcontext', 'qeglplatformcursor', 'qeglplatformwindow', 'qeglplatformscreen', 'qeglcompositor', 'qeglplatformbackingstore', 'qeglplatformintegration'],
        'eventdispatchers': ['qunixeventdispatcher', 'qgenericunixeventdispatcher'],
        'fbconvenience': ['qfbvthandler'],
        'input/evdevmouse': ['qevdevmousehandler', 'qevdevmousemanager'],
        'input/evdevkeyboard': ['qevdevkeyboardhandler', 'qevdevkeyboardmanager'],
        'input/evdevtouch': ['qevdevtouch'],
        'devicediscovery': ['qdevicediscovery_static'],
        'fontdatabases/basic': ['qbasicfontdatabase'],
        'services/genericunix': ['qgenericunixservices'],
    }
    for folder, names in groups.items():
        cpp.extend(ps / folder / (name + '.cpp') for name in names)
    cpp += [qtbase / 'src/gui/text/qfontengine_ft.cpp', arm / 'qeglfshooks_mt8590.cpp', generated / 'qrc_cursor.cpp']
    cpp += [arm / name for name in ('command.pb.cc', 'command_names.cpp', 'helpers.cpp', 'Controller.cpp', 'Provider.cpp', 'server.cpp')]
    # qeglfshooks_mt8590.cpp includes wampy.cpp; it is intentionally not a
    # second translation unit. Each FreeType aggregate also owns its children.
    c_sources = list(dict.fromkeys(ft / rel for rel in re.findall(r'\$\$QT_FREETYPE_DIR/([^\s\\]+\.c)', (ps / 'fontdatabases/basic/basic.pri').read_text())))
    c_sources = [p for p in c_sources if p != ft / 'src/base/ftsystem.c' and (p.parent.name not in ('autofit', 'otvalid') or p.stem == p.parent.name)]
    c_sources.append(lifecycle)
    moc_headers = ['eglconvenience/qeglcompositor_p.h', 'eglconvenience/qeglplatformcursor_p.h',
                   'eventdispatchers/qunixeventdispatcher_qpa_p.h', 'fbconvenience/qfbvthandler_p.h',
                   'input/evdevmouse/qevdevmousehandler_p.h', 'input/evdevmouse/qevdevmousemanager_p.h',
                   'input/evdevkeyboard/qevdevkeyboardhandler_p.h', 'input/evdevkeyboard/qevdevkeyboardmanager_p.h',
                   'input/evdevtouch/qevdevtouch_p.h', 'devicediscovery/qdevicediscovery_p.h']
    for rel in moc_headers:
        p = ps / rel
        target = generated / ('moc_' + p.stem + '.cpp')
        run([str(tools['moc']), *moc_flags, str(p), '-o', str(target)], 'moc-' + p.stem)
        cpp.append(target)
    exports = generated / 'exports.map'
    exports.write_text('{ global: qt_plugin_instance; qt_plugin_query_metadata; local: *; };\n', encoding='utf-8')
    inputs = source_files + original_paths + [qt_archive, pb_archive, zig, zig_archive] + list(tools.values()) + list(runtime_files.values())
    input_directories = (qt, pb, staged, generated, zig.parent)
    members_before = tree_members(input_directories)
    for directory in input_directories:
        inputs.extend(tree_files(directory))
    before = dict(source_commit=commit, source_tree=source_tree, inputs=snapshot(inputs))
    # Recheck all external pinned originals after generation, before any object
    # is compiled. A generator-time edit cannot be accepted as a new baseline.
    for path, digest in [(qt_archive, policy['qt_archive_sha256']), (pb_archive, policy['protobuf_archive_sha256']),
                         (zig, policy['zig_sha256']),
                         (zig_archive, policy['zig_archive_sha256'])]:
        verify(path, digest)
    for rel, digest in policy['wampy_git_blobs'].items():
        need(git_blob((args.wampy_source / rel).read_bytes()) == digest, 'Source changed during generation')
    for name, path in tools.items():
        verify(path, policy['tool_sha256'][name])
    for name, path in runtime_files.items():
        verify(path, policy['runtime_sha256'][name])
    need(snapshot_subset(before['inputs'], tree_files(qt)) == qt_expected and
         snapshot_subset(before['inputs'], tree_files(pb)) == pb_expected,
         'Extracted source changed before compilation')
    need(snapshot_subset(before['inputs'], tree_files(zig.parent)) == zig_expected, 'Compiler package changed before compilation')
    for path in source_files:
        rel = path.relative_to(repo).as_posix()
        need(path.read_bytes() == subprocess.check_output(['git', '-C', str(repo), 'show', commit + ':' + rel]),
             'Build code changed during generation')
    write_json(out / 'build-before.json', before)
    write_json(out / 'input-members.json', members_before)
    def compile_one(item):
        p, role = item
        name = p.stem + '-' + hashlib.sha256(str(p).encode()).hexdigest()[:10]
        target, dep = objects / (name + '.o'), objects / (name + '.d')
        if role == 'protobuf':
            command = [str(zig), 'c++', '-target', 'arm-linux-gnueabihf.2.19', '-mcpu=cortex_a7',
                       '-O3', '-DNDEBUG', '-fPIC', '-fvisibility=hidden', '-std=c++11',
                       '-DGOOGLE_PROTOBUF_CMAKE_BUILD', *map_flags, '-I', str(pb / 'src')]
        else:
            command = [str(zig), 'cc' if p.suffix == '.c' else 'c++', *flags]
            command += ['-DFT2_BUILD_LIBRARY'] if p.suffix == '.c' else ['-std=c++11']
        command += ['-MD', '-MF', str(dep), '-c', str(p), '-o', str(target)]
        result = run(command, name)
        result.update(role=role, source=str(p), object=str(target), object_sha256=sha(target), dependencies=str(dep), dependency_sha256=sha(dep))
        return result
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            compiled = list(pool.map(compile_one, [(p, 'platform') for p in cpp + c_sources] +
                                     [(p, 'protobuf') for p in pb_units]))
        for rec in compiled:
            verify(rec['object'], rec['object_sha256'])
            verify(rec['dependencies'], rec['dependency_sha256'])
            for p in dependencies(rec['dependencies'], out):
                need(str(p) in before['inputs'], 'Dependency outside frozen input closure: ' + str(p))
        pb_lib = out / 'libprotobuf.a'
        archive = run([str(zig), 'ar', 'rcsD', str(pb_lib)] +
                      [rec['object'] for rec in compiled if rec['role'] == 'protobuf'], 'protobuf-archive')
        archive.update(sha256=sha(pb_lib), bytes=pb_lib.stat().st_size, compilation_units=len(pb_units))
        write_json(out / 'protobuf-archive.json', archive)
        command = [str(zig), 'c++', '-target', 'arm-linux-gnueabihf.2.19', '-mcpu=cortex_a7', '-shared', '-fPIC', *map_flags,
                   '-Wl,-z,defs', '-Wl,--version-script=' + str(exports), '-Wl,-soname,libqeglfs.so']
        command += [rec['object'] for rec in compiled if rec['role'] == 'platform'] + [str(pb_lib)]
        command += [str(runtime_files[n]) for n in ('libQt5Quick.so.5', 'libQt5Qml.so.5', 'libQt5Gui.so.5', 'libQt5Core.so.5', 'libQt5Network.so.5')]
        # Mali has no SONAME. Its basename and explicit cwd prevent embedding a
        # Windows source path into DT_NEEDED. All other arguments are absolute.
        command += ['libMali_linux.so', '-Wl,--allow-shlib-undefined', '-o', str(out / 'libqeglfs.unstripped.so')]
        link = run(command, 'link', runtime)
        stripped = run([str(zig), 'objcopy', '--strip-all', str(out / 'libqeglfs.unstripped.so'), str(out / 'libqeglfs.so')], 'strip')
        need(allocated_sections(out / 'libqeglfs.unstripped.so') == allocated_sections(out / 'libqeglfs.so'),
             'Stripping changed an allocated section')
        for rec in compiled:
            verify(rec['object'], rec['object_sha256'])
            verify(rec['dependencies'], rec['dependency_sha256'])
        verify(pb_lib, archive['sha256'])
    finally:
        write_json(out / 'commands.json', commands)
    need(tree_members(input_directories) == members_before, 'Build input directory membership changed')
    after = dict(source_commit=commit, source_tree=source_tree, inputs=snapshot(inputs))
    write_json(out / 'build-after.json', after)
    need(before == after, 'Build inputs changed during compilation')
    artifact = out / 'libqeglfs.so'
    artifact_data = artifact.read_bytes()
    for root, _ in mapped_roots:
        need(not any(value.encode() in artifact_data for value in (str(root), root.as_posix())),
             'Build-host path remained in the stripped artifact')
    digest = sha(artifact)
    elf = inspect_elf(artifact)
    write_json(out / 'elf-details.json', elf)
    write_json(out / 'elf.json', dict(schema='ZXP-ELF1', source_commit=commit, source_tree=source_tree,
                                    artifact_sha256=digest, success=True, **{k: v for k, v in elf.items() if k != 'undefined'}))
    write_json(out / 'link.json', dict(schema='ZXP-LINK1', source_commit=commit, source_tree=source_tree,
        artifact_sha256=digest, success=True, **link, strip=stripped, protobuf_archive=archive,
        unstripped=dict(name='libqeglfs.unstripped.so', bytes=(out / 'libqeglfs.unstripped.so').stat().st_size,
                        sha256=sha(out / 'libqeglfs.unstripped.so'))))
    write_json(out / 'candidate.json', dict(schema='WAMPY-PLATFORM-CANDIDATE1', source_commit=commit,
        source_tree=source_tree, artifact=dict(name=artifact.name, bytes=artifact.stat().st_size, sha256=digest),
        pending=['independent runtime loader report', 'source and ABI review', 'full GUI acceptance']))
    print('Candidate built; not installed. ' + digest)


if __name__ == '__main__':
    main()
