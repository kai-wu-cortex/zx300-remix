"""Offline interoperability of PAN range downloads and the Sony read planner."""
import ctypes
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "tools/native-cloud"
RUSTC = os.environ.get("RUSTC", "rustc")
CC = shlex.split(os.environ.get("CC", "cc"))


@unittest.skipUnless(shutil.which(CC[0]) and shutil.which(RUSTC), "requires CC and rustc")
class SonyProducerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.build = p = Path(temp.name)
        # As in test_cloud_stream, include the production publisher verbatim.
        source = (ROOT / "tools/pan/cloud_music.c").read_text(encoding="utf-8")
        start = source.index("static char stream_path")
        (p / "publisher.inc").write_text(source[start:source.index("struct sink", start)],
                                          encoding="utf-8")
        lib = p / ("consumer.dll" if os.name == "nt" else
                   "consumer.dylib" if sys.platform == "darwin" else "consumer.so")
        subprocess.run([RUSTC, "--edition=2021", "-O", "--crate-type=cdylib",
                        "--crate-name=consumer", "-o", str(lib), "-"],
                       cwd=NATIVE / "rust-lite", input="mod sony_range; mod sony_window; mod sony_format;\n",
                       text=True, check=True)
        cls.library = lib
        if os.name == "nt":
            lib = next(path for path in (p / "consumer.dll.lib", p / "libconsumer.dll.a")
                       if path.exists())
        cls.exe = p / "test_sony_producer.exe"
        includes = ["-I", os.environ["CURL_INCLUDE"]] if "CURL_INCLUDE" in os.environ else []
        subprocess.run([*CC, "-std=c11", "-O1", "-UNDEBUG", "-I", str(p), *includes,
                        str(NATIVE / "test_sony_producer.c"), str(lib), "-o", str(cls.exe)],
                       cwd=p, check=True)

    def check_stream(self, mode):
        directory = self.build / mode
        directory.mkdir()
        result = subprocess.run([str(self.exe), mode], cwd=directory, timeout=10,
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["/CloudMusic/stream-123-456.mp3"])

    def test_preallocated_mp3_with_id3(self):
        self.check_stream("mp3")

    def test_growing_flac(self):
        self.check_stream("flac")

    def test_partial_picture_before_flac_frame(self):
        self.check_stream("big-flac")

    def test_partial_id3_before_mp3_frames(self):
        self.check_stream("big-mp3")

    @unittest.skipUnless(os.environ.get("FFMPEG"), "set FFMPEG for real embedded artwork")
    def test_encoded_files_with_large_embedded_picture(self):
        # Use a child for ctypes so Windows releases the DLL before cleanup.
        for ext, encoder, codec in (("flac", "flac", 2), ("mp3", "libmp3lame", 1)):
            with self.subTest(format=ext):
                path = self.build / ("picture." + ext)
                subprocess.run([os.environ["FFMPEG"], "-nostdin", "-loglevel", "error",
                                "-f", "lavfi", "-i", "sine=frequency=831:sample_rate=48000:duration=18",
                                "-f", "lavfi", "-i", "testsrc2=s=512x512:r=1:d=1,noise=alls=32:all_seed=42",
                                "-map", "0:a", "-map", "1:v", "-ac", "2", "-c:a", encoder,
                                "-c:v", "png", "-disposition:v", "attached_pic",
                                str(path)], check=True, timeout=20)
                subprocess.run([sys.executable, str(Path(__file__).resolve()), "--read-header",
                                str(self.library), str(path), str(codec)], check=True, timeout=10)

    def test_failed_verification_permanently_invalidates_reader(self):
        self.check_stream("reject")


def check_header(lib, path, codec):
    data = Path(path).read_bytes()
    api = ctypes.CDLL(lib)
    u32, ptr = ctypes.c_uint32, ctypes.c_void_p
    callback = ctypes.CFUNCTYPE(ctypes.c_int, ptr, u32, ptr, ctypes.c_size_t)
    for function in (api.zx_sony_stream_header_need, api.zx_sony_stream_audio_start):
        function.restype = u32
        function.argtypes = (u32, u32, u32, ptr, callback)
    reads = []

    @callback
    def read(_, offset, buf, size):
        reads.append((offset, size))
        if offset + size > prefix or size > 42:
            return 0
        ctypes.memmove(buf, data[offset:offset+size], size)
        return 1

    block = 65536
    prefix = block
    while prefix < len(data):
        args = (int(codec), len(data), prefix, 1, read)
        need = api.zx_sony_stream_header_need(*args)
        start = api.zx_sony_stream_audio_start(*args)
        if not need:
            assert block < start < prefix and data[start] == 255
            assert prefix < len(data) - block
            assert sum(size for _, size in reads) < 4096
            if int(codec) == 2:
                duration = api.zx_sony_flac_duration
                duration.argtypes = (ptr, u32, u32)
                duration.restype = u32
                header = ctypes.create_string_buffer(data[:42])
                assert duration(header, len(data), 0) == 18000
                assert duration(header, len(data), 17994) == 18000
                assert duration(header, len(data), 19000) == 0
                print("FLAC_DURATION_OK 18000 ms from 42 bytes, stale listing rejected")
            print(f"{Path(path).suffix}: offset={start} prefix={prefix} total={len(data)} header_bytes={sum(n for _, n in reads)}")
            return
        assert start == 0xffffffff and prefix < need < len(data)
        prefix = ((need + block - 1) // block) * block
    raise AssertionError("waited for the full file")


if __name__ == "__main__" and sys.argv[1:2] == ["--read-header"]:
    check_header(*sys.argv[2:])
elif __name__ == "__main__":
    unittest.main()
