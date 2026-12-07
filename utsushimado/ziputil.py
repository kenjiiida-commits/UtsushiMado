"""Windows で作った ZIP を、日本語のファイル名を文字化けさせずに解凍する。"""

from __future__ import annotations

import os
import shutil
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath


class NeedPassword(Exception):
    pass


class BadPassword(Exception):
    pass


def fix_name(info: zipfile.ZipInfo) -> str:
    """ZIP 内のファイル名を正しい文字に直す。
    UTF-8 の印（0x800）がない名前は、Python が cp437 として読んでいるので、
    元のバイト列に戻して Shift_JIS（cp932）として読み直す。"""
    name = info.filename
    if info.flag_bits & 0x800:
        return name
    try:
        raw = name.encode("cp437")
    except UnicodeEncodeError:
        return name
    for enc in ("utf-8", "cp932"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return name


def was_garbled(info: zipfile.ZipInfo) -> bool:
    return fix_name(info) != info.filename


def _safe_rel(name: str) -> PurePosixPath | None:
    """危ないパス（/ から始まる・.. を含む）を防ぐ。"""
    name = name.replace("\\", "/")
    p = PurePosixPath(name)
    parts = [x for x in p.parts if x not in ("", ".", "/")]
    if not parts or any(x == ".." for x in parts) or name.startswith("/") or ":" in parts[0]:
        return None
    return PurePosixPath(*parts)


@dataclass
class ZipPreview:
    names: list[str]
    garbled: int
    total_size: int
    encrypted: bool


def preview(path: Path) -> ZipPreview:
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        return ZipPreview(
            [fix_name(i) for i in infos],
            sum(1 for i in infos if was_garbled(i)),
            sum(i.file_size for i in infos),
            any(i.flag_bits & 0x1 for i in infos),
        )


def default_dest(path: Path) -> Path:
    base = path.with_suffix("")
    dest = base
    i = 2
    while dest.exists():
        dest = base.with_name(f"{base.name} ({i})")
        i += 1
    return dest


@dataclass
class UnzipResult:
    dest: Path
    files: int = 0
    skipped: list[str] = field(default_factory=list)


def extract(path: Path, dest: Path, password: str | None = None,
            progress=lambda done, total, name: None, cancel=lambda: False) -> UnzipResult:
    res = UnzipResult(dest)
    pwd = password.encode("cp932", errors="replace") if password else None
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        if any(i.flag_bits & 0x1 for i in infos) and not pwd:
            raise NeedPassword()
        total = sum(i.file_size for i in infos) or 1
        done = 0
        dest.mkdir(parents=True, exist_ok=True)
        for info in infos:
            if cancel():
                break
            name = fix_name(info)
            rel = _safe_rel(name)
            if rel is None:
                res.skipped.append(name)
                continue
            target = dest.joinpath(*rel.parts)
            if info.is_dir() or name.endswith(("/", "\\")):
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with z.open(info, pwd=pwd) as src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out, 1024 * 1024)
            except RuntimeError as e:
                target.unlink(missing_ok=True)
                msg = str(e).lower()
                if "password" in msg:
                    raise BadPassword() from e
                res.skipped.append(f"{name}（{e}）")
                continue
            except zipfile.BadZipFile as e:
                target.unlink(missing_ok=True)
                if info.flag_bits & 0x1:
                    raise BadPassword() from e
                res.skipped.append(f"{name}（こわれています）")
                continue
            except NotImplementedError:
                target.unlink(missing_ok=True)
                res.skipped.append(f"{name}（この圧縮方式・暗号方式には対応していません）")
                continue
            try:
                y, mo, d, h, mi, s = info.date_time
                t = time.mktime((y, mo, d, h, mi, s, 0, 0, -1))
                os.utime(target, (t, t))
            except (OverflowError, ValueError, OSError):
                pass
            res.files += 1
            done += info.file_size
            progress(done, total, name)
    return res
