"""Exact product selection for the common Sony 2.02 installer.

These IDs identify a product, not its recovery/interface compatibility. Every
route still checks the selected player's hashes, geometry and transaction.
The 64 GB route is an offline-tested candidate; see docs/ZX300_64GB_SUPPORT.md.
"""
MODEL = '0x23000004'  # Default for old callers and existing ZX300A records.
SUPPORTED_MODELS = (MODEL, '0x23000006')


def model_info(model_id):
    if not isinstance(model_id, str) or model_id not in SUPPORTED_MODELS:
        raise ValueError('此机型尚无适配的安装路线；当前仅识别 NW-ZX300A（16 GB）与 NW-ZX300（64 GB）。')
    if model_id == MODEL:
        return dict(name='NW-ZX300A', min_bytes=10*1024**3, max_bytes=16*1024**3)
    return dict(name='NW-ZX300', min_bytes=50*1024**3, max_bytes=64*1024**3)
