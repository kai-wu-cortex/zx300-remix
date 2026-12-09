"""Local cache publication safety; this does not emulate the Sony parser."""
import importlib.util
import json
from pathlib import Path
import tempfile
import tracemalloc
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('bundle',ROOT/'tools/prepare_sony_session_bundle.py')
bundle=importlib.util.module_from_spec(spec);spec.loader.exec_module(bundle)

def flac():
    stream=bytearray(34)
    stream[0:4]=b'\x10\x00\x10\x00'
    stream[10:18]=((96000<<44)|(1<<41)|(23<<36)|96000).to_bytes(8,'big')
    return b'fLaC\x80\x00\x00\x22'+stream+b'fixture-not-decoded'

class BundleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.cache=self.root/'offline';self.cache.mkdir()
        self.destination=self.root/'new-session'
    def cached(self,id='123',data=None,metadata=None,status=1):
        data=flac() if data is None else data
        (self.cache/(id+'.mp3')).write_bytes(data)
        (self.cache/(id+'.mp3.state')).write_text(f'{len(data)} {len(data)} {status}\n')
        info={'id':id,'bytes':len(data),'cached':True,'duration':1000,
              'quality':{'requested':'hires'},'cookie':'never-export','url':'https://private.invalid/'}
        if metadata:info.update(metadata)
        (self.cache/(id+'.json')).write_text(json.dumps(info))
        return data
    def test_actual_codec_not_extension_and_no_private_metadata(self):
        audio=self.cached();report=bundle.prepare(self.cache,['123','123'],self.destination)
        self.assertEqual(report['phase'],'prepared');self.assertFalse(report['runtime_ready'])
        self.assertEqual(len(report['queue']),2)
        item=report['queue'][0];self.assertEqual(item['codec'],'flac')
        self.assertEqual(item['sample_rate'],96000);self.assertEqual(item['bits_per_sample'],24)
        self.assertEqual((self.destination/item['file']).read_bytes(),audio)
        self.assertEqual(item['file'],report['queue'][1]['file'])
        self.assertTrue(item['file'].endswith('.flac'))
        text=(self.destination/'manifest.json').read_text()
        self.assertNotIn('never-export',text);self.assertNotIn('private.invalid',text)
        self.assertEqual((self.destination/'session.m3u8').read_text().splitlines(),['#EXTM3U',item['file'],item['file']])
        self.assertEqual((self.cache/'123.mp3').read_bytes(),audio)
    def test_incomplete_or_mismatched_cache_rejected_before_creation(self):
        for change in [{'status':0},{'metadata':{'bytes':1}},{'metadata':{'id':'different'}}]:
            self.cached(**change)
            with self.assertRaises(ValueError):bundle.prepare(self.cache,['123'],self.destination)
            self.assertFalse(self.destination.exists())
    def test_missing_cache_and_path_escape_rejected(self):
        self.cached()
        for ids in [[],['../123'],['123','456']]:
            with self.assertRaises((ValueError,OSError)):bundle.prepare(self.cache,ids,self.destination)
            self.assertFalse(self.destination.exists())
    def test_unknown_encoding_rejected(self):
        self.cached(data=b'ID3not-an-mp3-file')
        with self.assertRaises(ValueError):bundle.prepare(self.cache,['123'],self.destination)
    def test_existing_transaction_never_overwritten(self):
        self.cached();self.destination.mkdir();marker=self.destination/'manifest.json'
        marker.write_text('unfinished transaction')
        with self.assertRaises(FileExistsError):bundle.prepare(self.cache,['123'],self.destination)
        self.assertEqual(marker.read_text(),'unfinished transaction')
    def test_source_mutation_leaves_failure_record_not_ready_playlist(self):
        self.cached();original=bundle.copy_audio
        def mutate(source,dest):
            result=original(source,dest)
            (self.cache/'123.mp3.state').write_text('1 2 0\n')
            return result
        with mock.patch.object(bundle,'copy_audio',side_effect=mutate):
            with self.assertRaises(ValueError):bundle.prepare(self.cache,['123'],self.destination)
        report=json.loads((self.destination/'manifest.json').read_text())
        self.assertEqual(report['phase'],'failed');self.assertFalse(report['runtime_ready'])
        self.assertFalse((self.destination/'session.m3u8').exists())
    def test_three_mp3_frames_required(self):
        frame=b'\xff\xfb\x90\x00'+bytes(413)
        self.cached(data=frame*3)
        report=bundle.prepare(self.cache,['123'],self.destination)
        self.assertEqual(report['queue'][0]['codec'],'mp3')
        self.assertTrue(report['queue'][0]['file'].endswith('.mp3'))
    def test_bounded_memory_during_large_copy(self):
        self.cached(data=flac()+bytes(8*1024*1024))
        tracemalloc.start()
        try:
            bundle.prepare(self.cache,['123'],self.destination)
            _,peak=tracemalloc.get_traced_memory()
        finally:tracemalloc.stop()
        self.assertLess(peak,2*1024*1024)
    def test_disk_space_rejected_before_transaction(self):
        self.cached()
        with mock.patch.object(bundle.shutil,'disk_usage',return_value=SimpleNamespace(free=0)):
            with self.assertRaises(ValueError):bundle.prepare(self.cache,['123'],self.destination)
        self.assertFalse(self.destination.exists())
    def test_reject_symlink_source(self):
        audio=self.cached();source=self.cache/'123.mp3';source.unlink()
        target=self.root/'real.mp3';target.write_bytes(audio)
        try:source.symlink_to(target)
        except OSError:self.skipTest('host does not permit symlinks')
        with self.assertRaises(ValueError):bundle.prepare(self.cache,['123'],self.destination)

if __name__=='__main__':unittest.main()
