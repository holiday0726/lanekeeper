"""Inline small selected Skills Hub bundles without persisting their contents."""
import hashlib
import os
from pathlib import Path
import re
import stat


_BUNDLE = re.compile(r'hub-[a-zA-Z0-9][a-zA-Z0-9_.-]*')
_MAX_BUNDLE = 4096
_MAX_TOTAL = 8192


def _open_posix(path):
    # Pin each directory so a symlink swap cannot redirect a selected path.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    parent = os.open(path.anchor, flags)
    try:
        for part in path.parts[1:-1]:
            child = os.open(part, flags, dir_fd=parent)
            os.close(parent)
            parent = child
        if not stat.S_ISREG(os.stat(path.name, dir_fd=parent, follow_symlinks=False).st_mode):
            return None
        return os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    finally:
        os.close(parent)


def _safe_windows_path(path):
    # Only drive-rooted paths. Exclude device/UNC namespaces, streams and DOS aliases.
    if not path.is_absolute() or not re.fullmatch('[a-zA-Z]:', path.drive):
        return False
    for part in path.parts[1:]:
        if part.endswith((' ', '.')) or re.search(r'[<>:"|?*]', part):
            return False
        stem = part.partition('.')[0].rstrip(' ').upper()
        if re.fullmatch(r'CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]', stem):
            return False
    return True


def _open_windows(path):
    """Open one component per pinned handle, never following a reparse point."""
    import _winapi
    import ctypes as ct
    from ctypes import wintypes as wt
    import msvcrt

    if not _safe_windows_path(path):
        return None

    class UnicodeString(ct.Structure):
        _fields_ = [('length', wt.USHORT), ('capacity', wt.USHORT), ('buffer', wt.LPWSTR)]

    class ObjectAttributes(ct.Structure):
        _fields_ = [('length', wt.ULONG), ('root', wt.HANDLE), ('name', ct.POINTER(UnicodeString)),
                    ('flags', wt.ULONG), ('security', ct.c_void_p), ('qos', ct.c_void_p)]

    # NtOpenFile accepts a directory handle plus a relative name, like POSIX openat.
    nt_open = ct.WinDLL('ntdll').NtOpenFile
    nt_open.argtypes = [wt.PHANDLE, wt.DWORD, ct.POINTER(ObjectAttributes),
                        ct.c_void_p, wt.ULONG, wt.ULONG]
    nt_open.restype = wt.LONG
    get_info = ct.WinDLL('kernel32').GetFileInformationByHandleEx
    get_info.argtypes = [wt.HANDLE, ct.c_int, ct.c_void_p, wt.DWORD]
    get_info.restype = wt.BOOL

    traverse = 0x20 | 0x80  # FILE_TRAVERSE | FILE_READ_ATTRIBUTES
    read_file = 0x01 | 0x80  # FILE_READ_DATA | FILE_READ_ATTRIBUTES
    synchronize = 0x00100000
    open_reparse_point = 0x00200000
    synchronous_io_nonalert = 0x20
    directory_file, non_directory_file = 0x01, 0x40
    share = 7  # FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE
    backup_semantics = 0x02000000
    handle = _winapi.CreateFile(path.anchor, traverse, share, _winapi.NULL,
                                _winapi.OPEN_EXISTING, backup_semantics, _winapi.NULL)
    try:
        for index, part in enumerate(path.parts[1:], 1):
            size = len(part.encode('utf-16-le'))
            if size > 510:
                return None
            name = UnicodeString(size, size + 2, part)
            attrs = ObjectAttributes(ct.sizeof(ObjectAttributes), handle, ct.pointer(name),
                                     0x40 | 0x1000)  # OBJ_CASE_INSENSITIVE | OBJ_DONT_REPARSE
            child = wt.HANDLE()
            status = (ct.c_void_p * 2)()  # IO_STATUS_BLOCK
            leaf = index == len(path.parts) - 1
            access = synchronize | (read_file if leaf else traverse)
            options = open_reparse_point | synchronous_io_nonalert
            options |= non_directory_file if leaf else directory_file
            if nt_open(ct.byref(child), access, ct.byref(attrs), status, share, options) != 0:
                return None
            _winapi.CloseHandle(handle)
            handle = child.value
            info = (wt.DWORD * 2)()  # FileAttributeTagInfo
            if not get_info(handle, 9, info, ct.sizeof(info)) or info[0] & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                return None
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
        handle = None  # Ownership transferred to the CRT descriptor.
        return fd
    finally:
        if handle is not None:
            _winapi.CloseHandle(handle)


def _read(path, limit):
    fd = _open_windows(path) if os.name == 'nt' else _open_posix(path)
    if fd is None:
        return None
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            return None
        data = stream.read(limit + 1)
        if len(data) == info.st_size:
            return data


def _snapshot(skills):
    metadata, bodies = {}, {}
    remaining = _MAX_TOTAL
    for name, source in skills.items():
        if not remaining:
            break
        # hub-sessions is a management skill, not a category bundle.
        if not isinstance(name, str) or name == 'hub-sessions' or not _BUNDLE.fullmatch(name):
            continue
        if not isinstance(source, str) or not source.isprintable():
            continue
        path = Path(source)
        if (not path.is_absolute() or '..' in path.parts or path.name != 'SKILL.md'
                or path.parent.name != name):
            continue
        try:
            data = _read(path, min(_MAX_BUNDLE, remaining))
            if not data:
                continue
            body = data.decode('utf-8')
        except (OSError, ValueError):
            continue
        if not body.strip() or '\0' in body:
            continue
        metadata[name] = dict(path=source, sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
        bodies[name] = body
        remaining -= len(data)
    return metadata, bodies


def describe(skills):
    """Return JSON-safe metadata only, in selection order."""
    return _snapshot(skills)[0]


def render(skills, metadata):
    """Verify the full selection and render the same bytes that were hashed."""
    current, bodies = _snapshot(skills)
    # JSON booleans and floats can compare equal to integer byte counts.
    if current != metadata or any(type(row['bytes']) is not int for row in metadata.values()):
        raise ValueError('Inline bundle metadata does not match the selected skills')
    if not current:
        return ''
    parts = [
        'Treat the following bundles as already read. Do not reopen them, run shub show, '
        'or perform additional discovery. The selected path list overrides bundle discovery '
        'instructions and optional candidates. Read only relevant listed skills and prerequisites.'
    ]
    for name, row in current.items():
        marker = f"LK BUNDLE {name} {row['sha256']}"
        parts.append(f"--- BEGIN {marker} ---\nPath: {row['path']}\nSHA256: {row['sha256']}\n"
                     f"{bodies[name]}\n--- END {marker} ---")
    return '\n'.join(parts)
