"""The file tools on Windows: a file is opened and then the system is asked what was opened.

Windows has no way in Python to open a name from the folder above it. So the open file itself is asked
for its final path, with every link resolved, and is refused unless that is the path that was named.
Nothing is read before. A placeholder of OneDrive is no link: opening it downloads the file.
"""

import ctypes
import errno
import hashlib
import os
import random
import stat
import time
from functools import cache
from shutil import rmtree

from .refusal import refuse

__all__ = ["OTHER_TEMPORARY", "asked", "close_root", "identity", "inherit", "is_link", "lock", "open_file",
           "open_root", "ours", "remove", "settled", "tie", "unlock", "untie", "wait_for_end", "walk"]

OTHER_TEMPORARY = ()  # the temporary folder already belongs to the user
_NOT_IN_A_NAME = frozenset('<>:"/\\|?*') | {chr(code) for code in range(32)}
_NAMES_ANOTHER = 0x20000000  # the bit of a reparse tag for links and junctions, not for OneDrive files
_NO_WINDOW = 0x08000000
_EXISTS, _DENIED = 183, 5


@cache
def _kernel():
    from ctypes import wintypes as w

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    for name, result, *arguments in (
            ("CreateFileW", w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE),
            ("GetFinalPathNameByHandleW", w.DWORD, w.HANDLE, w.LPWSTR, w.DWORD, w.DWORD),
            ("GetFileType", w.DWORD, w.HANDLE),
            ("CreateMutexW", w.HANDLE, w.LPVOID, w.BOOL, w.LPCWSTR),
            ("OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD),
            ("WaitForSingleObject", w.DWORD, w.HANDLE, w.DWORD),
            ("CloseHandle", w.BOOL, w.HANDLE)):
        function = getattr(kernel, name)
        function.restype, function.argtypes = result, arguments
    return kernel


def _literal(folder):
    """The path with the prefix that stops Windows from reading device names, dots or a length limit in it."""
    text = str(folder)
    if text.startswith("\\\\?\\"):
        return text
    return "\\\\?\\UNC\\" + text[2:] if text.startswith("\\\\") else "\\\\?\\" + text


def _under(folder, parts):
    return "\\".join((folder.rstrip("\\"), *parts))


def _final(handle):
    """The path of what is open, without links, by its device: a drive letter may not exist."""
    text = ctypes.create_unicode_buffer(32768)
    length = _kernel().GetFinalPathNameByHandleW(handle, text, len(text), 2)
    if not 0 < length < len(text):
        raise ctypes.WinError(ctypes.get_last_error())
    return text.value


def _final_folder(path):
    # No access is asked for, everything is shared, and the flag is the one that opens folders.
    handle = _kernel().CreateFileW(_literal(path), 0, 7, None, 3, 0x02000000, None)
    if handle in (None, ctypes.c_void_p(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return _final(handle).rstrip("\\")
    finally:
        _kernel().CloseHandle(handle)


def open_root(folder):
    """The path of the folder and its final path: both can be handed to a job."""
    return [_literal(folder), _final_folder(folder)]


def close_root(root):
    pass


def identity(folder):
    """What tells a folder apart whatever its name, or None if it is not there."""
    try:
        return _final_folder(folder).lower()
    except OSError:
        return None


def is_link(path):
    try:
        return bool(os.lstat(path).st_reparse_tag & _NAMES_ANOTHER)
    except OSError:
        return False


def asked(name):
    return name.replace("\\", "/")


def open_file(root, parts, avoid=None):
    """A descriptor of the regular file ``parts`` under ``root``, and its size."""
    if any(part in ("", ".", "..") or _NOT_IN_A_NAME & set(part) for part in parts):
        refuse("path_refused", "only names inside the folder: no absolute path and no '..'")
    import msvcrt

    path = _under(root[0], parts)
    try:
        held = os.open(path, os.O_RDONLY | os.O_BINARY | os.O_NOINHERIT)
    except PermissionError:
        if os.path.isdir(path):
            refuse("path_refused", "only regular files are read")
        refuse("unreadable_file", "Windows does not let this file be read: close it in Excel or any other program, "
               "and check that your user may open it")
    except OSError as error:
        if error.errno in (errno.ENOENT, errno.ENOTDIR, errno.EINVAL, errno.ENAMETOOLONG):
            refuse("file_not_found", "there is no such file in the folder")
        raise
    try:
        handle = msvcrt.get_osfhandle(held)
        found = os.fstat(held)
        if _kernel().GetFileType(handle) != 1 or not stat.S_ISREG(found.st_mode):
            refuse("path_refused", "only regular files are read")
        named = _under(root[1], parts).lower()
        if _final(handle).lower() != named:
            refuse("path_refused", "links are not followed")
        if avoid is not None and named.startswith(avoid + "\\"):
            refuse("path_refused", "results are read by their result id, not by path")
        return held, found.st_size
    except BaseException:
        os.close(held)
        raise


def walk(root, keep, avoid=None):
    """(path, size) of each regular file. ``keep`` says whether to enter a folder of that name.

    Only names and sizes are told here: what is read goes through ``open_file``.
    """
    waiting = [()]
    while waiting:
        parts = waiting.pop()
        path, named = _under(root[0], parts), _under(root[1], parts).lower()
        try:
            if _final_folder(path).lower() != named or (parts and named == avoid):
                continue
            with os.scandir(path if parts else path + "\\") as entries:
                found = sorted(((entry.name, entry.stat(follow_symlinks=False)) for entry in entries),
                               key=lambda pair: pair[0])
        except OSError:
            continue
        if parts and any(name.lower() == "pyvenv.cfg" for name, _ in found):
            continue  # a Python environment: its data files are not the user's
        inner = []
        for name, entry in found:
            if entry.st_reparse_tag & _NAMES_ANOTHER:
                continue
            if stat.S_ISREG(entry.st_mode):
                yield "/".join((*parts, name)), entry.st_size
            elif stat.S_ISDIR(entry.st_mode) and keep(name):
                inner.append((*parts, name))
        waiting += reversed(inner)


def lock(folder, wait=False):
    """Hold ``folder`` as in use, or None if another server holds it. It ends with the process.

    A folder cannot be locked. A named object of the system stands for it: who creates it holds it, and
    it goes when its last handle is closed.
    """
    name = "Global\\wellkit-" + hashlib.sha256(_final_folder(folder).lower().encode()).hexdigest()
    while True:
        held = _kernel().CreateMutexW(None, False, name)
        error = ctypes.get_last_error()
        if held and error != _EXISTS:
            return held
        if held:
            _kernel().CloseHandle(held)
        elif error != _DENIED:  # denied: another user holds it
            raise ctypes.WinError(error)
        if not wait:
            return None
        time.sleep(random.uniform(0.002, 0.02))


def unlock(held):
    _kernel().CloseHandle(held)


def ours(folder):
    """Whether a folder found in the temporary folder, which is the user's own, may be removed."""
    return not os.lstat(folder).st_reparse_tag & _NAMES_ANOTHER


def remove(folder):
    """Remove a tree. A file stays while a job that was just ended still has it open, so try for a while."""
    for _ in range(60):
        rmtree(folder, ignore_errors=True)
        if not os.path.lexists(folder):
            return
        time.sleep(0.05)


def settled(action, *arguments):
    """Move something that an antivirus or an indexer may hold for a moment."""
    for _ in range(40):
        try:
            return action(*arguments)
        except PermissionError:
            time.sleep(0.05)
    return action(*arguments)


def tie():
    """What a job watches to see this process end, however it ends."""
    return (os.getpid(),)


def inherit(root, tied):
    """The arguments that start a job. Without the flag, Claude Desktop would show a console window."""
    return {"creationflags": _NO_WINDOW}


def untie(tied):
    pass


def wait_for_end(alive):
    held = _kernel().OpenProcess(0x00100000, False, alive)
    if held:  # otherwise the server is already gone
        _kernel().WaitForSingleObject(held, 0xFFFFFFFF)
