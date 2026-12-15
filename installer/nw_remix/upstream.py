"""Offline checks for the nw-installer source files used by Wampy v1.14.6.

These pins cover the named files only. They cannot authenticate the whole
checkout or establish the contents or behavior of a built installer.
"""
import hashlib
import stat
from pathlib import Path


# https://api.github.com/repos/unknown321/wampy/contents/nw-installer?ref=v1.14.6
REPOSITORY = "https://github.com/unknown321/nw-installer"
COMMIT = "1020b970582bfbcf055778bc4c7cad05aabd3b1d"
# SHA-256 of the Git blobs at COMMIT, before any Windows checkout conversion.
SHA256 = {
    "README.md": "6caaffdb4dbb7832d4650ea02899e95c304117d4007204e91c79e6545e7f7c00",
    "LICENSE": "ad6802fc3d6dbeda1b254adc05e6dc8dcbb930fce8d50e0befd4a74bfb62fee7",
    "installer/windows/script.nsh": "527416d8c740a420ec0936f91a0388773b3d75599d9179f6fc32ffebf15d9b49",
    "installer/run.sh": "2a33b07f04900f08ebc4d7825835240ef8f81711cc7bb488ce9f63e69e21f014",
    "installer/install.sh": "3d7bdf499a199b8a46cfd3cb5c32eb8aced4e0775c089190ff59711630c34f0c",
    "installer/Makefile": "c34ecdb650e12c2dbf80338cede8097f85cc0be313e7f4dfd72c15dded134d3a",
}


def _plain(path: Path, directory: bool) -> None:
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError("expected a plain directory or file")


def _read(root: Path, name: str) -> bytes:
    """Read one pinned input, permitting only CRLF-to-LF normalization."""
    try:
        path = root
        for part in Path(name).parts:
            _plain(path, directory=True)
            path = path / part
        _plain(path, directory=False)
        # Even a fully CRLF-converted LICENSE fits comfortably in 64 KiB.
        with path.open("rb") as source:
            data = source.read(65537)
        if len(data) > 65536:
            raise ValueError("file exceeds size limit")
        return data.replace(b"\r\n", b"\n")
    except (OSError, ValueError) as exc:
        raise ValueError("Cannot read nw-installer input: " + name) from exc


def check_source(root: Path) -> dict:
    """Verify six local inputs without running scripts, git or device tools."""
    try:
        root = Path(root)
    except TypeError as exc:
        raise ValueError("Expected a local nw-installer source directory") from exc
    files = {}
    for name, expected in SHA256.items():
        data = _read(root, name)
        digest = hashlib.sha256(data).hexdigest()
        if digest != expected:
            raise ValueError("nw-installer SHA-256 mismatch: " + name)
        files[name] = digest
        if name == "installer/install.sh":
            _check_interface(data)
    return {
        "repository": REPOSITORY,
        "commit": COMMIT,
        "source_verified": True,
        "files": files,
        "interface": {
            "archive": "userdata.tar.gz",
            "preferred_archive": "/contents/userdata.tar.gz",
            "directory": "/contents/userdata",
            "extract": "tar -xf",
            "entrypoint": "run.sh",
            "interpreter": "/bin/sh",
            "checks_run_exit_code": False,
            "removes_userdata_directory": True,
            "removes_userdata_archive": True,
            "cleans_work_directories": True,
        },
        "limitations": [
            "Only the six listed source files are verified.",
            "An existing /contents/userdata.tar.gz takes priority over the bundled archive.",
            "install.sh logs run.sh output without checking its exit status.",
            "Normal cleanup removes the extracted userdata directory, its source "
            "archive and temporary work directories, including pre-existing data "
            "in the extraction directory.",
        ],
    }


def _check_interface(data: bytes) -> None:
    """Guard the report against incompatible future updates to the file pins."""
    # installer/install.sh lines 43, 52-54, 178-184, 252-268, 410-413 and 438-443.
    required = (
        b'TAR="/xbin/busybox tar"',
        b'USERDATA_CONTENTS="/contents/userdata.tar.gz"',
        b'USERDATA_DIR="/contents/userdata"',
        b'if test -f ${USERDATA_CONTENTS}; then',
        b'USERDATA=${USERDATA_CONTENTS}',
        b'${TAR} -C ${USERDATA_DIR} -xf ${USERDATA}',
        b'log "$(INITRD_UNPACKED=${INITRD_UNPACKED} LOG_FILE=${LOG_FILE} '
        b'/bin/sh ${USERDATA_DIR}/run.sh)"',
        b'${RM} -r "${USERDATA_DIR}"',
        b'${RM} -r "${USERDATA}"',
        b'${RM} -r "${TEMPDIR}"',
        b'${RM} -r "${WORKDIR}"',
    )
    lines = iter(line.strip() for line in data.splitlines())
    for marker in required:
        if marker not in lines:
            raise ValueError("Unexpected userdata interface in installer/install.sh")
