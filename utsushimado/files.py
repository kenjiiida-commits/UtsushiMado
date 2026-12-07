"""Windows のユーザーフォルダから Ubuntu のフォルダへファイルをコピーする。"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .winfind import find_ci

# (キー, 表示名, Windowsのフォルダ名, xdg-user-dir の名前, OneDrive 内の候補名)
CATEGORIES = [
    ("documents", "ドキュメント", "Documents", "DOCUMENTS", ["Documents", "ドキュメント"]),
    ("pictures", "ピクチャ（写真）", "Pictures", "PICTURES", ["Pictures", "画像", "ピクチャ"]),
    ("music", "ミュージック", "Music", "MUSIC", ["Music", "ミュージック"]),
    ("videos", "ビデオ（動画）", "Videos", "VIDEOS", ["Videos", "ビデオ"]),
    ("desktop", "デスクトップ", "Desktop", "DESKTOP", ["Desktop", "デスクトップ"]),
    ("downloads", "ダウンロード", "Downloads", "DOWNLOAD", ["ダウンロード"]),
]

SKIP_FILES = {"desktop.ini", "thumbs.db", "ntuser.dat", "ehthumbs.db", "~$"}
SKIP_DIRS = {"my music", "my pictures", "my videos", "$recycle.bin"}

FALLBACK_DIRS = {
    "DOCUMENTS": "Documents", "PICTURES": "Pictures", "MUSIC": "Music",
    "VIDEOS": "Videos", "DESKTOP": "Desktop", "DOWNLOAD": "Downloads",
}


def xdg_dir(name: str) -> Path:
    home = Path.home()
    try:
        r = subprocess.run(["xdg-user-dir", name], capture_output=True, text=True, timeout=5)
        p = Path(r.stdout.strip())
        if r.returncode == 0 and p.is_absolute() and p != home:
            return p
    except (OSError, subprocess.SubprocessError):
        pass
    return home / FALLBACK_DIRS.get(name, name)


def sources_for(user_dir: Path, key: str) -> list[Path]:
    """カテゴリのコピー元（通常のフォルダ + OneDrive 内のフォルダ）。"""
    for k, _label, win_name, _xdg, od_names in CATEGORIES:
        if k != key:
            continue
        out = []
        # 英語名のほか、USB に日本語名でコピーした場合（ドキュメント など）も探す
        for n in [win_name] + od_names:
            p = find_ci(user_dir, n)
            if p and p.is_dir() and not p.is_symlink() and p not in out:
                out.append(p)
        od = find_ci(user_dir, "OneDrive")
        if od and od.is_dir():
            for n in od_names:
                q = find_ci(od, n)
                if q and q.is_dir() and q not in out:
                    out.append(q)
        return out
    return []


def _skip_file(name: str) -> bool:
    low = name.lower()
    return low in SKIP_FILES or low.startswith("~$")


def iter_files(src: Path):
    """コピーするファイルを (絶対パス, 相対パス, 大きさ) で返す。リンクは飛ばす。"""
    for dirpath, dirnames, filenames in os.walk(src, followlinks=False):
        dp = Path(dirpath)
        keep = []
        for d in dirnames:
            full = dp / d
            if d.lower() in SKIP_DIRS or full.is_symlink():
                continue
            keep.append(d)
        dirnames[:] = keep
        for f in filenames:
            if _skip_file(f):
                continue
            full = dp / f
            try:
                if full.is_symlink():
                    continue
                size = full.stat().st_size
            except OSError:
                continue
            yield full, full.relative_to(src), size


@dataclass
class CopyJob:
    key: str
    label: str
    sources: list[Path]
    dest: Path
    files: int = 0
    bytes: int = 0


def build_jobs(user_dir: Path, keys: list[str], into_subfolder: bool,
               base: Path | None = None) -> list[CopyJob]:
    """base を指定すると（お試しモード）、全部 base の中にコピーする。"""
    jobs = []
    for k, label, _w, xdg, _od in CATEGORIES:
        if k not in keys:
            continue
        dest = (base / label.split("（")[0]) if base else xdg_dir(xdg)
        if into_subfolder and not base:
            dest = dest / "Windowsから"
        jobs.append(CopyJob(k, label, sources_for(user_dir, k), dest))
    return jobs


def measure(jobs: list[CopyJob], cancel=lambda: False) -> None:
    for job in jobs:
        job.files = job.bytes = 0
        for src in job.sources:
            for _full, _rel, size in iter_files(src):
                if cancel():
                    return
                job.files += 1
                job.bytes += size


def free_space(path: Path) -> int:
    p = path
    while not p.exists() and p != p.parent:
        p = p.parent
    return shutil.disk_usage(p).free


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f}{unit}" if unit in ("B", "KB") else f"{n:.1f}{unit}"
        n /= 1024
    return str(n)


def _same(p: Path, size: int) -> bool:
    try:
        return p.is_file() and p.stat().st_size == size
    except OSError:
        return False


def resolve_dest(dest: Path, size: int) -> tuple[Path, str]:
    """コピー先を決める。("new" | "skip" | "rename")。
    同じ大きさのファイルがすでにある（前にコピー済み）なら skip。"""
    if not dest.exists():
        return dest, "new"
    if _same(dest, size):
        return dest, "skip"
    stem, suf = dest.stem, dest.suffix
    i = 1
    while True:
        cand = dest.with_name(f"{stem} (Windows{'' if i == 1 else ' ' + str(i)}){suf}")
        if not cand.exists():
            return cand, "rename"
        if _same(cand, size):
            return cand, "skip"
        i += 1


@dataclass
class CopyReport:
    copied: int = 0
    skipped: int = 0
    renamed: int = 0
    failed: list[str] = field(default_factory=list)
    cancelled: bool = False


CHUNK = 4 * 1024 * 1024


def run_copy(jobs: list[CopyJob], progress, cancel) -> CopyReport:
    """progress(done_bytes, total_bytes, 今のファイル名)"""
    rep = CopyReport()
    total = sum(j.bytes for j in jobs) or 1
    done = 0
    for job in jobs:
        for src in job.sources:
            for full, rel, size in iter_files(src):
                if cancel():
                    rep.cancelled = True
                    return rep
                dest = job.dest / rel
                tmp = None
                try:
                    dest, status = resolve_dest(dest, size)
                    if status == "skip":
                        rep.skipped += 1  # もうコピー済み
                        done += size
                        progress(done, total, str(rel))
                        continue
                    if status == "rename":
                        rep.renamed += 1
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    tmp = dest.with_name(dest.name + ".utsushi-part")
                    with open(full, "rb") as fi, open(tmp, "wb") as fo:
                        while True:
                            if cancel():
                                fo.close()
                                tmp.unlink(missing_ok=True)
                                rep.cancelled = True
                                return rep
                            buf = fi.read(CHUNK)
                            if not buf:
                                break
                            fo.write(buf)
                            done += len(buf)
                            progress(done, total, str(rel))
                    os.replace(tmp, dest)
                    try:
                        st = full.stat()
                        os.utime(dest, (st.st_atime, st.st_mtime))
                    except OSError:
                        pass
                    rep.copied += 1
                except OSError as e:
                    rep.failed.append(f"{rel}：{e.strerror or e}")
                    if tmp is not None:
                        try:
                            tmp.unlink(missing_ok=True)
                        except OSError:
                            pass
    return rep
