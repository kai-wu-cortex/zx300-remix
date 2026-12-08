"""Verify real bundled install preparation with HTTP, sockets and USB disabled."""
from pathlib import Path
import socket
import subprocess
import tempfile
import urllib.request
from unittest.mock import patch
import setup_walkman_one as shared
from first_install import offline
import remix_uninstall


def forbidden(*args, **kwargs):
    raise AssertionError('Offline test attempted network or an external/device command')


def main():
    if not offline.enabled():
        raise ValueError('Run this test inside a complete release bundle')
    with tempfile.TemporaryDirectory(prefix='zx300-offline-test-') as tmp:
        root = Path(tmp)
        with patch.object(urllib.request, 'urlopen', forbidden), patch.object(socket.socket, 'connect', forbidden), patch.object(socket.socket, 'connect_ex', forbidden), patch.object(subprocess, 'run', forbidden), patch.object(subprocess, 'Popen', forbidden):
            stock = root / 'stock'
            shared.full.prepare('stock', None, stock, root / 'empty-download-cache')
            # Repeated prepare must preserve bytes for existing receipts.
            before = shared.file_sha(stock / 'zx300-remix-full.zip')
            shared.full.prepare('stock', None, stock, root / 'empty-download-cache')
            assert before == shared.file_sha(stock / 'zx300-remix-full.zip')
            gui = root / 'stock-gui'; gui.mkdir()
            gui_full, gui_tool = shared.prepare(gui, None, 'stock')
            shared.inspect(gui_full)
            assert shared.file_sha(gui / 'NW_WM_FW.UPG') == shared.STOCK_UPG_SHA
            assert shared.file_sha(gui_tool) == shared.SCSI['sha256']
            w1 = root / 'walkman-one'; w1.mkdir()
            full, tool = shared.prepare(w1, None)
            shared.inspect(full)
            assert shared.file_sha(tool) == shared.SCSI['sha256']
            for base in ('stock', 'walkman-one'):
                uninstall = root / ('uninstall-' + base); uninstall.mkdir()
                assert shared.file_sha(remix_uninstall.package(base, uninstall)) == remix_uninstall.UPG_HASH[base]
            if shared.sys.platform != 'win32':
                import macos_backend
                mac = root / 'mac'; mac.mkdir()
                shared.inspect(macos_backend.prepare(mac))
    print('Offline stock / Walkman One / available Mac preparation and pinned uninstall packages PASS; empty cache, network and device commands blocked.')


if __name__ == '__main__':
    main()
