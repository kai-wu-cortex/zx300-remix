"""No live device, UAC or Sony updates in this suite."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'installer'),str(ROOT / 'tools')]
import portable_host as host
import portable_windows as usb
from portable_package import plan
from portable_commit import _stage
from portable_player import boot_only
import sony_cng


class HostTest(unittest.TestCase):
    def test_sony_timeout_is_journalled_without_retry_or_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, state = Path(tmp), {}
            persist = host.journal(root, state)
            with patch.object(usb, 'check_tree'), patch.object(usb.subprocess, 'Popen') as run:
                run.return_value.wait.return_value = 0x80045214 - (1 << 32)
                usb.launch(root, {}, persist)
                run.assert_called_once()
            events = [json.loads(line) for line in (root/'events.jsonl').read_bytes().splitlines()]
            self.assertEqual([entry['phase'] for entry in events], ['sony-intent', 'awaiting-device'])
            self.assertEqual(events[-1]['sony_exit'], '0x80045214')
            self.assertEqual(state['phase'], 'awaiting-device')
            self.assertNotIn('sony_exit', state)
            self.assertFalse((root/'verified.json').exists())

    def test_existing_host_request_is_reused_only_when_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            path=work/'request.txt'
            path.write_bytes(b'original request')
            d=Mock()
            d.digest.return_value=host.sha(path.read_bytes())
            _stage(d,work,'/contents/RX'+'b'*16,'request.txt',path.read_bytes())
            d.push.assert_called_once_with(path,'/contents/RX'+'b'*16+'/request.txt')
            with self.assertRaises(ValueError):
                _stage(d,work,'/contents/RX'+'b'*16,'request.txt',b'other')
            self.assertEqual(path.read_bytes(),b'original request')
            self.assertEqual(d.push.call_count,1)

    def test_only_unmodified_boot_copy_can_continue(self):
        ident='b'*16
        root='/contents/RX'+ident+'/'
        d=Mock()
        boot='f'*64
        d.digest.return_value=boot
        d.raw.return_value=(root+'boot-before.img\n').encode()
        boot_only(d,ident,boot)
        with self.assertRaises(ValueError):
            boot_only(d,ident,'1'*64)
        for file in ('state','request.txt','new','result.txt','.partial'):
            d.raw.return_value=(root+'boot-before.img\n'+root+file+'\n').encode()
            with self.assertRaises(ValueError):
                boot_only(d,ident,boot)
        d.push.assert_not_called()

    def test_same_request_must_not_be_pushed_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            (work/'request.txt').write_bytes(b'locked')
            d=Mock()
            d.shell.side_effect=ValueError('exists')
            with self.assertRaises(ValueError):
                _stage(d,work,'/contents/RX'+'b'*16,'request.txt',b'locked')
            d.push.assert_not_called()

    def test_no_space_no_transfer(self):
        facts=dict(model=host.MODEL,source='restored-stock',battery=95,allocation=32768,
                   transactions=17,interfaces=8,free=512851968)
        budget=dict(application=442040320,bootstrap=218103808,boot_copies=33554432,
                    system=0,required=693698560)
        item=dict(facts=facts,state=dict(policy='explicit-skip'),image=b'abc',budget=budget,same=False)
        self.assertEqual(host.summary(item)['shortfall'],180846592)
        with patch.object(host,'publish') as publish, patch.object(host,'launch') as launch:
            with self.assertRaisesRegex(ValueError,'173 MiB'):
                host.install(item,None,None,None)
            publish.assert_not_called()
            launch.assert_not_called()

    def test_full_is_additional(self):
        m=dict(files={'contents/.wiliwili-zx300/ca.pem':dict(size=3072)})
        self.assertEqual(plan(m,32768,'full')['required']-
                         plan(m,32768,'explicit-skip')['required'],838860800)
        with self.assertRaises(ValueError):
            plan(m,32768,'skip')

    def test_interrupted_intent_never_replays(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            self.assertIsNone(host.last_install(home))
            ident='a'*16
            work=home/ident
            work.mkdir()
            state=dict(id=ident,source='restored-stock')
            persist=host.journal(work,state)
            persist('prepared')
            persist('sony-intent')
            with self.assertRaisesRegex(ValueError,'尚未'):
                host.last_install(home)
            self.assertEqual(len((work/'events.jsonl').read_bytes().splitlines()),2)

    def test_old_root_never_acknowledged(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            ident='a'*16
            tx=root/('RX'+ident)
            tx.mkdir()
            for name,raw in [('state',b'committed\n'),('result.txt',b'res'),('request.txt',b'req')]:
                (tx/name).write_bytes(raw)
            other=root/'NW_WM_FW.UPG'
            other.write_bytes(b'unknown')
            with patch.object(usb,'volume',return_value=('E:',root,(1,))),patch.object(usb,'flush'):
                with self.assertRaises(ValueError):
                    usb.acknowledge(None,None,ident,b'req',b'res',timeout=1,upgrade_sha=host.sha(b'expected'))
                self.assertEqual(other.read_bytes(),b'unknown')
                self.assertFalse((tx/'host-confirmed.txt').exists())
                other.rename(tx/'completed-root.UPG')
                usb.acknowledge(None,None,ident,b'req',b'res',timeout=1,upgrade_sha=host.sha(b'unknown'))
                self.assertEqual((tx/'host-confirmed.txt').read_bytes(),b'res')

    def test_cipher_empty_slot(self):
        self.assertEqual(sony_cng.crypt(b'',b'k'*16,cbc=True),b'')
        with self.assertRaises(ValueError):
            sony_cng.crypt(b'a',b'k'*16)


if __name__=='__main__':
    unittest.main()
