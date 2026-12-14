"""Windows CNG backend for the existing Sony container codec in embedded Python."""
import ctypes as c


def crypt(data, key, *, cbc=False, decrypt=False):
    if not isinstance(data, bytes) or len(data) % 16 or len(key) != 16:
        raise ValueError('Invalid container block length')
    # The original UPG includes an empty slot. No-padding AES emits zero bytes.
    if not data:
        return b''
    lib = c.WinDLL('bcrypt.dll', winmode=0x800)
    alg = c.c_void_p()
    handle = c.c_void_p()
    def checked(status):
        if status:
            raise ValueError('Windows AES operation failed')
    checked(lib.BCryptOpenAlgorithmProvider(c.byref(alg), 'AES', None, 0))
    try:
        mode = c.create_unicode_buffer('ChainingModeCBC' if cbc else 'ChainingModeECB')
        checked(lib.BCryptSetProperty(alg, 'ChainingMode', mode, c.sizeof(mode), 0))
        iv = c.create_string_buffer(b'6063ce1efa1d543a', 16) if cbc else None
        checked(lib.BCryptGenerateSymmetricKey(alg, c.byref(handle), None, 0, key, len(key), 0))
        try:
            call = lib.BCryptDecrypt if decrypt else lib.BCryptEncrypt
            out = c.create_string_buffer(len(data))
            size = c.c_ulong()
            checked(call(handle, data, len(data), None, iv, 16 if cbc else 0,
                         out, len(data), c.byref(size), 0))
            if size.value != len(data):
                raise ValueError('Unexpected container size')
            return out.raw
        finally:
            lib.BCryptDestroyKey(handle)
    finally:
        lib.BCryptCloseAlgorithmProvider(alg, 0)
