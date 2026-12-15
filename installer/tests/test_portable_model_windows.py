"""Model propagation on local fixtures only; no USB, ADB or Sony process."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'installer'), str(ROOT/'tools')]
import portable_package as package
import portable_windows as usb
from portable_contract import sha

GIB = 1024**3
SMALL = '0x23000004'
LARGE = '0x23000006'
DEVICE = 'a'*64
DNK = 'b'*64
IDENT = '1'*16


class ModelVolumeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.model, self.size = SMALL, 14*GIB
        self.target = ('F:', 3, DEVICE)
        self.windows = Mock(mapping=lambda drive: self.mapping(), space=lambda root: {
            'total_bytes': self.size, 'free_bytes': self.size-32768})
        for name, replacement in {
            '_primary_node': lambda: ('internal', DEVICE),
            '_mounted_primary': lambda *args: self.target,
            '_volume_geometry': lambda root: ('WALKMAN', 'FAT32', 32768),
            'ReadOnlyScsi': lambda *args: Mock(identity=lambda: (self.model, DNK)),
            'WindowsVolume': lambda: self.windows,
        }.items():
            stub = patch.object(usb, name, replacement)
            stub.start()
            self.addCleanup(stub.stop)

    def mapping(self):
        return {'root': self.root, 'signature': ('volume', 3, 0, self.size)}

    def test_each_model_requires_its_own_internal_capacity(self):
        for model, size in ((SMALL, 14*GIB), (LARGE, 58*GIB)):
            with self.subTest(model=model):
                self.model, self.size = model, size
                facts = usb.first_volume('fixture', pristine=False)
                self.assertEqual((facts['model'], facts['total']), (model, size))
                self.assertEqual(facts['device_sha256'], DEVICE)
                self.assertEqual(list(self.root.iterdir()), [])
        for model, size in ((SMALL, 58*GIB), (LARGE, 14*GIB),
                            (SMALL, 10*GIB-1), (SMALL, 16*GIB+1),
                            (LARGE, 50*GIB-1), (LARGE, 64*GIB+1)):
            with self.subTest(model=model, size=size), self.assertRaises(ValueError):
                self.model, self.size = model, size
                usb.first_volume('fixture', pristine=False)

    def test_unknown_models_never_reach_volume_geometry(self):
        for model in ('0x23000001', '0x23000007'):
            self.model, self.size = model, 58*GIB
            with self.subTest(model=model), patch.object(usb, '_volume_geometry') as geometry:
                with self.assertRaises(ValueError):
                    usb.first_volume('fixture', pristine=False)
                geometry.assert_not_called()

    def test_two_observations_cannot_change_model(self):
        facts = usb.first_volume('fixture', pristine=False)
        with patch.object(usb, '_first_snapshot', side_effect=[facts, dict(facts, model=LARGE)]):
            with self.assertRaises(ValueError):
                usb.first_volume('fixture', pristine=False)

    def test_upgrade_requires_exact_selected_model_not_just_supported_model(self):
        (self.root/('RX'+IDENT)).mkdir()
        self.assertEqual(usb.volume('fixture', DNK, device=DEVICE)[0], 'F:')
        self.model, self.size = LARGE, 58*GIB
        self.assertEqual(usb.volume('fixture', DNK, device=DEVICE, model=LARGE)[0], 'F:')
        with self.assertRaises(ValueError):
            usb.volume('fixture', DNK, device=DEVICE)
        self.model = SMALL
        with self.assertRaises(ValueError):
            usb.volume('fixture', DNK, device=DEVICE, model=LARGE)
        for model in ('0x23000001', '0x23000007'):
            with self.subTest(model=model), self.assertRaises(ValueError):
                usb.volume('fixture', DNK, device=DEVICE, model=model)

    def test_wait_retains_selected_model(self):
        with patch.object(usb, 'volume', return_value=self.target) as volume:
            self.assertEqual(usb.wait_volume('fixture', DNK, device=DEVICE, model=LARGE), self.target)
            volume.assert_called_once_with('fixture', DNK, device=DEVICE, model=LARGE)

    def receipt(self):
        tx = self.root/('RX'+IDENT)
        tx.mkdir()
        for name, data in {'state': b'committed\n', 'request.txt': b'request',
                           'result.txt': b'result'}.items():
            (tx/name).write_bytes(data)
        return tx

    def test_factory_ack_rejects_same_device_with_different_model(self):
        tx = self.receipt()
        info = dict(device_sha256=DEVICE, usb_serial_sha256=DNK, model=SMALL,
                    selection=('F:', self.root, self.mapping()['signature']))
        with patch.object(usb, 'first_volume', return_value=info), patch.object(usb, 'flush'):
            with self.assertRaises(ValueError):
                usb.acknowledge('fixture', DNK, IDENT, b'request', b'result',
                                timeout=1, device=DEVICE, model=LARGE)
        self.assertFalse((tx/'host-confirmed.txt').exists())
        info['model'] = LARGE
        with patch.object(usb, 'first_volume', return_value=info), patch.object(usb, 'flush'):
            usb.acknowledge('fixture', DNK, IDENT, b'request', b'result',
                            timeout=1, device=DEVICE, model=LARGE)
        self.assertEqual((tx/'host-confirmed.txt').read_bytes(), b'result')

    def test_restore_ack_forwards_selected_model_on_every_check(self):
        self.receipt()
        selection = ('F:', self.root, self.mapping()['signature'])
        with patch.object(usb, 'volume', return_value=selection) as volume, patch.object(usb, 'flush'):
            usb.acknowledge('fixture', DNK, IDENT, b'request', b'result', timeout=1, model=LARGE)
        self.assertEqual(volume.call_args_list, [call('fixture', DNK, model=LARGE)]*2)

    def test_publish_rechecks_selected_model_and_rejects_damaged_image(self):
        self.model, self.size = LARGE, 58*GIB
        previous = dict(id='2'*16, nonce='c'*64, manifest='d'*64, policy='full', upg='e'*64)
        tx = self.root/('RX'+previous['id'])
        tx.mkdir()
        result = ('RXR1\n{id}\n{nonce}\nverified\n{manifest}\n'.format(**previous)).encode()
        request = ('RX1\n{id}\n{nonce}\n{policy}\n{usb}\n{upg}\n'.format(usb=DNK, **previous)).encode()
        for name, data in {'state': b'committed\n', 'result.txt': result,
                           'host-confirmed.txt': result, 'request.txt': request}.items():
            (tx/name).write_bytes(data)
        selection = ('F:', self.root, self.mapping()['signature'])
        args = ('fixture', DNK, selection, previous, sha(b'image'), IDENT, 'f'*64)
        with patch.object(usb, 'volume', return_value=selection) as volume, patch.object(usb, 'flush'):
            with self.assertRaises(ValueError):
                usb.publish(*args, b'damaged', b'new-request', None, 1, device=DEVICE, model=LARGE)
            self.assertFalse((self.root/('ZX300-Remix.request.'+IDENT)).exists())
            volume.reset_mock()
            usb.publish(*args, b'image', b'new-request', None, 1, device=DEVICE, model=LARGE)
            self.assertEqual(volume.call_args_list,
                             [call('fixture', DNK, device=DEVICE, model=LARGE)]*2)


class SonyModelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root/'source'
        self.source.mkdir()
        self.dest = self.root/'sony'
        self.files = {'SoftwareUpdateTool.exe': b'vendor-exe', 'Data/App/WmFwUpdater.dll': b'vendor-dll'}
        for name, data in self.files.items():
            path = self.source/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        xml = ET.Element('Update')
        common = ET.SubElement(xml, 'Common')
        ET.SubElement(common, 'Version').text = '2.02'
        ET.SubElement(common, 'SWPackageWritePathName').text = '\\NW_WM_FW.UPG'
        group = ET.SubElement(xml, 'Devices')
        for name in ('NW-ZX300A', 'NW-ZX300'):
            for index in range(4):
                device = ET.SubElement(group, 'Device')
                ET.SubElement(device, 'DevicePropertyProductInfo').text = name
                ET.SubElement(device, 'OriginalRule').text = str(index)
        self.xml = xml
        self.xml_path = self.source/'Data/Device/SWUpdate.xml'
        self.xml_path.parent.mkdir(parents=True)
        self.write_xml()
        for index in range(14):
            (self.source/f'Data/public-{index}.txt').write_bytes(b'public')
        stub = patch.object(package, 'SONY_FILES', {name: sha(data) for name, data in self.files.items()})
        stub.start()
        self.addCleanup(stub.stop)

    def write_xml(self):
        self.xml_path.write_bytes(ET.tostring(self.xml))

    def test_each_model_keeps_only_its_four_original_sony_rules(self):
        for model, name in ((SMALL, 'NW-ZX300A'), (LARGE, 'NW-ZX300')):
            with self.subTest(model=model):
                dest = self.root/model
                hashes = package.sony_copy(self.source, dest, b'image', sha(b'image'), model=model)
                package.check_tree(dest, hashes)
                result = ET.parse(dest/'Data/Device/SWUpdate.xml')
                self.assertEqual(result.findtext('Common/Version'), '2.02')
                self.assertEqual(result.findtext('Common/SWPackageWritePathName'), '\\NW_WM_FW.UPG')
                devices = result.findall('Devices/Device')
                self.assertEqual([d.findtext('DevicePropertyProductInfo') for d in devices], [name]*4)
                self.assertEqual([d.findtext('OriginalRule') for d in devices], ['0','1','2','3'])
                self.assertEqual((dest/package.UPG).read_bytes(), b'image')
                self.assertEqual(len(hashes), 18)
        self.assertEqual(len(ET.parse(self.xml_path).findall('Devices/Device')), 8)

    def test_bad_model_or_damaged_firmware_never_creates_destination(self):
        for model, image in (('0x23000001', b'image'), ('0x23000007', b'image'), (LARGE, b'damaged')):
            with self.subTest(model=model, image=image), self.assertRaises(ValueError):
                package.sony_copy(self.source, self.dest, image, sha(b'image'), model=model)
            self.assertFalse(self.dest.exists())

    def test_changed_vendor_binary_is_still_rejected(self):
        (self.source/'SoftwareUpdateTool.exe').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            package.sony_copy(self.source, self.dest, b'image', sha(b'image'), model=LARGE)
        self.assertFalse((self.dest/package.UPG).exists())

    def test_missing_selected_product_rule_is_rejected(self):
        group = self.xml.find('Devices')
        group.remove(list(group)[-1])
        self.write_xml()
        with self.assertRaises(ValueError):
            package.sony_copy(self.source, self.dest, b'image', sha(b'image'), model=LARGE)
        self.assertFalse((self.dest/package.UPG).exists())

    def test_reinstall_proof_preserves_profile_model_and_refuses_unknown(self):
        boot = self.root/'installer/bootstrap'
        boot.mkdir(parents=True)
        (boot/'run-stock.sh').write_bytes(b'run')
        (boot/'enable-adb.sh').write_bytes(b'adb')
        record = dict(profile=dict(model_id=SMALL, device_sha256=DEVICE),
                      verification_sha256='c'*64, history_sha256='d'*64,
                      journal=dict(prior='2'*16, id='3'*16))
        with patch.object(package, 'read_upstream', return_value=b'upstream') as upstream, \
             patch.object(package.stock_bootstrap, 'build', return_value=(b'image', None, 'script')) as build, \
             patch.object(package.sony_upg, 'unpack', return_value=[b'script']+[b'']*10), \
             patch.object(package.sony_upg, 'pack', return_value=b'image'):
            for model in (SMALL, LARGE):
                record['profile']['model_id'] = model
                image, proof = package.prepare_reinstall(self.root, record, IDENT, 'e'*64, 'full')
                self.assertEqual((image, proof['model']), (b'image', model))
                self.assertEqual(build.call_args.kwargs['restored']['profile']['model_id'], model)
            for model in ('0x23000001', '0x23000007'):
                record['profile']['model_id'] = model
                upstream.reset_mock()
                with self.assertRaises(ValueError):
                    package.prepare_reinstall(self.root, record, IDENT, 'e'*64, 'full')
                upstream.assert_not_called()


if __name__ == '__main__':
    unittest.main()
