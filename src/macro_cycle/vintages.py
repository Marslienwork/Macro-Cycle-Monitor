"""Archive of raw downloaded content for non-FRED sources (FRED has ALFRED vintages instead).

Layout: data/raw/vintages/<source>/<stem>_<YYYY-MM-DD>.<ext>
- A download is saved only if its SHA256 differs from the most recent archived file with the
  same stem; otherwise nothing is written and the result is "unchanged". A source may pass its
  own comparator instead (Yahoo: content comparison with a tolerance on Adj Close).
- A changed file on a day that already has one is saved as <stem>_<date>_<HHMM>.<ext>,
  so no earlier download is ever overwritten. Nothing here deletes files.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

_UNSAFE = re.compile(r"[^A-Za-z0-9._+-]")


@dataclass
class VintageResult:
    status: str  # "saved" or "unchanged"
    path: Path  # file written, or the identical existing file
    sha256: str
    by_content: bool = False  # "unchanged" decided by a comparator although bytes differ


def safe_stem(name: str) -> str:
    """Filesystem-safe stem, e.g. '^GSPC' -> '_GSPC', 'GC=F' -> 'GC_F'."""
    return _UNSAFE.sub("_", name)


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def latest(vintage_dir: Path, stem: str, ext: str) -> Path | None:
    pat = re.compile(rf"^{re.escape(stem)}_\d{{4}}-\d{{2}}-\d{{2}}(_\d{{4}})?\.{re.escape(ext)}$")
    files = sorted(p for p in Path(vintage_dir).glob(f"{stem}_*.{ext}") if pat.match(p.name))
    return files[-1] if files else None  # names sort chronologically ('.' < '_')


def save(content: bytes, vintage_dir: Path, stem: str, ext: str, download_date: str, time_label: str,
         same: Callable[[bytes, bytes], bool] | None = None) -> VintageResult:
    """`same(previous, new)` decides "unchanged" when given; default is SHA256 equality."""
    vintage_dir = Path(vintage_dir)
    digest = sha256_bytes(content)
    prev = latest(vintage_dir, stem, ext)
    if prev is not None:
        prev_bytes = prev.read_bytes()
        if sha256_bytes(prev_bytes) == digest:
            return VintageResult("unchanged", prev, digest)
        if same is not None and same(prev_bytes, content):
            return VintageResult("unchanged", prev, digest, by_content=True)
    vintage_dir.mkdir(parents=True, exist_ok=True)
    path = vintage_dir / f"{stem}_{download_date}.{ext}"
    if path.exists():
        path = vintage_dir / f"{stem}_{download_date}_{time_label}.{ext}"
    path.write_bytes(content)
    return VintageResult("saved", path, digest)


def copy_legacy(old_dir: Path, new_dir: Path) -> list[str]:
    """Copy files from an old archive folder into the new layout (never deletes the old files).

    Files already present in new_dir with identical content are skipped. A name clash with
    different content is an error (nothing is overwritten). Returns names copied.
    """
    old_dir, new_dir = Path(old_dir), Path(new_dir)
    copied: list[str] = []
    if not old_dir.is_dir():
        return copied
    for src in sorted(old_dir.iterdir()):
        if not src.is_file():
            continue
        dst = new_dir / src.name
        if dst.exists():
            if sha256_bytes(dst.read_bytes()) != sha256_bytes(src.read_bytes()):
                raise RuntimeError(f"legacy archive clash with different content: {src} vs {dst}")
            continue
        new_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        if sha256_bytes(dst.read_bytes()) != sha256_bytes(src.read_bytes()):
            raise RuntimeError(f"copy verification failed: {src} -> {dst}")
        copied.append(src.name)
    return copied
