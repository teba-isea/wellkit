"""The file tools on macOS and Linux: everything is opened from a descriptor of the folder above it."""

import errno
import fcntl
import os
import stat
from pathlib import PurePosixPath
from shutil import rmtree

from .refusal import refuse

__all__ = ["OTHER_TEMPORARY", "asked", "close_root", "identity", "inherit", "is_link", "lock", "open_file",
           "open_root", "ours", "remove", "settled", "tie", "unlock", "untie", "wait_for_end", "walk"]

OTHER_TEMPORARY = ("/tmp", "/var/tmp")


def open_root(folder):
    return os.open(folder, os.O_RDONLY | os.O_DIRECTORY)


def close_root(root):
    os.close(root)


def identity(folder):
    """What tells a folder apart whatever its name, or None if it is not there."""
    try:
        found = os.stat(folder)
    except OSError:
        return None
    return found.st_dev, found.st_ino


def is_link(path):
    return os.path.islink(path)


def asked(name):
    return name


def open_file(root, parts, avoid=None):
    """A descriptor of the regular file ``parts`` under ``root``, and its size.

    Each level is opened from the level above without following a link, so a name cannot lead outside
    ``root`` even while it is being changed.
    """
    held = os.dup(root)
    try:
        for position, part in enumerate(parts):
            if part in ("", ".", "..") or "/" in part or "\x00" in part:
                refuse("path_refused", "only names inside the folder: no absolute path and no '..'")
            last = position == len(parts) - 1
            flags = os.O_RDONLY | os.O_NOFOLLOW | (os.O_NONBLOCK if last else os.O_DIRECTORY)
            try:
                opened = os.open(part, flags, dir_fd=held)
            except OSError as error:
                if error.errno in (errno.ELOOP, errno.ENOTDIR):
                    if stat.S_ISLNK(os.lstat(part, dir_fd=held).st_mode):
                        refuse("path_refused", "links are not followed")
                    refuse("file_not_found", "there is no such file in the folder")
                if error.errno in (errno.ENOENT, errno.ENAMETOOLONG):
                    refuse("file_not_found", "there is no such file in the folder")
                raise
            os.close(held)
            held = opened
            found = os.fstat(held)
            if avoid is not None and (found.st_dev, found.st_ino) == avoid:
                refuse("path_refused", "results are read by their result id, not by path")
        if not stat.S_ISREG(found.st_mode):
            refuse("path_refused", "only regular files are read")
        return held, found.st_size
    except BaseException:
        os.close(held)
        raise


def walk(root, keep, avoid=None):
    """(path, size) of each regular file. ``keep`` says whether to enter a folder of that name."""
    for where, folders, names, held in os.fwalk(".", dir_fd=root, follow_symlinks=False):
        inner = []
        for name in sorted(folders):
            entry = os.stat(name, dir_fd=held, follow_symlinks=False)
            if keep(name) and (entry.st_dev, entry.st_ino) != avoid and not _environment(name, held):
                inner.append(name)
        folders[:] = inner
        for name in sorted(names):
            entry = os.stat(name, dir_fd=held, follow_symlinks=False)
            if stat.S_ISREG(entry.st_mode):
                yield (PurePosixPath(where) / name).as_posix(), entry.st_size


def _environment(name, held):
    """Whether a folder is a Python environment: its data files are not the user's."""
    try:
        os.stat(f"{name}/pyvenv.cfg", dir_fd=held)
    except OSError:
        return False
    return True


def lock(folder, wait=False):
    """Hold ``folder`` as in use, or None if another server holds it. It ends with the process."""
    held = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(held, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
    except BlockingIOError:
        os.close(held)
        return None
    return held


def unlock(held):
    os.close(held)


def ours(folder):
    """Whether a folder found in the shared temporary folder may be removed."""
    found = os.lstat(folder)
    return found.st_uid == os.getuid() and not stat.S_ISLNK(found.st_mode)


def remove(folder):
    rmtree(folder, ignore_errors=True)


def settled(action, *arguments):
    return action(*arguments)


def tie():
    """What a job watches to see this process end, however it ends."""
    return os.pipe()


def inherit(root, tied):
    """The arguments that start a job with what it needs from this process."""
    return {"pass_fds": (root, tied[0])}


def untie(tied):
    for end in tied:
        os.close(end)


def wait_for_end(alive):
    os.read(alive, 1)  # nothing is ever written: it returns when the server's end closes
