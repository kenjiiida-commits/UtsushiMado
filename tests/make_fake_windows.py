"""テスト用のニセWindowsフォルダを作る:  python3 tests/make_fake_windows.py /tmp/fakewin"""
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QColor, QGuiApplication, QImage  # noqa: E402

app = QGuiApplication(sys.argv[:1])
R = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/fakewin")
shutil.rmtree(R, ignore_errors=True)
(R / "Windows/System32").mkdir(parents=True)
(R / "Windows/Web/Wallpaper/Windows").mkdir(parents=True)
u = R / "Users/taro"
for d in ["Documents/仕事", "Pictures/旅行", "Music", "Videos", "Desktop", "Downloads", "OneDrive/画像"]:
    (u / d).mkdir(parents=True)
(u / "NTUSER.DAT").write_bytes(b"x")
(R / "Users/Public").mkdir()
(u / "Documents/仕事/報告書.docx").write_bytes(os.urandom(200000))
(u / "Documents/desktop.ini").write_text("x")
os.symlink(u / "Music", u / "Documents/My Music")
(u / "Pictures/旅行/a.jpg").write_bytes(os.urandom(5_000_000))
(u / "OneDrive/画像/b.png").write_bytes(os.urandom(1000))
(u / "Music/song.mp3").write_bytes(os.urandom(3000))
(u / "Desktop/メモ.txt").write_text("hello")
img = QImage(800, 450, QImage.Format_RGB32)
img.fill(QColor("#2a6"))
th = u / "AppData/Roaming/Microsoft/Windows/Themes"
th.mkdir(parents=True)
img.save(str(th / "TranscodedWallpaper"), "JPG")
img.save(str(R / "Windows/Web/Wallpaper/Windows/img0.jpg"))
c = u / "AppData/Local/Google/Chrome/User Data/Default"
c.mkdir(parents=True)
(c / "Bookmarks").write_text(json.dumps({"roots": {
    "bookmark_bar": {"type": "folder", "name": "Bookmarks bar", "children": [
        {"type": "url", "name": "Yahoo! JAPAN", "url": "https://www.yahoo.co.jp/"},
        {"type": "folder", "name": "勉強", "children": [
            {"type": "url", "name": "法務省 <司法書士>", "url": "https://www.moj.go.jp/?a=1&b=2"}]}]},
    "other": {"type": "folder", "name": "Other", "children": []}}}))
(c / "Preferences").write_text(json.dumps({"profile": {"name": "たろう"}}))
f = u / "AppData/Roaming/Mozilla/Firefox/Profiles/abc.default-release"
f.mkdir(parents=True)
con = sqlite3.connect(f / "places.sqlite")
con.executescript("""
create table moz_places(id integer primary key, url text, title text);
create table moz_bookmarks(id integer primary key, type int, fk int, parent int, position int, title text, guid text);
insert into moz_places values(1,'https://ubuntu.com/','Ubuntu'),(2,'place:sort=8','recent');
insert into moz_bookmarks values(1,2,null,0,0,'','root________'),(2,2,null,1,0,'menu','menu________'),
(3,2,null,1,1,'toolbar','toolbar_____'),(10,1,1,3,0,'Ubuntu公式','x1'),(11,1,2,3,1,'最近','x2');
""")
con.commit()
con.close()
for d in ["Program Files/Microsoft Office", "Program Files (x86)/Microsoft/Edge", "Program Files/VideoLAN/VLC",
          "Program Files/7-Zip", "Program Files (x86)/Steam", "ProgramData/Microsoft/Windows/Start Menu/Programs"]:
    (R / d).mkdir(parents=True)
for n in ["Word", "LINE", "カシミール3D"]:
    (R / f"ProgramData/Microsoft/Windows/Start Menu/Programs/{n}.lnk").write_text("x")
print("作成:", R)
