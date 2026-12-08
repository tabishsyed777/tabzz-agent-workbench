"""Bounded UTF-8 source snapshots. Only fresh directories receive extracted files."""

import hashlib
import json
import os
import re
import stat
import unicodedata
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

LIMIT = 12 * 1024 * 1024
COUNT = 600
PER_FILE = 512 * 1024
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|sk-ant-[\w-]{12,}|gh[pousr]_[\w]{20,}|AKIA[0-9A-Z]{16}|(?im:^\s*(?:password|api_key|access_token|secret_key)\s*[:=]\s*[^\s]{6,})"
)
TYPES = {
    ".py",
    ".json",
    ".md",
    ".txt",
    ".toml",
    ".yaml",
    ".yml",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".html",
    ".css",
    ".csv",
    ".sql",
    ".xml",
    ".lock",
}


def check(name):
    parts = name.split("/")
    if (
        len(name) > 240
        or any(
            not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]{0,79}", p)
            or p.endswith((" ", "."))
            for p in parts
        )
        or any(
            p.lower()
            in {"node_modules", "venv", "__pycache__", "secrets", "credentials"}
            for p in parts
        )
        or Path(name).stem.lower()
        in {"secrets", "credentials", "password", "token", "id_rsa"}
        or (
            Path(name).suffix.lower() not in TYPES
            and parts[-1] not in {"Dockerfile", "LICENSE", "Makefile"}
        )
    ):
        raise ValueError("Unsupported or unsafe source path")
    return name


def content(data):
    if len(data) > PER_FILE or b"\x00" in data or SECRET.search(data.decode("utf-8")):
        raise ValueError(
            "Source file exceeds text limits or contains a credential pattern"
        )
    return data


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unpack(source, destination, expected=None):
    blob = source.read_bytes()
    if len(blob) > LIMIT or expected and digest(blob) != expected:
        raise ValueError("Archive checksum or size mismatch")
    destination.mkdir(parents=True, exist_ok=False)
    names = set()
    total = 0
    try:
        with ZipFile(source) as z:
            if len(z.infolist()) > COUNT:
                raise ValueError("File count exceeds limit")
            for i in z.infolist():
                name = i.filename.rstrip("/") if i.is_dir() else i.filename
                check(name + "/file.txt" if i.is_dir() else name)
                key = unicodedata.normalize("NFC", name).casefold()
                if (
                    key in names
                    or i.flag_bits & 1
                    or stat.S_IFMT(i.external_attr >> 16)
                    not in {0, stat.S_IFDIR, stat.S_IFREG}
                ):
                    raise ValueError("Conflicting or unsupported archive member")
                names.add(key)
                total += i.file_size
                if total > LIMIT or i.file_size > PER_FILE:
                    raise ValueError("Archive expansion limit")
                target = destination / name
                if i.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as f:
                        f.write(content(z.read(i)))
    except (BadZipFile, OSError, RuntimeError, NotImplementedError) as exc:
        raise ValueError("Invalid or conflicting archive") from exc


def snapshot(root, directory):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (uuid4().hex + ".zip")
    tmp = path.with_suffix(".part")
    files = {}
    total = 0
    try:
        with ZipFile(tmp, "x", ZIP_DEFLATED) as z:
            for p in sorted(root.rglob("*")):
                if p.is_symlink():
                    raise ValueError("Unsupported link")
                if p.is_dir():
                    continue
                name = check(p.relative_to(root).as_posix())
                data = content(p.read_bytes())
                total += len(data)
                if total > LIMIT or len(files) >= COUNT:
                    raise ValueError("Snapshot exceeds limits")
                files[name] = digest(data)
                z.writestr(name, data)
        with ZipFile(tmp) as z:
            if z.testzip():
                raise ValueError("Integrity check failed")
        os.link(tmp, path)
        return path.name, digest(path.read_bytes()), json.dumps(files, sort_keys=True)
    finally:
        tmp.unlink(missing_ok=True)
