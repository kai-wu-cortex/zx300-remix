"""Device shell input is UTF-8 with LF, independent of the host platform."""
from pathlib import Path


def write_lf(path, text):
    # Binary I/O prevents Windows text-mode newline translation and adds no BOM.
    data = text.replace('\r\n', '\n').replace('\r', '\n').encode('utf-8')
    Path(path).write_bytes(data)
