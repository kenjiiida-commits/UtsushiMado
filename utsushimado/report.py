"""引越し完了レポート：何をどれだけ移したかを記録し、チェック表にする。"""

from __future__ import annotations

import html
import json
import time
from pathlib import Path

from . import __version__

DEFAULT_PATH = Path.home() / ".local/share/utsushimado/report.json"


class Report:
    def __init__(self, path: Path = DEFAULT_PATH):
        self.path = path
        self.data: dict = {}
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    def _now(self) -> str:
        return time.strftime("%Y-%m-%d %H:%M")

    # ---- 記録する
    def set_source(self, title: str, user: str) -> None:
        self.data["source"] = {"title": title, "user": user}
        self.save()

    def add_files(self, labels: list[str], copied: int, skipped: int, failed: int, cancelled: bool) -> None:
        f = self.data.setdefault("files", {"copied": 0, "skipped": 0, "failed": 0, "folders": []})
        f["copied"] += copied
        f["skipped"] += skipped
        f["failed"] = failed
        f["folders"] = sorted(set(f["folders"]) | set(labels))
        f["finished"] = not cancelled
        f["when"] = self._now()
        self.save()

    def add_bookmarks(self, count: int, path: str) -> None:
        self.data["bookmarks"] = {"count": count, "path": path, "when": self._now()}
        self.save()

    def add_wallpaper(self, applied: bool, path: str) -> None:
        self.data["wallpaper"] = {"applied": applied, "path": path, "when": self._now()}
        self.save()

    def add_mail(self, what: str) -> None:
        lst = self.data.setdefault("mail", [])
        if what not in lst:
            lst.append(what)
        self.save()

    def add_zip(self) -> None:
        self.data["zip"] = self.data.get("zip", 0) + 1
        self.save()

    def add_software(self, name: str) -> None:
        lst = self.data.setdefault("software", [])
        if name not in lst:
            lst.append(name)
        self.save()

    def check(self, key: str, value: bool) -> None:
        self.data.setdefault("checks", {})[key] = value
        self.save()

    def reset(self) -> None:
        self.data = {}
        self.save()

    # ---- チェック表
    def items(self, moji_ready: bool | None = None) -> list[tuple[str, bool, str, str]]:
        """(key, できたか, 見出し, くわしく) の一覧。key が "c:" で始まるものは手でチェックするもの。"""
        d = self.data
        checks = d.get("checks", {})
        out = []
        f = d.get("files")
        if f:
            detail = (f"{f['copied']:,} 個コピー（コピー済みで飛ばした {f['skipped']:,} 個）"
                      f"：{'・'.join(f['folders'])}")
            if f.get("failed"):
                detail += f"　⚠ コピーできなかったもの {f['failed']} 個"
            out.append(("files", bool(f.get("finished")), "ファイルを移す", detail))
        else:
            out.append(("files", False, "ファイルを移す", "「ファイル」タブでコピーしてください"))
        b = d.get("bookmarks")
        out.append(("bookmarks", bool(b), "ブックマークを書き出す",
                    f"{b['count']:,} 件 → {b['path']}" if b else "「ブックマーク」タブで書き出してください"))
        out.append(("c:import", bool(checks.get("c:import")), "ブックマークをブラウザに取り込む",
                    "書き出したファイルを Firefox や Chrome で「インポート」したらチェック"))
        m = d.get("mail")
        if m:
            out.append(("mail", True, "メールを移す", "移したもの：" + "、".join(m)))
        else:
            out.append(("c:mail", bool(checks.get("c:mail")), "メールを確かめる",
                        "「メール」タブで移すか、Gmail など Web メールならブラウザで開けたらチェック"))
        w = d.get("wallpaper")
        out.append(("wallpaper", bool(w), "壁紙を移す",
                    ("Ubuntuの壁紙にしました" if w.get("applied") else "コピーしました") + f"：{w['path']}"
                    if w else "「壁紙」タブで移せます"))
        sw = d.get("software", [])
        out.append(("software", bool(sw), "代わりのソフトを入れる",
                    "入れたソフト：" + "、".join(sw) if sw else "「ソフトの代わり」タブで入れられます"))
        if moji_ready is True:
            out.append(("japanese", True, "日本語入力を確かめる", "もじ窓で確かめ済み：日本語入力が使えます"))
        elif moji_ready is False:
            out.append(("japanese", False, "日本語入力を確かめる",
                        "もじ窓によると、日本語入力がまだ使えない状態です"))
        else:
            out.append(("c:japanese", bool(checks.get("c:japanese")), "日本語入力を確かめる",
                        "半角/全角キーで日本語が打てたらチェック（うまくいかないときは もじ窓）"))
        out.append(("c:wifi", bool(checks.get("c:wifi")), "Wi-Fi・プリンターを確かめる",
                    "ネットにつながり、使う機器が動いたらチェック（Wi-Fi は つなぎ窓）"))
        out.append(("c:keep", bool(checks.get("c:keep")), "しばらく Windows を消さずに残しておく",
                    "移し忘れがないか、1か月ほど使ってから考えましょう"))
        return out

    def progress(self, moji_ready: bool | None = None) -> tuple[int, int]:
        its = self.items(moji_ready)
        return sum(1 for i in its if i[1]), len(its)

    def to_html(self, moji_ready: bool | None = None) -> str:
        done, total = self.progress(moji_ready)
        src = self.data.get("source", {})
        rows = []
        for _k, ok, title, detail in self.items(moji_ready):
            rows.append(f"<tr><td class='m'>{'✅' if ok else '⬜'}</td><td><b>{html.escape(title)}</b>"
                        f"<br><span>{html.escape(detail)}</span></td></tr>")
        src_line = (f"移し元：{html.escape(src.get('title', ''))}／ユーザー {html.escape(src.get('user', ''))}"
                    if src else "")
        return f"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<title>引越し完了レポート（うつし窓）</title>
<style>body{{font-family:sans-serif;max-width:760px;margin:2em auto;color:#222}}
h1{{color:#3b7dd8}} table{{border-collapse:collapse;width:100%}}
td{{border-bottom:1px solid #ddd;padding:10px;vertical-align:top}} td.m{{font-size:1.5em;width:2em}}
span{{color:#666;font-size:.9em}} .bar{{background:#eee;border-radius:8px;height:16px}}
.bar div{{background:#e95420;height:16px;border-radius:8px;width:{int(done * 100 / max(total, 1))}%}}</style>
</head><body><h1>WindowsからUbuntuへ 引越し完了レポート</h1>
<p>{src_line}<br>作成：{self._now()}（うつし窓 {__version__}）</p>
<p>できたこと {done} / {total}</p><div class="bar"><div></div></div>
<table>{''.join(rows)}</table>
<p>うつし窓：https://github.com/kenjiiida-commits/UtsushiMado</p></body></html>
"""
