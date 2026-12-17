# SPDX-License-Identifier: MIT
from pathlib import Path
import importlib.util,json,re,unittest
import build,patch_entry

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent

class SourceTests(unittest.TestCase):
    def test_launcher_is_separate(self):
        before=(ROOT/'resources/astrapod/SonyWiliEntry.qml').read_text(encoding='utf-8')
        after=patch_entry.patch_entry(before)
        self.assertIn('ZX300_GAME_HUB_V1_BEGIN',after)
        self.assertIn('file:///contents/zx300-games/Hub.qml',after)
        self.assertIn('function uninstall(){if(mergeOpen)mergeClose();',after)
        self.assertNotIn('function mergeEngineFactory',after)
        with self.assertRaises(ValueError):patch_entry.patch_entry(after)

    def test_bundle_fingerprint(self):
        orig=(ROOT/'resources/astrapod/SonyWiliEntry.qml').read_text(encoding='utf-8')
        bundle='var fingerprint="'+('a'*64)+'";\nvar w=Qt.createQmlObject('+json.dumps(orig)+',root,"Wili.qml");'
        changed=patch_entry.patch_bundle(bundle)
        self.assertNotIn('a'*64,changed)
        self.assertIn('ZX300_GAME_HUB_V1_BEGIN',changed)
        self.assertNotIn('function mergeEngineFactory',changed)

    def test_no_mock_engine_in_template(self):
        template=(HERE/'games/Merge2048.qml.in').read_text()
        self.assertEqual(template.count('/*__RUST_ASMJS__*/'),1)
        self.assertNotIn('Integration fixture only',template)
        self.assertNotIn('next_seed:function(s){return s+1;}',template)
        hub=(HERE/'games/Hub.qml.in').read_text()
        self.assertIn('Qt.createComponent(url)',hub)
        self.assertIn('comp.errorString()',hub)
        self.assertIn('__MERGE_RUNTIME_PATH__',hub)
        self.assertEqual(len(list((HERE/'games').glob('*.qml'))),5)

    def test_memory_guard(self):
        names={'HEAP8':'Int8Array','HEAP16':'Int16Array','HEAP32':'Int32Array','HEAPU8':'Uint8Array','HEAPU16':'Uint16Array','HEAPU32':'Uint32Array','HEAPF32':'Float32Array','HEAPF64':'Float64Array'}
        # A minimal allocation-only fixture tests the guard, not the game.
        lines=['var buffer = new ArrayBuffer(65536);']+[f'var {n} = new {t}(buffer);' for n,t in names.items()]
        lines+=['var newBuffer = new ArrayBuffer(Math_imul(newPages, 65536));','var newHEAP8 = new Int8Array(newBuffer);','newHEAP8.set(HEAP8);']+[f'{n} = new {t}(newBuffer);' for n,t in names.items()]
        code='\n'.join(lines)
        fixed=build.fix_unused_memory(code)
        self.assertIn('ZX300_ARRAYBUFFER_FIX_V1',fixed)
        self.assertNotIn('new ArrayBuffer(',fixed)
        with self.assertRaises(ValueError):build.fix_unused_memory(code+'\nHEAP32[0]=3;')

if __name__=='__main__':unittest.main()
