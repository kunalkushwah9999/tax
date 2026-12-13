"""Safe zip reading for verify_delivery. Standard library only.

Rule: nothing from the archive is trusted. Names are checked before anything is written,
sizes are counted while bytes are streamed (headers can lie), and the caller is told whether
the archive is safe enough to execute code from.
"""
from __future__ import annotations

import lzma
import re
import stat
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from vd_core import Findings

MB = 1024 * 1024
NESTED_EXT = {".zip", ".jar", ".war", ".ear", ".apk", ".tar", ".gz", ".tgz", ".bz2", ".xz",
              ".7z", ".rar", ".zst", ".lz4", ".cab"}
OFFICE_EXT = {".xlsx", ".xlsm", ".docx", ".pptx", ".odt", ".ods", ".odp"}
WINDOWS_RESERVED = re.compile(r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?$", re.IGNORECASE)
BAD_CHARS = re.compile(r'[\x00-\x1f\x7f:*?"<>|]')
READ_ERRORS = (zipfile.BadZipFile, zlib.error, lzma.LZMAError, EOFError, NotImplementedError,
               RuntimeError, OSError, ValueError, OverflowError)


@dataclass
class Limits:
    max_files: int = 5000
    max_total_bytes: int = 100 * MB
    max_archive_bytes: int = 100 * MB
    ratio: int = 200
    ratio_min_bytes: int = MB
    max_name_len: int = 200


@dataclass
class Extracted:
    root: Path
    files: list = field(default_factory=list)   # safe relative paths written under root
    names: list = field(default_factory=list)   # every non-directory entry name (slashes normalised)
    safe: bool = True                           # False when the archive must not be trusted


class _TooBig(Exception):
    pass


def escape(name: str) -> str:
    """Printable form of a hostile name."""
    return name.encode("unicode_escape").decode("ascii")


def archive_magic(head: bytes) -> str:
    if head.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        return "zip"
    if head.startswith(b"\x1f\x8b"):
        return "gzip"
    if head.startswith(b"7z\xbc\xaf\x27\x1c"):
        return "7z"
    if head.startswith(b"Rar!\x1a\x07"):
        return "rar"
    if head[:3] == b"BZh" and head[3:4].isdigit():
        return "bzip2"
    if head.startswith(b"\xfd7zXZ\x00"):
        return "xz"
    if head.startswith(b"\x28\xb5\x2f\xfd"):
        return "zstd"
    if head[257:262] == b"ustar":
        return "tar"
    return ""


EXECUTABLE_EXT = {".exe", ".dll", ".so", ".dylib", ".msi", ".scr", ".com"}


def executable_magic(head: bytes) -> str:
    """Name of a compiled-executable format in the first bytes, or ''."""
    if head.startswith(b"\x7fELF"):
        return "ELF"
    if head[:2] == b"MZ" and len(head) >= 0x40:
        offset = int.from_bytes(head[0x3C:0x40], "little")
        if offset + 4 <= len(head) and head[offset:offset + 4] == b"PE\0\0":
            return "Windows PE"
    if head[:4] in (b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
        return "Mach-O or Java class"
    return ""


def name_problems(raw: str, limits: Limits = Limits()) -> list:
    """Return [(code, detail)] for one entry name exactly as stored in the archive."""
    problems: list = []
    if not raw or raw == "/":
        return [("ZIP_BAD_NAME", "empty name")]
    if len(raw) > limits.max_name_len:
        problems.append(("ZIP_BAD_NAME", "name is too long"))
    if "\\" in raw:
        problems.append(("ZIP_BAD_NAME", "backslash in name"))
    if BAD_CHARS.search(raw):
        problems.append(("ZIP_BAD_NAME", "control character or one of : * ? \" < > |"))
    if not raw.isascii():
        problems.append(("ZIP_BAD_NAME", "non-ASCII character"))
    normal = raw.replace("\\", "/")
    if normal.startswith("/") or re.match(r"^[A-Za-z]:", normal):
        problems.append(("ZIP_ABSOLUTE_PATH", "absolute path or drive letter"))
    parts = normal.rstrip("/").split("/")
    if ".." in parts:
        problems.append(("ZIP_PATH_TRAVERSAL", "'..' component"))
    for index, part in enumerate(parts):
        low = part.lower()
        if index == 0 and part == "" and normal.startswith("/"):
            continue  # leading slash already reported
        if part in ("", "."):
            problems.append(("ZIP_BAD_NAME", "empty or '.' component"))
        elif part == "..":
            continue
        elif part.endswith((".", " ")):
            problems.append(("ZIP_BAD_NAME", "component ends with a dot or space (Windows drops it)"))
        elif WINDOWS_RESERVED.match(part):
            problems.append(("ZIP_BAD_NAME", "Windows device name"))
        if low in (".git", "git~1"):
            problems.append(("ZIP_GIT_DIR", "git metadata"))
        if low == "__pycache__":
            problems.append(("ZIP_COMPILED_ARTIFACT", "__pycache__"))
    if parts[-1].lower().endswith((".pyc", ".pyo", ".class")):
        problems.append(("ZIP_COMPILED_ARTIFACT", "compiled file"))
    return problems


def safe_extract(zip_path: Path, dest: Path, findings: Findings, limits: Limits = Limits(),
                 label: str = "") -> Extracted | None:
    """Extract only safe regular files into an empty dest. Returns None if the zip cannot be opened."""
    prefix = f"{label}!" if label else ""
    dest.mkdir(parents=True, exist_ok=True)
    result = Extracted(root=dest)

    def flag(code: str, name: str, detail: str = "") -> None:
        findings.add(code, prefix + escape(name), detail)
        result.safe = False

    try:
        size = zip_path.stat().st_size
        if size > limits.max_archive_bytes:
            findings.add("ARCHIVE_TOO_LARGE", label or zip_path.name, f"{size} bytes, limit {limits.max_archive_bytes}")
            return None
        archive = zipfile.ZipFile(zip_path)
    except Exception as exc:  # hostile input boundary: any failure means "unreadable"
        findings.add("ARCHIVE_UNREADABLE", label or zip_path.name, type(exc).__name__)
        return None

    with archive:
        infos = archive.infolist()
        if not infos:
            findings.add("ZIP_EMPTY", label or zip_path.name)
            result.safe = False
            return result
        if len(infos) > limits.max_files:
            flag("ZIP_TOO_MANY_FILES", label or zip_path.name, f"{len(infos)} entries, limit {limits.max_files}")
            return result
        declared = sum(max(info.file_size, 0) for info in infos)
        if declared > limits.max_total_bytes:
            flag("ZIP_TOO_BIG", label or zip_path.name, f"declares {declared} bytes, limit {limits.max_total_bytes}")
            return result

        seen: dict = {}
        file_keys: set = set()
        total = 0
        for info in infos:
            raw = info.orig_filename
            is_dir = raw.endswith("/")
            key = raw.replace("\\", "/").rstrip("/").lower()
            clean = True
            for code, detail in name_problems(raw, limits):
                flag(code, raw, detail)
                clean = False
            if not is_dir:
                result.names.append(raw.replace("\\", "/"))
                file_keys.add(key)
            mode = info.external_attr >> 16
            kind = stat.S_IFMT(mode)
            if kind == stat.S_IFLNK:
                flag("ZIP_SYMLINK", raw, "symbolic link")
                clean = False
            elif kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                flag("ZIP_SPECIAL_FILE", raw, f"file type {oct(kind)}")
                clean = False
            if info.flag_bits & 0x41:
                flag("ZIP_ENCRYPTED", raw)
                clean = False
            if key in seen:
                flag("ZIP_DUPLICATE_ENTRY", raw, f"same file as '{escape(seen[key])}'")
                clean = False
            else:
                seen[key] = raw
            suffix = PurePosixPath(raw.rstrip("/")).suffix.lower()
            if not is_dir and suffix in NESTED_EXT:
                flag("ZIP_NESTED_ARCHIVE", raw, f"{suffix} file")
                clean = False
            if not clean or is_dir:
                continue

            rel = PurePosixPath(raw).as_posix()
            target = dest / rel
            try:
                target.resolve().relative_to(dest.resolve())
                target.parent.mkdir(parents=True, exist_ok=True)
            except (ValueError, OSError):
                flag("ZIP_BAD_NAME", raw, "cannot be placed safely")
                continue
            head = b""
            try:
                with archive.open(info) as source, open(target, "xb") as out:
                    while True:
                        chunk = source.read(65536)
                        if not chunk:
                            break
                        if len(head) < 512:
                            head += chunk[: 512 - len(head)]
                        total += len(chunk)
                        if total > limits.max_total_bytes:
                            raise _TooBig
                        out.write(chunk)
            except _TooBig:
                target.unlink(missing_ok=True)
                flag("ZIP_TOO_BIG", raw, f"unpacked bytes passed {limits.max_total_bytes} (header may lie)")
                return result
            except READ_ERRORS as exc:
                target.unlink(missing_ok=True)
                flag("ARCHIVE_UNREADABLE", raw, type(exc).__name__)
                continue
            program = executable_magic(head)
            if program or suffix in EXECUTABLE_EXT:
                target.unlink(missing_ok=True)
                flag("ZIP_EXECUTABLE", raw, program or f"{suffix} file")
                continue
            magic = archive_magic(head)
            if magic and not (magic == "zip" and suffix in OFFICE_EXT):
                target.unlink(missing_ok=True)
                flag("ZIP_NESTED_ARCHIVE", raw, f"{magic} data inside a file named {suffix or 'without extension'}")
                continue
            if (info.file_size > limits.ratio_min_bytes and info.compress_size
                    and info.file_size / info.compress_size > limits.ratio):
                findings.add("ZIP_HIGH_RATIO", prefix + escape(raw), f"ratio {info.file_size // info.compress_size}:1")
            result.files.append(rel)

        for key in file_keys:  # a file and a folder with the same name cannot both exist
            parent = key.rpartition("/")[0]
            while parent:
                if parent in file_keys:
                    flag("ZIP_BAD_NAME", key, "file and folder share a name")
                    break
                parent = parent.rpartition("/")[0]
    return result
