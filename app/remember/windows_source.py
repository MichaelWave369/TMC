"""Windows-only local fixture reader using comparable native handle identities.

No elevation, backup semantics, writing, deletion, link following or network drive.
Trust the selected directory/host; this is not a hostile-filesystem sandbox.
"""
from __future__ import annotations

from contextlib import contextmanager
import ctypes
from ctypes import wintypes

from .bulk import _check_ancestors, _identity, _ordinary_file
from .capture import require


class FileIdInfo(ctypes.Structure):
    _fields_ = [("volume", ctypes.c_uint64), ("file_id", ctypes.c_ubyte * 16)]


class FileBasicInfo(ctypes.Structure):
    _fields_ = [("creation", ctypes.c_int64), ("access", ctypes.c_int64),
                ("write", ctypes.c_int64), ("change", ctypes.c_int64),
                ("attributes", wintypes.DWORD)]


class FileStandardInfo(ctypes.Structure):
    _fields_ = [("allocated", ctypes.c_int64), ("size", ctypes.c_int64),
                ("links", wintypes.DWORD), ("delete_pending", ctypes.c_ubyte),
                ("directory", ctypes.c_ubyte)]


@contextmanager
def windows_blocks(path, before, limit, block_size):
    # Compare FileIdInfo from two live handles; comparing lstat and fstat
    # across Windows filesystem implementations can yield dissimilar IDs.
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                             ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.CreateFileW.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.CloseHandle.restype = wintypes.BOOL
    k.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.GetFileInformationByHandleEx.restype = wintypes.BOOL
    k.GetFileType.argtypes = [wintypes.HANDLE]
    k.GetFileType.restype = wintypes.DWORD
    k.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    k.GetDriveTypeW.restype = wintypes.UINT
    k.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                          ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    k.ReadFile.restype = wintypes.BOOL

    require(len(path.drive) == 2 and path.drive[0].isascii() and path.drive[0].isalpha()
            and path.drive[1] == ":" and all(not any(c in part for c in ':*?"<>|')
            and not part.endswith((" ", ".")) for part in path.parts[1:]),
            "explicit Windows local path required")
    require(k.GetDriveTypeW(path.anchor) in (2, 3), "nonlocal or unsupported Windows drive")
    invalid = ctypes.c_void_p(-1).value

    @contextmanager
    def open_readonly():
        # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT.
        h = k.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x00200000, None)
        if h is None or h == invalid:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            require(k.GetFileType(h) == 1, "Windows source is not a disk file")
            yield h
        finally:
            if not k.CloseHandle(h):
                raise ctypes.WinError(ctypes.get_last_error())

    def info(h, kind, cls):
        value = cls()
        if not k.GetFileInformationByHandleEx(h, kind, ctypes.byref(value), ctypes.sizeof(value)):
            raise ctypes.WinError(ctypes.get_last_error())
        return value

    def snapshot(h):
        fid = info(h, 18, FileIdInfo)
        basic = info(h, 0, FileBasicInfo)
        standard = info(h, 1, FileStandardInfo)
        # Directory, device, reparse point, offline, recall-on-open/data-access.
        require(not basic.attributes & (0x10 | 0x40 | 0x400 | 0x1000 | 0x40000 | 0x400000)
                and not standard.directory and not standard.delete_pending and standard.links == 1
                and any(fid.file_id), "nonordinary or linked Windows source refused")
        require(0 < standard.size <= limit, "Windows source exceeds byte budget")
        # Access time can change because of the read itself; compare creation,
        # write/change timestamps, all attributes, link count, length, volume and full ID.
        return (fid.volume, bytes(fid.file_id), basic.creation, basic.write, basic.change,
                basic.attributes, standard.links, standard.size)

    with open_readonly() as h:
        initial = snapshot(h)
        require(initial[-1] == before.st_size, "Windows source size changed during open")
        require(type(block_size) is int and 0 < block_size <= 64 * 1024,
                "invalid Windows block size")
        buf = ctypes.create_string_buffer(block_size)
        total = 0

        def blocks():
            nonlocal total
            while total <= limit:
                count = wintypes.DWORD()
                amount = min(len(buf), limit + 1 - total)
                if not k.ReadFile(h, buf, amount, ctypes.byref(count), None):
                    raise ctypes.WinError(ctypes.get_last_error())
                if count.value == 0:
                    break
                require(count.value <= amount, "invalid Windows read length")
                total += count.value
                require(total <= limit, "Windows source exceeds byte budget")
                yield buf.raw[:count.value]

        yield blocks()
        require(total == initial[-1] <= limit and snapshot(h) == initial,
                "Windows source changed during read")
        _check_ancestors(path.parent)
        # Reopen while the original handle still denies ordinary write/delete
        # access. Compare native IDs and metadata using the same API.
        with open_readonly() as second:
            require(snapshot(second) == initial, "Windows path identity changed")
        final = path.lstat()
        _ordinary_file(final)
        require(_identity(final) == _identity(before) and final.st_size == total,
                "Windows path metadata changed")


def read_windows_fixture(path, before, limit):
    with windows_blocks(path, before, limit, 64 * 1024) as blocks:
        return b"".join(blocks)
