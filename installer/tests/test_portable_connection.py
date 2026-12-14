"""Windows discovery fixtures. Never contact a live ADB server or start an update."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'installer'), str(ROOT/'tools')]
import portable_host as host
import portable_player as player

HEADER = b'List of devices attached\r\n'
READY = HEADER + b'PLAYER_1\tdevice\r\n\r\n'


class ConnectionTests(unittest.TestCase):
    def test_missing_environment_uses_same_windows_user_and_never_the_current_directory(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,LOCALAPPDATA=''), \
             patch.object(host.windows,'local_application_data',return_value=Path(tmp),create=True):
            self.assertEqual(host.ledger('c'*64),Path(tmp)/'ZX300-Remix'/'portable'/('c'*64))
            self.assertFalse(list(Path(tmp).iterdir()))
        with patch.dict(os.environ,LOCALAPPDATA='relative'):
            with self.assertRaisesRegex(ValueError,'Windows'):
                host.ledger('c'*64)

    def test_transient_sharing_violation_retries_only_the_prewrite_read(self):
        error=PermissionError()
        error.winerror=32
        with patch.object(host.time,'sleep'),patch.object(host,'check_package',side_effect=[error,123]) as read:
            self.assertEqual(host.startup_read(read),123)
            self.assertEqual(read.call_count,2)
        for failure in (PermissionError(),ValueError('hash mismatch')):
            with patch.object(host,'check_package',side_effect=failure) as read:
                with self.assertRaises(type(failure)):
                    host.startup_read(read)
                read.assert_called_once()

    def test_usb_status_timeout_retries_only_the_read_on_the_same_player(self):
        from unittest.mock import Mock
        expected='5'*64
        d=Mock(serial_digest=expected)
        d.shell.side_effect=[subprocess.TimeoutExpired('private',10),'ready']
        with patch.object(host,'unique',return_value=d) as connect,patch.object(host.time,'sleep'):
            self.assertIs(host.wait_internal(expected,host.Progress()),d)
            self.assertEqual(connect.call_count,2)
            self.assertTrue(all(call.kwargs['expected']==expected for call in connect.call_args_list))
            self.assertEqual(d.shell.call_args_list[0],d.shell.call_args_list[1])
            d.push.assert_not_called()
            d.reboot.assert_not_called()

    def test_windowless_adb_subprocess_does_not_inherit_console_input(self):
        with patch.object(subprocess,'run',return_value=subprocess.CompletedProcess([],0,HEADER)) as proc:
            self.assertEqual(player.run(['adb','devices']),HEADER)
            self.assertEqual(proc.call_args.kwargs['stdin'],subprocess.DEVNULL)

    def test_errors_identify_stage_and_never_include_private_data(self):
        for error,expected in [
            (PermissionError('C:/私人路径/secret'), '权限'),
            (subprocess.TimeoutExpired(['adb','-s','PLAYER_1'],10), '超时'),
            (KeyError('private-row'), 'KeyError'),
            (host.windows.InspectionError('single-physical-target-unverified'), '内置盘'),
            (host.windows.InspectionError('usb-query-failed'), 'USB'),
            (host.windows.InspectionError('secret'), '检查'),
            (UnicodeDecodeError('utf-8',b'private',1,2,'secret'), '编码'),
        ]:
            with self.subTest(error=type(error).__name__):
                text=host.failure_message(error,'history')
                self.assertIn('历史',text)
                self.assertIn(expected,text)
                self.assertIn('未写入',text)
                self.assertNotRegex(text,r'PLAYER_1|secret|private|私人路径|如 Sony')

    def test_unready_media_does_not_ask_for_admin(self):
        for code in (21,1112,1167):
            error=PermissionError('unavailable')
            error.winerror=code
            text=host.failure_message(error,'drive')
            self.assertIn('未就绪',text)
            self.assertNotIn('权限',text)
            self.assertNotIn('管理员',text)

    def test_post_transfer_errors_must_not_claim_clean_preflight(self):
        for phase in ('staging','sony','bootstrap','receipt','verify'):
            text=host.failure_message(OSError('unsafe'),phase)
            self.assertNotIn('未写入',text)
            self.assertIn('保留',text)
            self.assertIn('不要',text)
            self.assertNotIn('unsafe',text)

    def test_busy_windows_volume_only_falls_back_to_the_original_player(self):
        from unittest.mock import Mock
        digest=hashlib.sha256(b'PLAYER_1').hexdigest()
        args=Namespace(interactive=True)
        for code in ('volume-mapping-unavailable','single-physical-target-unverified'):
            with self.subTest(error=code), tempfile.TemporaryDirectory() as tmp, \
                 patch.dict(os.environ,LOCALAPPDATA=tmp), \
                 patch.object(host.windows,'mounted_device',return_value=digest), \
                 patch.object(host.windows,'first_volume',side_effect=host.windows.InspectionError(code)), \
                 patch.object(host,'unique') as connect:
                d=Mock(serial_digest=digest)
                d.shell.return_value='ready'
                connect.return_value=d
                self.assertEqual(host.discover(args,host.Progress()),(d,None))
                self.assertEqual(connect.call_args.kwargs['expected'],digest)
                connect.side_effect=player.DiscoveryError('设备身份发生变化')
                with self.assertRaisesRegex(player.DiscoveryError,'身份发生变化'):
                    host.discover(args,host.Progress())

    def test_never_switch_routes_after_a_security_or_identity_failure(self):
        for error in [host.windows.InspectionError('usb-tool-unverified'),
                      host.windows.InspectionError('reparse-or-symlink-refused'),
                      ValueError('机型不匹配')]:
            with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,LOCALAPPDATA=tmp), \
                 patch.object(host.windows,'mounted_device',return_value='a'*64), \
                 patch.object(host.windows,'first_volume',side_effect=error), \
                 patch.object(host,'unique',side_effect=AssertionError('unsafe fallback')):
                with self.assertRaises(type(error)):
                    host.discover(Namespace(interactive=True),host.Progress())

    def test_crlf_and_blank_lines_preserve_local_identity(self):
        with patch.object(player, 'run', return_value=READY):
            d = player.unique('adb')
        self.assertEqual(d.serial_digest, hashlib.sha256(b'PLAYER_1').hexdigest())

    def test_classifies_failures_without_exposing_serial(self):
        for data, expected in (
            (HEADER, '未检测到.*ADB'),
            (HEADER+b'PLAYER_1\toffline\n', '离线'),
            (HEADER+b'PLAYER_1\tunauthorized\n', '未授权'),
            (READY+b'PHONE_2\toffline\n', '多个'),
            (HEADER+b'emulator-5554\tdevice\n', '模拟器'),
            (HEADER+b'127.0.0.1:5555\tdevice\n', '本机 USB'),
            (HEADER+b'PLAYER_1\trecovery\n', '正常启动'),
            (HEADER+b'PLAYER_1\tdevice extra\n', '格式'),
            (HEADER+b'\xff\tdevice\n', '格式'),
        ):
            with self.subTest(data=data), patch.object(player, 'run', return_value=data):
                with self.assertRaisesRegex(ValueError, expected) as exc:
                    player.unique('adb')
                self.assertNotRegex(str(exc.exception), r'PLAYER_1|PHONE_2|127\.0\.0\.1')

    def test_missing_header_never_hides_a_second_device(self):
        with patch.object(player, 'run', return_value=b'PHONE_2\tdevice\nPLAYER_1\tdevice\n'):
            with self.assertRaises(ValueError):
                player.unique('adb')

    def test_transport_failures_distinguish_adb_from_cable(self):
        for exc, reason in ((subprocess.TimeoutExpired('adb', 5), '超时'),
                            (OSError('sensitive-path'), '启动.*ADB'),
                            (ValueError('sensitive-path'), '读取.*ADB')):
            with self.subTest(error=exc), patch.object(player,'run',side_effect=exc):
                with self.assertRaisesRegex(ValueError,reason) as caught:
                    player.unique('adb')
                self.assertNotIn('sensitive-path', str(caught.exception))

    def preflight(self, observations):
        args = Namespace(check_package=False,interactive=False,preflight=True,
                         resume_application=None,check_continuation=None,restore=None)
        def read_only(cmd, **kwargs):
            self.assertEqual(cmd,[host.ADB,'devices'])
            return next(observations)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,LOCALAPPDATA=tmp), \
             patch.object(host,'check_package',return_value={}), \
             patch.object(player,'run',side_effect=read_only), \
             patch.object(host,'last_install',return_value=None), \
             patch.object(player.time,'sleep',return_value=None):
            host.run(args,host.Progress())

    def test_transient_offline_reaches_restore_gate_without_writes(self):
        with self.assertRaisesRegex(ValueError,'缺少.*安装记录'):
            self.preflight(iter([HEADER,HEADER+b'PLAYER_1\toffline\n', READY]))

    def test_several_devices_are_not_retried_until_one_disappears(self):
        with self.assertRaisesRegex(ValueError,'多个'):
            self.preflight(iter([HEADER,READY+b'PHONE_2\tdevice\n',READY]))

    def test_missing_device_stops_after_a_bounded_wait(self):
        with patch.object(player.time,'monotonic',side_effect=range(0,50,2)):
            with self.assertRaisesRegex(ValueError,'未检测到.*ADB') as exc:
                self.preflight(iter([HEADER]*20))
        self.assertIn('原厂',str(exc.exception))

    def test_offline_device_cannot_be_replaced_while_waiting(self):
        with self.assertRaisesRegex(ValueError,'设备.*变化'):
            self.preflight(iter([HEADER+b'PHONE_2\toffline\n',READY]))

    def test_second_check_requires_original_device_even_if_new_one_is_online(self):
        with patch.object(player,'run',return_value=READY):
            with self.assertRaisesRegex(ValueError,'设备.*变化'):
                player.unique('adb',progress=host.Progress(),
                              expected=hashlib.sha256(b'FIRST').hexdigest())

    def test_reboot_poll_does_not_wait_in_a_nested_preflight_loop(self):
        with patch.object(player,'run',side_effect=[HEADER,READY]):
            with self.assertRaisesRegex(ValueError,'未检测到.*ADB'):
                player.unique('adb')

    def test_dialog_identifies_pre_write_stop_without_device_data(self):
        from contextlib import nullcontext
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ,LOCALAPPDATA=tmp,ZX300_RESTORE_DIRECTORY=''), \
             patch.object(sys,'argv',['portable_host.py','--interactive']), \
             patch.object(host,'exclusive',return_value=nullcontext()), \
             patch.object(host,'Progress',return_value=nullcontext(host.Progress())), \
             patch.object(host,'check_package',return_value={}), \
             patch.object(host.windows,'mounted_device',return_value=None), \
             patch.object(host.c,'windll',create=True) as win, \
             patch.object(player,'run',return_value=READY+b'PHONE_2\tdevice\n'), \
             patch.object(host,'message') as dialog:
            win.shell32.IsUserAnAdmin.return_value = True
            (Path(tmp)/'ZX300-Remix'/'portable'/('a'*64)).mkdir(parents=True)
            self.assertEqual(host.main(), 2)
            message = dialog.call_args.args[0]
            self.assertIn('多个',message)
            self.assertIn('未写入',message)
            self.assertNotRegex(message,'PLAYER_1|PHONE_2|如 Sony 更新已开始')

    def test_no_extra_questions_on_a_new_pc_without_adb(self):
        from contextlib import nullcontext
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ,LOCALAPPDATA=tmp,ZX300_RESTORE_DIRECTORY=''), \
             patch.object(sys,'argv',['portable_host.py','--interactive']), \
             patch.object(host,'exclusive',return_value=nullcontext()), \
             patch.object(host,'Progress',return_value=nullcontext(host.Progress())), \
             patch.object(host,'check_package',return_value={}), \
             patch.object(host.windows,'mounted_device',return_value=None), \
             patch.object(host.c,'windll',create=True) as win, \
             patch.object(player,'run',return_value=HEADER), \
             patch.object(player.time,'monotonic',side_effect=range(0,50,2)), \
             patch.object(player.time,'sleep',return_value=None), \
             patch.object(host,'message') as dialog:
            win.shell32.IsUserAnAdmin.return_value = True
            self.assertEqual(host.main(),2)
            self.assertEqual(dialog.call_count,1)
            message,flags = dialog.call_args.args
            self.assertEqual(flags & 15,0)  # only OK, no source selection question
            self.assertIn('未检测到',message)
            self.assertIn('原厂机首次安装',message)
            self.assertNotIn('stock-verification.json',message)
            self.assertFalse(any(Path(tmp).rglob('journal.json')))


if __name__ == '__main__':
    unittest.main()
