"""Mocked inventory only. No real USB enumeration, tool execution or firmware."""
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import struct
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch,Mock

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location('distribution_device',ROOT/'tools/inspect_distribution_device.py')
m=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(m)


class FakeVolume:
    def __init__(self,root):self.root=root;self.calls=[];self.changed=False
    def mapping(self,drive):
        self.calls.append(drive)
        return {'root':self.root,'signature':('fixture',2 if self.changed and len(self.calls)>1 else 1,0,1024)}
    def space(self,root):return {'total_bytes':16*1024**3,'free_bytes':8*1024**3}


class DistributionDevice(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='distribution-device-fixture-');self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.root=self.base/'mock-volume';self.root.mkdir();(self.root/'MUSIC').mkdir()
        self.tool=self.base/'fake-tool.bin';self.tool.write_bytes(b'fixture only - never executed')
        pin=patch.object(m,'SCSI_SHA',hashlib.sha256(self.tool.read_bytes()).hexdigest());pin.start();self.addCleanup(pin.stop)
        self.volume=FakeVolume(self.root);self.commands=[];self.model='0x23000004';self.serial='PRIVATE_SERIAL_123'

    def runner(self,argv,cwd):
        self.commands.append(argv)
        self.assertEqual(argv[:4],[str(self.tool),'-c','F:','get_dnk_prop'])
        self.assertEqual(cwd,self.tool.parent)
        return (('Model ID: '+self.model if argv[4]=='model_id' else 'Serial number: '+self.serial)+'\r\n').encode()

    def inspect(self,runner=None):
        return m.inspect_device('f:',self.tool,self.volume,runner or self.runner,lambda path:contextlib.nullcontext())

    def test_explicit_model_mapping_is_not_installation_admission(self):
        for model,product in m.MODELS.items():
            with self.subTest(model=model):
                self.model=model;result=self.inspect()
                self.assertEqual(result['product'],product);self.assertEqual(result['classification'],'stock-possible')
                self.assertFalse(result['clean_stock_verified']);self.assertFalse(result['installation_authorized'])
                self.assertFalse(result['install_plan_created']);self.assertFalse(result['device_writes'])
                self.assertFalse(result['internal_storage_verified'])
                self.assertEqual(result['firmware_version']['status'],'unknown')
        self.assertEqual({c[-1] for c in self.commands},{'model_id','serial_num'})
        self.assertEqual(set(self.volume.calls),{'F:'})

    def test_unknown_model_or_missing_music_is_unknown(self):
        self.model='0x99999999';result=self.inspect()
        self.assertEqual(result['classification'],'unknown');self.assertIsNone(result['product'])
        self.model='0x23000004';(self.root/'MUSIC').rmdir()
        self.assertEqual(self.inspect()['classification'],'unknown')

    def test_raw_serial_and_diagnostic_output_are_never_reported(self):
        def noisy(argv,cwd):return b'PRIVATE_DIAGNOSTIC\n'+self.runner(argv,cwd)
        result=self.inspect(noisy);raw=m.json_result(result)
        self.assertNotIn(self.serial,raw);self.assertNotIn('PRIVATE_DIAGNOSTIC',raw)
        self.assertEqual(result['usb_serial_sha256'],hashlib.sha256(self.serial.encode()).hexdigest())
        self.assertFalse(result['raw_serial_stored'])

    def test_only_four_whitelisted_queries_and_no_mode_switch(self):
        self.inspect()
        self.assertEqual([c[-1] for c in self.commands],['model_id','serial_num','model_id','serial_num'])
        query=m.ReadOnlyScsi(self.tool,'F:',self.runner,lambda p:contextlib.nullcontext())
        for prop in ('do_fw_upgrade','firmware_version','serial_num; reboot','model_id --write',''):
            with self.subTest(prop=prop),self.assertRaises(m.InspectionError):query.query(prop)
        self.assertEqual(len(self.commands),4)

    def test_drive_must_be_explicit_root_and_never_auto_selected(self):
        for drive in ('','F','F:\\MUSIC','\\\\server\\share','\\\\.\\F:','F: --write',None):
            with self.subTest(drive=drive),self.assertRaises(m.InspectionError):m.inspect_device(drive,self.tool,self.volume,self.runner)
        self.assertEqual(self.volume.calls,[]);self.assertEqual(self.commands,[])

    def test_unverified_tool_cannot_execute(self):
        self.tool.write_bytes(b'replacement')
        with self.assertRaises(m.InspectionError):self.inspect()
        self.assertEqual(self.commands,[])

    def test_tool_changed_during_query_refuses_result(self):
        def changed(argv,cwd):
            output=self.runner(argv,cwd);self.tool.write_bytes(b'changed');return output
        with self.assertRaises(m.InspectionError):self.inspect(changed)

    def test_serial_or_physical_mapping_change_is_refused(self):
        self.volume.changed=True
        with self.assertRaises(m.InspectionError):self.inspect()
        self.volume=FakeVolume(self.root);self.commands=[]
        def changed(argv,cwd):
            if len(self.commands)>=2:self.serial='CHANGED_SERIAL'
            return self.runner(argv,cwd)
        with self.assertRaises(m.InspectionError):self.inspect(changed)

    def test_receipts_are_presence_only_and_content_is_never_opened(self):
        tx=self.root/('RX'+'1'*16);tx.mkdir()
        for name in m.RECEIPT_MARKERS:(tx/name).write_bytes(b'PRIVATE_RECEIPT_OR_KEY')
        backup=tx/'backup';backup.mkdir();(backup/'original-secret.bin').write_bytes(b'BACKUP_SECRET')
        (self.root/'NW_WM_FW.UPG').write_bytes(b'UPG_PRIVATE_CONTENT')
        (self.root/'MUSIC'/'private-song.flac').write_bytes(b'MEDIA_SECRET')
        original_open=Path.open
        def only_tool(path,*args,**kwargs):
            self.assertEqual(path,self.tool,'Collector must not open receipts, UPG, media or backups')
            return original_open(path,*args,**kwargs)
        with patch.object(Path,'open',only_tool):result=self.inspect()
        self.assertEqual(result['classification'],'installation-markers-present')
        observed=result['visible_inventory']['transactions'][0]
        self.assertEqual(observed['receipt_markers_present'],list(m.RECEIPT_MARKERS))
        self.assertFalse(observed['receipts_validated'])
        self.assertFalse(result['visible_inventory']['update_files'][0]['contents_read'])
        self.assertNotIn('PRIVATE',m.json_result(result));self.assertNotIn('SECRET',m.json_result(result))

    def test_case_insensitive_updates_and_unknown_markers_cannot_look_stock(self):
        (self.root/'nw_wm_fw.upg').write_bytes(b'not read')
        (self.root/'rx_PRIVATE_FILE_NAME').mkdir()
        result=self.inspect();raw=m.json_result(result)
        self.assertEqual(result['classification'],'installation-markers-present')
        self.assertEqual(result['visible_inventory']['update_files'][0]['name'],'NW_WM_FW.UPG')
        self.assertEqual(result['visible_inventory']['unrecognized_install_markers'],1)
        self.assertNotIn('PRIVATE_FILE_NAME',raw)

    def test_root_and_receipt_reparse_attributes_are_refused(self):
        tx=self.root/('RX'+'1'*16);tx.mkdir();target=tx/'result.txt';target.write_bytes(b'content')
        original=Path.lstat
        for suspect in (self.root,target):
            def lstat(path,*args,**kwargs):
                value=original(path,*args,**kwargs)
                if path==suspect:return types.SimpleNamespace(st_mode=value.st_mode,st_file_attributes=m.REPARSE)
                return value
            with self.subTest(suspect=suspect),patch.object(Path,'lstat',lstat),self.assertRaises(m.InspectionError):self.inspect()

    def test_transaction_inventory_and_json_are_bounded(self):
        for i in range(3):(self.root/('RX'+format(i,'016x'))).mkdir()
        with patch.object(m,'MAX_TRANSACTIONS',2),self.assertRaises(m.InspectionError):self.inspect()
        with self.assertRaises(m.InspectionError):m.json_result({'oversized':'x'*m.MAX_JSON_BYTES})
        with patch.object(m,'MAX_ROOT_ENTRIES',2),self.assertRaises(m.InspectionError):self.inspect()

    def test_duplicate_or_oversized_tool_output_is_refused(self):
        for value in (b'Model ID: 0x23000004\nModel ID: 0x23000004\n',b'x'*(m.MAX_COMMAND_BYTES+1),b'Model ID: unknown\n'):
            with self.subTest(bytes=len(value)),self.assertRaises(m.InspectionError):self.inspect(lambda a,c:value)

    def test_invalid_space_is_refused(self):
        with patch.object(self.volume,'space',return_value={'total_bytes':10,'free_bytes':11}),self.assertRaises(m.InspectionError):self.inspect()

    def test_report_does_not_create_files(self):
        before=sorted(p.relative_to(self.base).as_posix() for p in self.base.rglob('*'))
        self.inspect()
        self.assertEqual(before,sorted(p.relative_to(self.base).as_posix() for p in self.base.rglob('*')))

    def test_cli_errors_do_not_echo_untrusted_diagnostics(self):
        for error in (m.InspectionError('RAW_SERIAL_OR_ACCOUNT'),OSError('RAW_SERIAL_OR_ACCOUNT')):
            out=io.StringIO()
            with patch.object(m,'inspect_device',side_effect=error),contextlib.redirect_stdout(out):
                result=m.main(['--drive','F:','--scsitool',str(self.tool)])
            self.assertEqual(result,2);self.assertNotIn('RAW_SERIAL',out.getvalue())
            self.assertFalse(json.loads(out.getvalue())['installation_authorized'])


class PhysicalVolumeTests(unittest.TestCase):
    """Inject the Win32 responses, never open a real disk."""
    def mapping(self, error=1, extent=b'', number=(7,3,1), partition=(0,4096,14*1024**3,1),
                drive_type=2, short=False):
        c=m.ctypes
        k=Mock()
        k.GetDriveTypeW.return_value=drive_type
        k.CreateFileW.return_value=8080
        def query(drive,buf,cap):
            buf.value=r'\Device\HarddiskVolume4'
            return len(buf.value)+1
        k.QueryDosDeviceW.side_effect=query
        self.codes=[]
        def control(handle,code,inp,ilen,out,cap,count,overlap):
            self.assertEqual(handle,8080)
            self.codes.append(code)
            if code==0x00560000:
                data=extent
            elif code==0x002d1080:
                data=struct.pack('<III',*number)
            elif code==0x00070048:
                data=struct.pack('<I4xqqI',*partition).ljust(144,b'\0')
            else:
                self.fail('Unexpected query')
            self.assertLessEqual(len(data),cap)
            c.memmove(out,data,len(data))
            count._obj.value=4 if short else len(data)
            return bool(data)
        k.DeviceIoControl.side_effect=control
        with patch.object(m,'kernel32',return_value=k),patch.object(m,'plain_directory'), \
             patch.object(c,'get_last_error',return_value=error,create=True):
            try:
                return m.WindowsVolume().mapping('F:')['signature']
            finally:
                k.CreateFileW.assert_called_once_with(r'\\.\F:',0,3,None,3,0,None)
                k.CloseHandle.assert_called_once_with(8080)

    def test_unsupported_removable_extents_have_same_handle_partition_evidence(self):
        signature=(r'\Device\HarddiskVolume4',3,4096,14*1024**3)
        for code in (1,50,87):
            with self.subTest(code=code):
                self.assertEqual(self.mapping(error=code),signature)
                self.assertEqual(self.codes,[0x00560000,0x002d1080,0x00070048])
        self.assertEqual(self.mapping(extent=struct.pack('<I4xI4xqq',1,*signature[1:])),signature)
        self.assertEqual(self.codes,[0x00560000])

    def test_conflicting_or_untrusted_mapping_never_selects_another_path(self):
        for bad in (dict(error=5),dict(error=234),dict(drive_type=3),
                    dict(extent=struct.pack('<I4xI4xqq',2,3,0,2048)),
                    dict(extent=struct.pack('<I4xI4xqq',1,3,0,0)),
                    dict(extent=b'\1\0\0\0')):
            with self.subTest(info=bad),self.assertRaisesRegex(m.InspectionError,'single-physical'):
                self.mapping(**bad)
            self.assertEqual(self.codes,[0x00560000])
        for bad in (dict(number=(7,3,2)),dict(number=(7,0xffffffff,1)),dict(number=(2,3,1)),
                    dict(partition=(0,-1,2048,1)),dict(partition=(0,0,0,1)),dict(short=True)):
            with self.subTest(info=bad),self.assertRaises(m.InspectionError):
                self.mapping(**bad)
        with self.assertRaisesRegex(m.InspectionError,'volume-mapping-unavailable'):
            self.mapping(error=21)


class HostOnlyChecks(unittest.TestCase):
    def test_production_pin_matches_existing_packager(self):
        tree=ast.parse((ROOT/'tools/package_native_windows.py').read_text(encoding='utf-8'))
        expected=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign)
                      and any(isinstance(t,ast.Name) and t.id=='SCSI_SHA' for t in n.targets))
        self.assertEqual(m.SCSI_SHA,expected)

    def test_python38_syntax_not_runtime_or_windows7_validation(self):
        ast.parse((ROOT/'tools/inspect_distribution_device.py').read_text(encoding='utf-8'),feature_version=(3,8))

    def test_bounded_process_runner_uses_no_shell_and_refuses_pipe_overflow(self):
        for data,ok in ((b'Model ID: 0x23000004\n',True),(b'x'*(m.MAX_COMMAND_BYTES+1),False)):
            proc=Mock();proc.stdout=io.BytesIO(data);proc.stderr=io.BytesIO(b'');proc.wait.return_value=0
            with patch.object(m.subprocess,'Popen',return_value=proc) as create:
                if ok:self.assertEqual(m.bounded_run(['fixture'],'local'),data)
                else:
                    with self.assertRaises(m.InspectionError):m.bounded_run(['fixture'],'local')
                self.assertIs(create.call_args.kwargs['shell'],False)
                self.assertEqual(create.call_args.kwargs['stdin'],subprocess.DEVNULL)

    def test_volume_backend_does_not_enumerate_or_write(self):
        source=(ROOT/'tools/inspect_distribution_device.py').read_text(encoding='utf-8')
        self.assertNotIn('GetLogicalDrives',source)
        for action in ('FlushFileBuffers','SetVolume','FSCTL_LOCK_VOLUME','adb.exe','do_fw_upgrade'):
            self.assertNotIn(action,source)


if __name__=='__main__':unittest.main()
