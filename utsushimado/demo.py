"""お試しモード：Windowsがないパソコンでも試せるように、ニセのWindowsフォルダを作る。"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter

# お試しでコピーしたものは全部ここに入る（消せば元通り）
DEMO_OUT = Path.home() / "うつし窓のお試し"


def _wallpaper(path: Path, w=1280, h=720) -> None:
    img = QImage(w, h, QImage.Format_RGB32)
    p = QPainter(img)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor("#0a4ea8"))
    g.setColorAt(1, QColor("#58b4f0"))
    p.fillRect(0, 0, w, h, g)
    p.end()
    img.save(str(path), "JPG")


class _SJIS(zipfile.ZipInfo):
    """Windows のように、ファイル名を Shift_JIS で書く。"""

    def _encodeFilenameFlags(self):
        self.flag_bits &= ~0x800
        return self.filename.encode("cp932"), self.flag_bits


def make_sample_zip(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(_SJIS("会議資料/"), "")
        z.writestr(_SJIS("会議資料/議事録①.txt"), "お試しのファイルです。\n".encode("cp932"))
        z.writestr(_SJIS("会議資料/見積書（案）.csv"), "品名,金額\nノート,500\n".encode("cp932"))
        z.writestr(_SJIS("写真/旅行の海.txt"), "写真のかわり\n".encode("cp932"))
    return path


def make_fake_windows() -> Path:
    root = Path(tempfile.gettempdir()) / "utsushimado-demo-windows"
    shutil.rmtree(root, ignore_errors=True)
    (root / "Windows/System32").mkdir(parents=True)
    (root / "Windows/Web/Wallpaper/Windows").mkdir(parents=True)
    u = root / "Users/taro"
    for d in ["Documents/仕事", "Pictures/旅行", "Music", "Videos", "Desktop", "Downloads", "OneDrive/画像"]:
        (u / d).mkdir(parents=True)
    (u / "NTUSER.DAT").write_bytes(b"x")
    (root / "Users/Public").mkdir()
    (u / "Documents/仕事/報告書.txt").write_text("お試し用のファイルです。\n", encoding="utf-8")
    (u / "Documents/家計簿.csv").write_text("日付,金額\n11/1,1200\n", encoding="utf-8")
    (u / "Documents/desktop.ini").write_text("x")
    _wallpaper(u / "Pictures/旅行/海.jpg", 640, 400)
    _wallpaper(u / "OneDrive/画像/スマホの写真.jpg", 400, 640)
    (u / "Music/お試し.mp3").write_bytes(os.urandom(2000))
    (u / "Desktop/メモ.txt").write_text("買い物：牛乳、パン\n", encoding="utf-8")
    th = u / "AppData/Roaming/Microsoft/Windows/Themes"
    th.mkdir(parents=True)
    _wallpaper(th / "TranscodedWallpaper")
    _wallpaper(root / "Windows/Web/Wallpaper/Windows/img0.jpg")

    c = u / "AppData/Local/Google/Chrome/User Data/Default"
    c.mkdir(parents=True)
    (c / "Bookmarks").write_text(json.dumps({"roots": {
        "bookmark_bar": {"type": "folder", "name": "Bookmarks bar", "children": [
            {"type": "url", "name": "Yahoo! JAPAN", "url": "https://www.yahoo.co.jp/"},
            {"type": "folder", "name": "勉強", "children": [
                {"type": "url", "name": "法務省", "url": "https://www.moj.go.jp/"}]}]},
        "other": {"type": "folder", "name": "Other", "children": []}}}, ensure_ascii=False), encoding="utf-8")
    (c / "Preferences").write_text(json.dumps({"profile": {"name": "たろう"}}), encoding="utf-8")

    f = u / "AppData/Roaming/Mozilla/Firefox/Profiles/abc.default-release"
    f.mkdir(parents=True)
    con = sqlite3.connect(f / "places.sqlite")
    con.executescript("""
    create table moz_places(id integer primary key, url text, title text);
    create table moz_bookmarks(id integer primary key, type int, fk int, parent int, position int, title text, guid text);
    insert into moz_places values(1,'https://ubuntu.com/','Ubuntu');
    insert into moz_bookmarks values(1,2,null,0,0,'','root________'),(2,2,null,1,0,'menu','menu________'),
    (3,2,null,1,1,'toolbar','toolbar_____'),(10,1,1,3,0,'Ubuntu公式','x1');
    """)
    con.commit()
    con.close()

    # Thunderbird
    tb = u / "AppData/Roaming/Thunderbird"
    prof = tb / "Profiles/x1y2z3.default-release"
    (prof / "Mail/pop.example.jp").mkdir(parents=True)
    (tb / "profiles.ini").write_text("[Profile0]\nName=default-release\nIsRelative=1\n"
                                     "Path=Profiles/x1y2z3.default-release\nDefault=1\n\n"
                                     "[General]\nStartWithLastProfile=1\nVersion=2\n", encoding="utf-8")
    (prof / "prefs.js").write_text('user_pref("mail.identity.id1.fullName", "たろう");\n', encoding="utf-8")
    (prof / "Mail/pop.example.jp/Inbox").write_text("From taro@example.jp\nSubject: test\n\nお試し\n",
                                                    encoding="utf-8")
    (prof / "abook.sqlite").write_bytes(b"x" * 4096)
    make_sample_zip(u / "Downloads" / "Windowsで作ったZIP.zip")

    for d in ["Program Files/Microsoft Office", "Program Files (x86)/Microsoft/Edge", "Program Files/VideoLAN/VLC",
              "Program Files/7-Zip", "Program Files (x86)/Steam", "ProgramData/Microsoft/Windows/Start Menu/Programs"]:
        (root / d).mkdir(parents=True)
    for n in ["Word", "LINE", "カシミール3D"]:
        (root / f"ProgramData/Microsoft/Windows/Start Menu/Programs/{n}.lnk").write_text("x")
    return root
