"""Host-only integrity regressions; no device, network or firmware operations."""
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

import build_wampy_platform as b


class FixedBuildInputs(unittest.TestCase):
    def test_patch_exact_context_and_zero_fuzz(self):
        name = b.ARM + 'demo.cpp'
        patch = ('--- a/' + name + '\n+++ b/' + name + '\n@@ -1,2 +1,2 @@\n'
                 ' keep\n-old\n+new\n').encode()
        self.assertEqual(b.apply_exact_patch({name: b'keep\nold\n'}, patch)[name], b'keep\nnew\n')
        for source in (b'prefix\nkeep\nold\n', b'keep\nchanged\n', b'keep\nold'):
            with self.assertRaises(ValueError):
                b.apply_exact_patch({name: source}, patch)

    def test_patch_new_file_and_path_rejection(self):
        name = b.ARM + 'new.h'
        patch = ('--- /dev/null\n+++ b/' + name + '\n@@ -0,0 +1 @@\n+new\n').encode()
        self.assertEqual(b.apply_exact_patch({}, patch)[name], b'new\n')
        with self.assertRaises(ValueError):
            b.apply_exact_patch({name: b'old\n'}, patch)
        with self.assertRaises(ValueError):
            b.apply_exact_patch({}, patch.replace(name.encode(), (b.ARM + '../escape.h').encode()))

    def test_changed_file_fails_pinned_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'input'
            path.write_bytes(b'first')
            digest = b.sha(path)
            self.assertEqual(b.verify(path, digest), path.resolve())
            path.write_bytes(b'second')
            with self.assertRaises(ValueError):
                b.verify(path, digest)

    def test_snapshot_exposes_header_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, header = Path(tmp) / 'a.cpp', Path(tmp) / 'a.h'
            source.write_text('#include "a.h"\n')
            header.write_text('int first;\n')
            before = b.snapshot([source, header])
            header.write_text('int second;\n')
            self.assertNotEqual(before, b.snapshot([source, header]))

    def test_reenumeration_catches_added_and_removed_implicit_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root / 'runtime.c'
            old.write_bytes(b'first')
            before = b.tree_members([root])
            added = root / 'implicit-linker-input'
            added.write_bytes(b'new')
            self.assertNotEqual(before, b.tree_members([root]))
            added.unlink()
            self.assertEqual(before, b.tree_members([root]))
            old.unlink()
            self.assertNotEqual(before, b.tree_members([root]))

    def test_pinned_protobuf_lists_are_data_not_cmake_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'cmake').mkdir()
            expected = []
            for filename, variable, count in [('libprotobuf-lite.cmake', 'libprotobuf_lite_files', 32),
                                               ('libprotobuf.cmake', 'libprotobuf_files', 52)]:
                lines = ['set(' + variable]
                for n in range(count):
                    rel = 'src/google/protobuf/' + variable + str(n) + '.cc'
                    p = root / rel
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(b'// fixture\n')
                    expected.append(p)
                    lines.append('  ${protobuf_SOURCE_DIR}/' + rel)
                lines += [')', 'execute_process(COMMAND must-never-run)', '']
                (root / 'cmake' / filename).write_text('\n'.join(lines))
            self.assertEqual(b.protobuf_units(root), expected)
            path = root / 'cmake/libprotobuf.cmake'
            original = path.read_text()
            for text in (original.replace('src/google/protobuf/', 'src/../escape/', 1),
                         original.replace('  ${protobuf_SOURCE_DIR}/src/', '  $ENV{HOME}/src/', 1),
                         original.replace('libprotobuf_files1.cc', 'libprotobuf_files0.cc'),
                         original.replace('libprotobuf_files1.cc', 'missing.cc')):
                path.write_text(text)
                with self.assertRaises(ValueError):
                    b.protobuf_units(root)

    def test_prefix_maps_cover_native_and_posix_spellings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            flags = b.prefix_maps([(root, '/zx300/build')])
            for spelling in (str(root), root.as_posix()):
                self.assertIn('-ffile-prefix-map=' + spelling + '=/zx300/build', flags)
                self.assertIn('-fdebug-prefix-map=' + spelling + '=/zx300/build', flags)
            with self.assertRaises(ValueError):
                b.prefix_maps([(root / 'bad=path', '/zx300/build')])

    def test_archive_rejects_links_and_parent_path(self):
        for name, is_link in [('qtbase/src/../escape.h', False), ('qtbase/src/link.h', True)]:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                archive = root / 'source.tar.gz'
                with tarfile.open(archive, 'w:gz') as tar:
                    item = tarfile.TarInfo(name)
                    if is_link:
                        item.type = tarfile.SYMTYPE
                        item.linkname = 'other.h'
                        tar.addfile(item)
                    else:
                        item.size = 1
                        tar.addfile(item, io.BytesIO(b'x'))
                with self.assertRaises(ValueError):
                    b.extract_sources(archive, root / 'output', 'qt')

    def test_dependencies_preserve_spaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            header = root / 'with space.h'
            header.write_bytes(b'header')
            escaped = header.as_posix().replace(' ', '\\ ')
            report = root / 'unit.d'
            report.write_text('C:\\build\\unit.o: \\\n  ' + escaped + '\n')
            self.assertEqual(b.dependencies(report, root), [header.resolve()])
            report.write_text('unit.o: missing.h\n')
            with self.assertRaises(ValueError):
                b.dependencies(report, root)

    def test_policy_patch_hash_and_input_shapes(self):
        policy = json.loads((b.POLICY_DIR / 'sources.json').read_text())
        self.assertEqual(b.sha(b.POLICY_DIR / 'owner-thread.patch'), policy['patch_sha256'])
        self.assertEqual(len(policy['wampy_commit']), 40)
        self.assertEqual(set(policy['runtime_sha256']), {'libQt5Core.so.5', 'libQt5Gui.so.5',
            'libQt5Quick.so.5', 'libQt5Qml.so.5', 'libQt5Network.so.5', 'libMali_linux.so'})
        self.assertTrue(all(len(x) == 40 for x in policy['wampy_git_blobs'].values()))
        self.assertTrue(all(len(x) == 64 for x in policy['patched_sha256'].values()))

    def test_feature_dependencies_are_ordered_and_cycles_rejected(self):
        result = b.feature_header('Feature: C\nRequires: B\nFeature: B\nRequires: A\nFeature: A\nRequires:\n')
        self.assertLess(result.index(b'QT_NO_B)'), result.index(b'QT_NO_C)'))
        self.assertIn(b'defined(QT_NO_A)', result)
        with self.assertRaises(ValueError):
            b.feature_header('Feature: A\nRequires: B\nFeature: B\nRequires: A\n')

    def test_output_cannot_reuse_or_pollute_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            protected = root / 'sdk'
            protected.mkdir()
            for path in (protected, protected / 'new-build'):
                with self.assertRaises(ValueError):
                    b.output_location(path, [protected])
            self.assertEqual(b.output_location(root / 'new-build', [protected]), root / 'new-build')


if __name__ == '__main__':
    unittest.main(verbosity=2)
