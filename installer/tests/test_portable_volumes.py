"""Only in-memory PnP fixtures and local temp folders. No USB or updater access."""
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'installer'), str(ROOT/'tools')]
import portable_windows as usb

DISK = r'USBSTOR\DISK&VEN_SONY&PROD_WALKMAN&REV_1.00\MockDisk&'
PARENT = r'USB\VID_054C&PID_0C70\MockZx_AbC'
IFACE = r'USB\VID_054C&PID_0C70&MI_00\6&12a3b4&0000'
DNK = sha256(b'MockDnk').hexdigest()
SIZE = 14 * 1024**3


class VolumeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.nodes = [(DISK+'1', (IFACE, PARENT), 'card'),
                      (DISK+'0', (IFACE, PARENT), 'internal')]
        self.numbers = {'card': 1, 'internal': 3, r'\\.\D:': 1, r'\\.\F:': 3}
        self.mapping = {'root': self.root, 'signature': ('volumeX', 3, 0, SIZE)}
        self.space = {'total_bytes': SIZE, 'free_bytes': SIZE-32768}
        self.hardware = ('WALKMAN', 'FAT32', 32768)
        self.identity = ('0x23000004', DNK)

        def mapping(drive):
            self.assertEqual(drive, 'F:', 'unrelated filesystem accessed')
            return self.mapping.copy()

        def scsi(tool, drive):
            self.assertEqual(drive, 'F:', 'unrelated device queried')
            return Mock(identity=lambda: self.identity)

        self.windows = Mock(mapping=mapping, space=lambda root: self.space.copy())
        for name, func in {
            '_walkman_nodes': lambda: list(self.nodes),
            '_removable_drives': lambda: ('D:', 'F:'),
            '_disk_number': lambda path: self.numbers.get(path),
            '_volume_geometry': lambda root: self.hardware,
            'ReadOnlyScsi': scsi,
            'WindowsVolume': lambda: self.windows,
        }.items():
            stub = patch.object(usb, name, func)
            stub.start()
            self.addCleanup(stub.stop)

    def test_empty_internal_and_card_require_no_music_or_rx(self):
        self.assertEqual(usb.mounted_device(),sha256(b'MockZx_AbC').hexdigest())
        obs = usb.first_volume('tool')
        self.assertEqual(obs['selection'], ('F:', self.root, self.mapping['signature']))
        self.assertEqual(obs['device_sha256'], sha256(b'MockZx_AbC').hexdigest())
        self.assertEqual(obs['usb_serial_sha256'], DNK)
        self.assertEqual(obs['model'], '0x23000004')
        self.assertEqual((obs['allocation'],obs['free'],obs['total']), (32768,SIZE-32768,SIZE))
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertNotIn('MockZx', repr(obs))

    def test_direct_usb_parent_without_card(self):
        self.nodes = [(DISK+'0', (PARENT.replace('0C70','0B8B'),), 'internal')]
        self.assertEqual(usb.first_volume('tool')['selection'][0], 'F:')

    def test_empty_reader_and_transient_not_ready_do_not_block_the_internal_disk(self):
        # Ignore an unrelated empty card reader. A newly enabled WALKMAN
        # can have a disk number before its filesystem is available.
        self.numbers.pop(r'\\.\D:')
        for code in (21,1112,1167):
            exc=PermissionError()
            exc.winerror=code
            with self.subTest(code=code), patch.object(usb.time,'sleep') as wait, \
                 patch.object(self.windows,'mapping',side_effect=[exc]+[self.mapping]*4) as read:
                self.assertEqual(usb.first_volume('tool')['selection'][0],'F:')
                self.assertEqual(read.call_count,5)
                self.assertEqual({call.args[0] for call in read.call_args_list},{'F:'})
                wait.assert_called_once()

    def test_bounded_wait_never_follows_a_different_player(self):
        changed=[(DISK+'0',(IFACE,PARENT+'2'),'other')]
        with patch.object(usb.time,'sleep'), \
             patch.object(usb,'_walkman_nodes',side_effect=[self.nodes,changed]), \
             patch.object(self.windows,'mapping',side_effect=usb.InspectionError('volume-mapping-unavailable')) as read:
            with self.assertRaisesRegex(ValueError,'变化'):
                usb.first_volume('tool')
            read.assert_called_once()
        with patch.object(usb.time,'sleep') as wait, \
             patch.object(self.windows,'mapping',side_effect=usb.InspectionError('volume-mapping-unavailable')):
            with self.assertRaisesRegex(usb.InspectionError,'volume-mapping-unavailable'):
                usb.first_volume('tool')
            self.assertGreater(wait.call_count,0)
            self.assertLessEqual(wait.call_count,30)

    def test_busy_or_untrusted_are_not_interchangeable(self):
        for failure in (PermissionError(),usb.InspectionError('single-physical-target-unverified'),
                        usb.InspectionError('reparse-or-symlink-refused')):
            with self.subTest(error=failure), patch.object(usb.time,'sleep') as wait, \
                 patch.object(self.windows,'mapping',side_effect=failure):
                with self.assertRaises(type(failure)):
                    usb.first_volume('tool')
                wait.assert_not_called()

    def test_pnp_hint_does_not_open_an_offline_drive(self):
        with patch.object(usb,'_disk_number',side_effect=AssertionError('disk opened')), \
             patch.object(usb,'_removable_drives',side_effect=AssertionError('drive enumerated')):
            self.assertEqual(usb.mounted_device(),sha256(b'MockZx_AbC').hexdigest())

    def test_sd_or_unrelated_volume_alone_is_never_selected(self):
        self.nodes = self.nodes[:1]
        self.assertFalse(usb.mounted_device())
        with self.assertRaises(ValueError):
            usb.first_volume('tool')
        self.nodes = []
        self.assertFalse(usb.mounted_device())

    def test_reject_ambiguous_targets_even_if_one_is_only_a_card(self):
        for node in [(DISK+'0',(IFACE,PARENT),'second'),
                     (DISK+'1',(IFACE,PARENT+'2'),'second')]:
            with self.subTest(node=node), patch.object(usb,'_walkman_nodes', return_value=self.nodes+[node]):
                with self.assertRaises(ValueError):
                    usb.first_volume('tool')
        self.numbers[r'\\.\D:'] = 3
        with self.assertRaises(ValueError):
            usb.first_volume('tool')

    def test_reject_unverified_identity_and_lun(self):
        for parents in [(PARENT.replace('054C','DEAD'),), (IFACE,), (IFACE,PARENT.replace('0C70','0B8D')),
                        (PARENT.replace('MockZx_AbC','6&abc&0&7'),), (PARENT.replace('0C70','AAAA'),)]:
            self.nodes = [(DISK+'0',parents,'internal')]
            with self.subTest(parents=parents), self.assertRaises(ValueError):
                usb.first_volume('tool')
        self.nodes = [(DISK+'2',(PARENT,),'internal')]
        with self.assertRaises(ValueError):
            usb.first_volume('tool')

    def test_mismatched_disk_geometry_and_model_block_rechecks(self):
        for geometry in [('WALKMAN','exFAT',32768),('WALKMAN','FAT32',123),
                         ('SD CARD','FAT32',32768)]:
            self.hardware = geometry
            with self.subTest(geometry=geometry), self.assertRaises(ValueError):
                usb.first_volume('tool',pristine=False)
        self.hardware = ('WALKMAN','FAT32',32768)
        self.space['total_bytes'] = 64*1024**3
        with self.assertRaises(ValueError):
            usb.first_volume('tool',pristine=False)
        self.space['total_bytes'] = SIZE
        self.identity = ('0x23000006', DNK)
        with self.assertRaises(ValueError):
            usb.first_volume('tool',pristine=False)
        self.identity = ('0x23000004', DNK)
        self.mapping['signature'] = ('volumeX', 99, 0, SIZE)
        with self.assertRaises(ValueError):
            usb.first_volume('tool',pristine=False)

    def test_unused_legacy_archive_is_never_opened_or_removed(self):
        import portable_factory
        archive=self.root/'userdata.tar.gz'
        archive.write_bytes(b'not an install input')
        self.assertFalse(usb.storage_history(self.root))
        self.assertEqual(usb.first_volume('tool')['model'],'0x23000004')
        portable_factory.check_root(self.root)
        (self.root/'NW_WM_FW.UPG').write_bytes(b'pending')
        with self.assertRaisesRegex(ValueError,'NW_WM_FW.UPG'):
            usb.storage_history(self.root)
        self.assertEqual(archive.read_bytes(),b'not an install input')
        archive.unlink()
        archive.mkdir()
        with self.assertRaises((usb.InspectionError,ValueError)):
            usb.storage_history(self.root)
        with self.assertRaises(ValueError):
            portable_factory.check_root(self.root)

    def test_standard_model_explains_the_mismatch_before_writes(self):
        for model in ('0x23000006','0x23000007'):
            self.identity=(model,DNK)
            with self.assertRaisesRegex(ValueError,'NW-ZX300 .*NW-ZX300A'):
                usb.first_volume('tool')

    def test_unknown_history_never_becomes_clean_stock(self):
        for name in ('RX'+'a'*16,'ZX300-RESTORE-old','.zx300-native-update.lock',
                     'NW_WM_FW.UPG','CFW','ZX300-Remix.request'):
            path = self.root/name
            if name in ('NW_WM_FW.UPG','ZX300-Remix.request','.zx300-native-update.lock'):
                path.write_bytes(b'preserve')
            else:
                path.mkdir()
            with self.subTest(name=name), self.assertRaises(ValueError):
                usb.first_volume('tool')
            obs = usb.first_volume('tool',pristine=False)
            self.assertEqual(obs['device_sha256'],sha256(b'MockZx_AbC').hexdigest())
            if path.is_dir():
                path.rmdir()
            else:
                self.assertEqual(path.read_bytes(),b'preserve')
                path.unlink()

    def test_changed_parent_or_dnk_between_observations_rejected(self):
        replacement = [(DISK+'0',(IFACE,PARENT+'2'),'internal')]
        with patch.object(usb,'_walkman_nodes',side_effect=[self.nodes,replacement]):
            with self.assertRaises(ValueError):
                usb.first_volume('tool')
        with patch.object(usb,'ReadOnlyScsi') as scsi:
            scsi.return_value.identity.side_effect=[self.identity, ('0x23000004','b'*64)]
            with self.assertRaises(ValueError):
                usb.first_volume('tool',pristine=False)

    def test_music_or_sd_cannot_select_an_upgrade_destination(self):
        (self.root/'MUSIC').mkdir()
        (self.root/('RX'+'d'*16)).mkdir()
        with self.assertRaisesRegex(ValueError,'播放器发生变化'):
            usb.volume('tool',DNK,device='f'*64)
        target=sha256(b'MockZx_AbC').hexdigest()
        self.assertEqual(usb.volume('tool',DNK,device=target)[0],'F:')
        self.nodes=self.nodes[:1]
        with self.assertRaises(ValueError):
            usb.volume('tool',DNK,device=target)

    def test_upgrade_needs_both_matching_identity_and_rx(self):
        with patch.object(usb,'kernel32',return_value=Mock(GetLogicalDrives=lambda: 0)):
            with self.assertRaises(ValueError):
                usb.volume('tool',DNK)
            (self.root/('RX'+'e'*16)).mkdir()
            with self.assertRaises(ValueError):
                usb.volume('tool','a'*64)
            self.assertEqual(usb.volume('tool',DNK),('F:',self.root,self.mapping['signature']))


@unittest.skipUnless(sys.platform=='win32','Windows ABI fixtures')
class NativeLayoutTests(unittest.TestCase):
    # Replace DLL entry points before querying anything. Assert the native
    # binary layouts as consumed by both 32-bit and 64-bit Windows Python.
    def test_interface_detail_and_parent_instance_path(self):
        c = usb.c
        path = r'\\?\usbstor#disk&ven_sony&prod_walkman#mock'
        ids = {4:DISK+'0', 5:IFACE, 6:PARENT}
        api, cm = Mock(), Mock()
        api.SetupDiGetClassDevsW.return_value = 9090
        api.SetupDiEnumDeviceInterfaces.side_effect = [1,0]

        def detail(h, iface, buf, size, returned, dev):
            self.assertEqual(h,9090)
            self.assertEqual(iface._obj.size,32 if c.sizeof(c.c_void_p)==8 else 28)
            self.assertEqual(dev._obj.size,iface._obj.size)
            self.assertEqual(c.c_uint32.from_buffer(buf).value,8 if c.sizeof(c.c_void_p)==8 else 6)
            raw = (path+'\0').encode('utf-16-le')
            c.memmove(c.addressof(buf)+4,raw,len(raw))
            returned._obj.value = 4+len(raw)
            dev._obj.value = 4
            return 1

        def instance(dev, buf, capacity, flags):
            buf.value = ids[dev]
            return 0

        def parent(ptr, dev, flags):
            ptr._obj.value = dev+1
            return 0

        api.SetupDiGetDeviceInterfaceDetailW.side_effect = detail
        cm.CM_Get_Device_IDW.side_effect = instance
        cm.CM_Get_Parent.side_effect = parent
        with patch.object(c,'WinDLL',side_effect=[api,cm]),patch.object(c,'get_last_error',return_value=259):
            self.assertEqual(usb._walkman_nodes(),[(DISK+'0',(IFACE,PARENT),path)])
        api.SetupDiDestroyDeviceInfoList.assert_called_once_with(9090)

    def test_device_number_access_and_geometry(self):
        k = Mock()
        k.CreateFileW.return_value = 8080
        def control(h, code, inp, ilen, out, olen, received, overlap):
            self.assertEqual((h,code,olen),(8080,0x2d1080,12))
            out._obj[:] = [7,3,0]
            received._obj.value = olen
            return 1
        def info(root,label,size,serial,maximum,flags,fs,n):
            label.value,fs.value = 'Walkman','Fat32'
            return 1
        def space(root,clusters,bps,free,total):
            clusters._obj.value,bps._obj.value = 64,512
            return 1
        k.DeviceIoControl.side_effect = control
        k.GetVolumeInformationW.side_effect = info
        k.GetDiskFreeSpaceW.side_effect = space
        with patch.object(usb,'kernel32',return_value=k):
            self.assertEqual(usb._disk_number('mock-disk'),3)
            k.CreateFileW.assert_called_once_with('mock-disk',0,7,None,3,0,None)
            k.CloseHandle.assert_called_once_with(8080)
            self.assertEqual(usb._volume_geometry('mock-root'),('WALKMAN','FAT32',32768))
            k.GetLogicalDrives.return_value = (1<<3) | (1<<5)
            k.GetDriveTypeW.side_effect = [3,2]
            self.assertEqual(list(usb._removable_drives()),['F:'])
