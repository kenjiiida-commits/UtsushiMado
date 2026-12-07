"""窓シリーズ（飯田顕治の自作Ubuntuソフト）との連携。"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

GITHUB = "https://github.com/kenjiiida-commits/"


@dataclass
class Mado:
    name: str       # 表示名
    repo: str       # GitHub のリポジトリ名
    when: str       # どんなときに使うか（引越しのあと）
    after: bool = True  # 「引越しのあとに」タブに出すか

    @property
    def url(self) -> str:
        return GITHUB + self.repo

    @property
    def releases(self) -> str:
        return self.url + "/releases/latest"

    @property
    def cmd(self) -> str:
        return self.repo.lower()


SERIES = {
    "mojimado": Mado("もじ窓", "MojiMado", "日本語入力（半角/全角キー）がWindowsと同じように使えないとき"),
    "tsunagimado": Mado("つなぎ窓", "TsunagiMado", "Wi-Fi がつながらない・遅いとき"),
    "mitsukemado": Mado("みつけ窓", "MitsukeMado", "「〇〇したい」からソフトを探して入れたいとき"),
    "iremado": Mado("いれ窓", "IreMado", "ダウンロードした .deb ファイルをかんたんに入れたいとき"),
    "tazunemado": Mado("たずね窓", "TazuneMado", "困ったことを日本語でAIに相談したいとき"),
    "yomigaeri": Mado("よみがえり窓", "YomigaeriMado", "入れたソフトを記録して、再インストールに備えたいとき"),
    "uchimado": Mado("うち窓", "UchiMado", "Ubuntuでタイピングに慣れたいとき"),
    "kumimado": Mado("くみ窓", "KumiMado", "パソコンの部品（CPU・メモリ）を確かめたいとき"),
    # ソフトの代わりとして案内するもの
    "kiwami": Mado("極み窓", "Kiwami", "", False),
    "topomiru": Mado("TOPOMIRU", "TOPOMIRU", "", False),
    "soramado": Mado("そらみ窓", "Soramado", "", False),
    "nagamemado": Mado("ながめ窓", "NagameMado", "", False),
    "tsumugimado": Mado("つむぎ窓", "TsumugiMado", "", False),
    "ultracopy": Mado("UltraCopy for Ubuntu", "UltraCopy", "", False),
    "arcadetana": Mado("アーケード棚", "ArcadeTana", "", False),
    "pyamp": Mado("PYAMP", "PYAMP", "", False),
    "kiriharimado": Mado("きりはり窓", "KirihariMado", "", False),
}


def desktop_file(m: Mado) -> str | None:
    for d in (Path("/usr/share/applications"), Path.home() / ".local/share/applications"):
        f = d / f"{m.cmd}.desktop"
        if f.exists():
            return f.stem
    return None


def is_installed(m: Mado) -> bool:
    return bool(shutil.which(m.cmd) or desktop_file(m))


def launch(m: Mado) -> bool:
    try:
        df = desktop_file(m)
        if df and shutil.which("gtk-launch"):
            subprocess.Popen(["gtk-launch", df])
            return True
        if shutil.which(m.cmd):
            subprocess.Popen([m.cmd])
            return True
    except OSError:
        pass
    return False


# ---------------------------------------------------------------- もじ窓との連携
MOJI_STATUS = Path.home() / ".config" / "mojimado" / "status.json"
MOJI_URL = GITHUB + "MojiMado"


def moji_japanese_ready() -> bool | None:
    """もじ窓が記録した日本語入力の状態。True=使える / False=まだ / None=分からない。
    キーの名前は変えない約束（もじ窓 v0.3 から "schema": 1 が付く。番号が上がったら連絡が来る）。"""
    try:
        data = json.loads(MOJI_STATUS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    v = data.get("japanese_ready") if isinstance(data, dict) else None
    return v if isinstance(v, bool) else None


def open_mojimado(page: str | None = None) -> bool:
    """もじ窓を開く（page="fonts" ならフォントの画面）。入っていなければ False を返す。"""
    exe = shutil.which("mojimado")
    if not exe:
        return False
    try:
        subprocess.Popen([exe, f"--page={page}"] if page else [exe])
        return True
    except OSError:
        return False
