"""Windows の Chrome / Edge / Firefox のブックマークを読み、HTML（どのブラウザでも取り込める形式）に書き出す。"""

from __future__ import annotations

import html
import json
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .winfind import find_ci


@dataclass
class Node:
    title: str
    url: str = ""          # 空ならフォルダ
    children: list["Node"] = field(default_factory=list)

    def count(self) -> int:
        if self.url:
            return 1
        return sum(c.count() for c in self.children)


@dataclass
class BrowserFound:
    name: str              # 例: "Google Chrome（Default）"
    root: Node

    @property
    def count(self) -> int:
        return self.root.count()


CHROMIUM_LIKE = [
    ("Google Chrome", ("AppData", "Local", "Google", "Chrome", "User Data")),
    ("Microsoft Edge", ("AppData", "Local", "Microsoft", "Edge", "User Data")),
    ("Brave", ("AppData", "Local", "BraveSoftware", "Brave-Browser", "User Data")),
    ("Vivaldi", ("AppData", "Local", "Vivaldi", "User Data")),
]

ROOT_NAMES = {"bookmark_bar": "ブックマークバー", "other": "その他のブックマーク", "synced": "モバイルのブックマーク"}


def _chromium_node(d: dict) -> Node | None:
    if d.get("type") == "url":
        url = d.get("url") or ""
        if not url or url.startswith(("chrome:", "edge:", "javascript:")):
            return None
        return Node(d.get("name") or url, url)
    n = Node(d.get("name") or "フォルダ")
    for c in d.get("children") or []:
        cn = _chromium_node(c)
        if cn:
            n.children.append(cn)
    return n


def read_chromium(bookmarks_file: Path) -> Node:
    data = json.loads(bookmarks_file.read_text(encoding="utf-8", errors="replace"))
    top = Node("top")
    for key, label in ROOT_NAMES.items():
        r = (data.get("roots") or {}).get(key)
        if not r:
            continue
        n = _chromium_node(r)
        if n and n.count():
            n.title = label
            top.children.append(n)
    return top


def _profile_label(profile_dir: Path) -> str:
    """Preferences からプロフィール名を読む（なければフォルダ名）。"""
    try:
        prefs = json.loads((profile_dir / "Preferences").read_text(encoding="utf-8", errors="replace"))
        name = (prefs.get("profile") or {}).get("name")
        if name:
            return name
    except (OSError, ValueError):
        pass
    return profile_dir.name


FX_ROOTS = [("toolbar_____", "ブックマークツールバー"), ("menu________", "ブックマークメニュー"),
            ("unfiled_____", "他のブックマーク"), ("mobile______", "モバイルのブックマーク")]


def read_firefox(places: Path) -> Node:
    tmpdir = Path(tempfile.mkdtemp(prefix="utsushi-fx-"))
    try:
        db = tmpdir / "places.sqlite"
        shutil.copy2(places, db)
        wal = places.with_name("places.sqlite-wal")
        if wal.exists():
            shutil.copy2(wal, tmpdir / "places.sqlite-wal")
        con = sqlite3.connect(str(db))
        try:
            rows = con.execute(
                "SELECT b.id, b.type, b.parent, b.position, b.title, b.guid, p.url "
                "FROM moz_bookmarks b LEFT JOIN moz_places p ON b.fk = p.id").fetchall()
        finally:
            con.close()
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    by_parent: dict[int, list] = {}
    by_guid = {}
    for r in rows:
        by_parent.setdefault(r[2], []).append(r)
        by_guid[r[5]] = r
    for lst in by_parent.values():
        lst.sort(key=lambda r: r[3] or 0)

    def build(row, depth=0) -> Node | None:
        bid, typ, _p, _pos, title, _g, url = row
        if typ == 1:
            if not url or url.startswith(("place:", "about:", "javascript:")):
                return None
            return Node(title or url, url)
        if typ == 2 and depth < 50:
            n = Node(title or "フォルダ")
            for c in by_parent.get(bid, []):
                cn = build(c, depth + 1)
                if cn:
                    n.children.append(cn)
            return n
        return None

    top = Node("top")
    for guid, label in FX_ROOTS:
        r = by_guid.get(guid)
        if not r:
            continue
        n = build(r)
        if n and n.count():
            n.title = label
            top.children.append(n)
    return top


def find_all(user_dir: Path) -> tuple[list[BrowserFound], list[str]]:
    found: list[BrowserFound] = []
    errors: list[str] = []
    for name, parts in CHROMIUM_LIKE:
        ud = find_ci(user_dir, *parts)
        if not ud or not ud.is_dir():
            continue
        profiles = sorted([p for p in ud.iterdir() if p.is_dir()
                           and (p.name == "Default" or p.name.startswith("Profile "))],
                          key=lambda p: (p.name != "Default", p.name))
        for prof in profiles:
            bm = prof / "Bookmarks"
            if not bm.is_file():
                continue
            try:
                root = read_chromium(bm)
            except (OSError, ValueError) as e:
                errors.append(f"{name}（{prof.name}）：読めませんでした（{e}）")
                continue
            if root.count():
                label = _profile_label(prof)
                found.append(BrowserFound(f"{name}（{label}）", root))
    fx = find_ci(user_dir, "AppData", "Roaming", "Mozilla", "Firefox", "Profiles")
    if fx and fx.is_dir():
        for prof in sorted(fx.iterdir()):
            places = prof / "places.sqlite"
            if not places.is_file():
                continue
            try:
                root = read_firefox(places)
            except (OSError, sqlite3.Error) as e:
                errors.append(f"Firefox（{prof.name}）：読めませんでした（{e}）")
                continue
            if root.count():
                label = prof.name.split(".", 1)[-1] if "." in prof.name else prof.name
                found.append(BrowserFound(f"Mozilla Firefox（{label}）", root))
    return found, errors


def _write_node(n: Node, out: list[str], indent: int) -> None:
    pad = "    " * indent
    if n.url:
        out.append(f'{pad}<DT><A HREF="{html.escape(n.url, quote=True)}">{html.escape(n.title)}</A>')
        return
    out.append(f"{pad}<DT><H3>{html.escape(n.title)}</H3>")
    out.append(f"{pad}<DL><p>")
    for c in n.children:
        _write_node(c, out, indent + 1)
    out.append(f"{pad}</DL><p>")


def export_html(browsers: list[BrowserFound], dest: Path) -> Path:
    """Netscape ブックマーク形式で書き出す。ブラウザごとにフォルダを分ける。"""
    out = [
        "<!DOCTYPE NETSCAPE-Bookmark-file-1>",
        '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
        "<TITLE>Bookmarks</TITLE>",
        "<H1>Windowsのブックマーク（うつし窓）</H1>",
        "<DL><p>",
    ]
    for b in browsers:
        folder = Node(f"Windowsの {b.name}", children=b.root.children)
        _write_node(folder, out, 1)
    out.append("</DL><p>")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(out) + "\n", encoding="utf-8")
    return dest
