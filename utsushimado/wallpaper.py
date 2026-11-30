"""Windows で使っていた壁紙を探して、Ubuntu の壁紙にする。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .winfind import find_ci

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def image_ext(path: Path) -> str | None:
    try:
        with open(path, "rb") as f:
            head = f.read(12)
    except OSError:
        return None
    if head.startswith(b"\xff\xd8"):
        return ".jpg"
    if head.startswith(b"\x89PNG"):
        return ".png"
    if head.startswith(b"BM"):
        return ".bmp"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    return None


def current_wallpaper(user_dir: Path) -> Path | None:
    """Windows が今使っている壁紙（TranscodedWallpaper）。"""
    themes = find_ci(user_dir, "AppData", "Roaming", "Microsoft", "Windows", "Themes")
    if not themes:
        return None
    tw = find_ci(themes, "TranscodedWallpaper")
    if tw and tw.is_file() and image_ext(tw):
        return tw
    cached = find_ci(themes, "CachedFiles")
    if cached and cached.is_dir():
        imgs = sorted((p for p in cached.iterdir() if image_ext(p)),
                      key=lambda p: p.stat().st_mtime, reverse=True)
        if imgs:
            return imgs[0]
    return None


def standard_wallpapers(win_root: Path) -> list[Path]:
    web = find_ci(win_root, "Windows", "Web")
    if not web:
        return []
    out = []
    for sub in ("Wallpaper", "4K"):
        d = find_ci(web, sub)
        if d and d.is_dir():
            for p in sorted(d.rglob("*")):
                if p.is_file() and p.suffix.lower() in IMAGE_EXT:
                    out.append(p)
    return out


def import_wallpapers(current: Path | None, extra: list[Path], dest_dir: Path) -> Path | None:
    """壁紙をコピー。今の壁紙のコピー先を返す。"""
    dest_dir.mkdir(parents=True, exist_ok=True)
    main = None
    if current:
        main = dest_dir / ("Windowsの壁紙" + (image_ext(current) or ".jpg"))
        shutil.copyfile(current, main)
    for p in extra:
        parts = [x for x in p.parent.parts[-2:] if x.lower() not in ("wallpaper", "web", "4k")]
        name = "_".join(parts + [p.name]) if parts else p.name
        d = dest_dir / "Windows標準" / name
        d.parent.mkdir(parents=True, exist_ok=True)
        if not d.exists():
            shutil.copyfile(p, d)
    return main


def set_wallpaper(path: Path) -> None:
    uri = path.resolve().as_uri()
    for key in ("picture-uri", "picture-uri-dark"):
        subprocess.run(["gsettings", "set", "org.gnome.desktop.background", key, uri],
                       capture_output=True, timeout=10)
    subprocess.run(["gsettings", "set", "org.gnome.desktop.background", "picture-options", "zoom"],
                   capture_output=True, timeout=10)
