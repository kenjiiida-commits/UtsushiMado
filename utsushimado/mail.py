"""メールの引越し：Windows の Thunderbird をそのまま Ubuntu へ。Outlook のデータ（.pst）も変換する。"""

from __future__ import annotations

import configparser
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .winfind import find_ci


# ---------------------------------------------------------------- Windows 側
@dataclass
class TbProfile:
    name: str
    path: Path
    size: int = 0


def _dir_size(p: Path) -> int:
    total = 0
    for dp, _dn, fn in os.walk(p):
        for f in fn:
            try:
                total += (Path(dp) / f).stat().st_size
            except OSError:
                pass
    return total


def windows_thunderbird(user_dir: Path) -> list[TbProfile]:
    tb = find_ci(user_dir, "AppData", "Roaming", "Thunderbird")
    if not tb:
        return []
    out: list[TbProfile] = []
    ini = find_ci(tb, "profiles.ini")
    seen = set()
    if ini:
        cp = configparser.ConfigParser(interpolation=None)
        try:
            cp.read(ini, encoding="utf-8")
        except (configparser.Error, OSError):
            cp = None
        if cp:
            for sec in cp.sections():
                if not sec.lower().startswith("profile"):
                    continue
                rel = cp.get(sec, "Path", fallback="").replace("\\", "/")
                if not rel:
                    continue
                p = find_ci(tb, *rel.split("/")) if cp.get(sec, "IsRelative", fallback="1") == "1" else None
                if p and p.is_dir() and str(p) not in seen:
                    seen.add(str(p))
                    out.append(TbProfile(cp.get(sec, "Name", fallback=p.name), p))
    prof_dir = find_ci(tb, "Profiles")
    if prof_dir and prof_dir.is_dir():
        for p in sorted(prof_dir.iterdir()):
            if p.is_dir() and str(p) not in seen and (p / "prefs.js").exists():
                seen.add(str(p))
                out.append(TbProfile(p.name, p))
    for t in out:
        t.size = _dir_size(t.path)
    return [t for t in out if (t.path / "prefs.js").exists()]


def windows_pst(user_dir: Path) -> list[Path]:
    """Outlook のデータファイル（.pst）を探す。"""
    out = []
    cands = [find_ci(user_dir, "AppData", "Local", "Microsoft", "Outlook"),
             find_ci(user_dir, "Documents", "Outlook Files"),
             find_ci(user_dir, "Documents", "Outlook ファイル")]
    for c in cands:
        if c and c.is_dir():
            for p in sorted(c.glob("*")):
                if p.suffix.lower() == ".pst" and p.is_file() and p not in out:
                    out.append(p)
    return out


# ---------------------------------------------------------------- Ubuntu 側
def ubuntu_tb_root(base: Path | None = None) -> Path:
    """Ubuntu の Thunderbird のプロフィール置き場。snap 版なら ~/snap/... 。"""
    if base:
        return base / ".thunderbird"
    snap = Path.home() / "snap" / "thunderbird" / "common" / ".thunderbird"
    if snap.exists() or (Path.home() / "snap" / "thunderbird").exists():
        return snap
    try:
        if subprocess.run(["snap", "list", "thunderbird"], capture_output=True, timeout=10).returncode == 0:
            return snap
    except (OSError, subprocess.SubprocessError):
        pass
    return Path.home() / ".thunderbird"


def thunderbird_installed() -> bool:
    if shutil.which("thunderbird"):
        return True
    try:
        return subprocess.run(["snap", "list", "thunderbird"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def thunderbird_running() -> bool:
    try:
        return subprocess.run(["pgrep", "-x", "thunderbird"], capture_output=True, timeout=5).returncode == 0 or \
            subprocess.run(["pgrep", "-f", "thunderbird/.*thunderbird-bin"], capture_output=True,
                           timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _read_ini(path: Path) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str  # 大文字小文字をそのまま
    if path.exists():
        cp.read(path, encoding="utf-8")
    return cp


def _write_ini(cp: configparser.ConfigParser, path: Path) -> None:
    with open(path, "w", encoding="utf-8") as f:
        cp.write(f, space_around_delimiters=False)


def copy_thunderbird(src: TbProfile, tb_root: Path, progress=lambda d, t, n: None,
                     cancel=lambda: False) -> Path:
    """Windows のプロフィールを丸ごとコピーし、Ubuntu の Thunderbird のふだん使うプロフィールにする。"""
    tb_root.mkdir(parents=True, exist_ok=True)
    name = src.path.name.split(".", 1)[-1] if "." in src.path.name else src.path.name
    dest = tb_root / f"windows.{name}"
    i = 2
    while dest.exists():
        dest = tb_root / f"windows{i}.{name}"
        i += 1
    total = src.size or 1
    done = 0
    for dp, dn, fn in os.walk(src.path):
        rel = Path(dp).relative_to(src.path)
        # 一時ファイル・キャッシュは要らない
        dn[:] = [d for d in dn if d.lower() not in ("cache2", "startupcache", "crashes", "minidumps")]
        (dest / rel).mkdir(parents=True, exist_ok=True)
        for f in fn:
            if cancel():
                shutil.rmtree(dest, ignore_errors=True)
                raise RuntimeError("やめました")
            if f.lower() in ("parent.lock", "lock", ".parentlock", "compatibility.ini"):
                continue
            s = Path(dp) / f
            try:
                shutil.copyfile(s, dest / rel / f)
                done += s.stat().st_size
            except OSError:
                continue
            progress(done, total, str(rel / f))

    # profiles.ini に登録してふだん使うプロフィールにする
    ini_path = tb_root / "profiles.ini"
    cp = _read_ini(ini_path)
    if not cp.has_section("General"):
        cp["General"] = {"StartWithLastProfile": "1", "Version": "2"}
    n = 0
    while cp.has_section(f"Profile{n}"):
        cp[f"Profile{n}"].pop("Default", None)
        n += 1
    cp[f"Profile{n}"] = {"Name": "Windowsから", "IsRelative": "1", "Path": dest.name, "Default": "1"}
    for sec in cp.sections():
        if sec.startswith("Install"):
            cp[sec]["Default"] = dest.name
    _write_ini(cp, ini_path)
    inst_path = tb_root / "installs.ini"
    if inst_path.exists():
        ci = _read_ini(inst_path)
        for sec in ci.sections():
            ci[sec]["Default"] = dest.name
        _write_ini(ci, inst_path)
    return dest


def default_ubuntu_profile(tb_root: Path) -> Path | None:
    cp = _read_ini(tb_root / "profiles.ini")
    chosen = None
    for sec in cp.sections():
        if sec.startswith("Install") and cp[sec].get("Default"):
            chosen = cp[sec]["Default"]
            break
    if not chosen:
        for sec in cp.sections():
            if sec.startswith("Profile") and cp[sec].get("Default") == "1":
                chosen = cp[sec].get("Path")
                break
    if not chosen:
        for sec in cp.sections():
            if sec.startswith("Profile"):
                chosen = cp[sec].get("Path")
                break
    if not chosen:
        return None
    p = Path(chosen) if chosen.startswith("/") else tb_root / chosen
    return p if p.is_dir() else None


# ---------------------------------------------------------------- Outlook (.pst)
def readpst_available() -> bool:
    return bool(shutil.which("readpst"))


def _mbox_tree_to_thunderbird(src: Path, dest_file: Path) -> int:
    """readpst -r の出力（フォルダ/mbox）を Thunderbird の形（フォルダ名のファイル + .sbd）にする。"""
    count = 0
    mbox = src / "mbox"
    dest_file.parent.mkdir(parents=True, exist_ok=True)
    if mbox.is_file():
        shutil.copyfile(mbox, dest_file)
        count += 1
    else:
        dest_file.write_bytes(b"")
    subs = [d for d in sorted(src.iterdir()) if d.is_dir()]
    if subs:
        sbd = dest_file.with_name(dest_file.name + ".sbd")
        for d in subs:
            count += _mbox_tree_to_thunderbird(d, sbd / d.name)
    return count


def convert_pst(pst: Path, tb_profile: Path, folder_name: str = "Outlookから") -> int:
    """.pst を変換して、Thunderbird の「ローカルフォルダ」に入れる。入れたフォルダ数を返す。"""
    if not readpst_available():
        raise RuntimeError("変換ソフト（pst-utils）が入っていません。")
    local = tb_profile / "Mail" / "Local Folders"
    local.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="utsushi-pst-"))
    try:
        r = subprocess.run(["readpst", "-r", "-q", "-o", str(tmp), str(pst)],
                           capture_output=True, text=True, timeout=3600)
        if r.returncode != 0:
            raise RuntimeError("変換できませんでした：" + (r.stderr or r.stdout).strip()[-200:])
        roots = [d for d in tmp.iterdir() if d.is_dir()]
        if not roots:
            raise RuntimeError("メールが見つかりませんでした。")
        name = folder_name
        i = 2
        while (local / name).exists():
            name = f"{folder_name}{i}"
            i += 1
        top = local / name
        if len(roots) == 1:
            return _mbox_tree_to_thunderbird(roots[0], top)
        top.write_bytes(b"")
        return sum(_mbox_tree_to_thunderbird(d, local / (name + ".sbd") / d.name) for d in roots)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
