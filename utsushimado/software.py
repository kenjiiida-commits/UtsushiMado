"""Windows に入っていたソフトを調べて、Ubuntu で使える代わりを案内する。"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .mado import SERIES
from .winfind import find_ci



@dataclass
class Alt:
    win: str             # Windows のソフト名（表示用）
    keys: tuple          # 見つけるための名前（小文字）。"=" で始まるものは完全一致
    name: str            # Ubuntu での代わり
    desc: str
    kind: str            # apt / snap / builtin / link / own
    pkg: str = ""        # apt / snap のパッケージ名（apt は空白区切りで複数可）
    classic: bool = False
    url: str = ""
    check: str = ""      # 入っているか調べるコマンド名（なければ pkg で調べる）
    mado: str = ""       # 窓シリーズのキー（kind == "own" のとき）


CATALOG: list[Alt] = [
    Alt("Microsoft Office（Word・Excel・PowerPoint）",
        ("microsoft office", "=winword", "=word", "=excel", "=powerpoint", "microsoft 365", "office16"),
        "LibreOffice", "Word・Excel・PowerPoint のファイルをそのまま開いて編集できます（似たフォントは もじ窓 で）。",
        "apt", "libreoffice libreoffice-l10n-ja", check="libreoffice"),
    Alt("Google Chrome", ("google/chrome", "=google chrome"),
        "Google Chrome（Linux版）", "Linux版があります。Googleのサイトから「.deb」を選んで入れてください。",
        "link", url="https://www.google.com/intl/ja/chrome/", check="google-chrome"),
    Alt("Microsoft Edge", ("microsoft/edge", "=microsoft edge"),
        "Microsoft Edge（Linux版）", "Edge にも Linux版があります。いつもの画面のまま使えます。",
        "link", url="https://www.microsoft.com/ja-jp/edge/download", check="microsoft-edge"),
    Alt("Mozilla Firefox", ("mozilla firefox", "=firefox"),
        "Firefox", "Ubuntu に最初から入っています。", "builtin", check="firefox"),
    Alt("Thunderbird（メール）", ("mozilla thunderbird", "=thunderbird"),
        "Thunderbird", "Windowsと同じメールソフトが使えます。", "snap", "thunderbird", check="thunderbird"),
    Alt("Adobe Acrobat Reader", ("adobe/acrobat", "acrobat reader", "acrobat dc", "=adobe acrobat"),
        "ドキュメントビューアー", "PDF は Ubuntu に最初から入っているソフトで読めます。", "builtin"),
    Alt("VLC media player", ("videolan", "=vlc media player"),
        "VLC", "Windowsと同じ VLC が使えます。", "snap", "vlc", check="vlc"),
    Alt("Windows Media Player / iTunes", ("=itunes", "=windows media player", "windows media player legacy"),
        "Rhythmbox", "音楽を一覧で管理して聞けるソフトです。", "apt", "rhythmbox", check="rhythmbox"),
    Alt("Winamp", ("=winamp",), "PYAMP（自作）", "Winamp 風の自作MP3プレイヤーです。", "own", mado="pyamp"),
    Alt("Adobe Photoshop", ("adobe photoshop", "=photoshop"),
        "GIMP", "写真の加工・レタッチができる定番ソフトです。", "apt", "gimp", check="gimp"),
    Alt("CLIP STUDIO PAINT / SAI", ("clip studio", "celsys", "=paint tool sai", "systemax"),
        "Krita", "イラスト・マンガ向けのお絵かきソフトです。", "apt", "krita", check="krita"),
    Alt("Paint.NET / ペイント", ("paint.net", "=paint", "=ペイント"),
        "Pinta", "ペイントのようにかんたんに使えるお絵かきソフトです。", "apt", "pinta", check="pinta"),
    Alt("Notepad++ / サクラエディタ / TeraPad / 秀丸", ("notepad++", "sakura", "サクラエディタ", "terapad", "hidemaru", "秀丸"),
        "テキストエディター", "Ubuntu に最初から入っているメモ帳です。", "builtin"),
    Alt("Visual Studio Code", ("microsoft vs code", "=visual studio code"),
        "Visual Studio Code", "Windowsと同じ VS Code が使えます。", "snap", "code", classic=True, check="code"),
    Alt("7-Zip / Lhaplus / CubeICE / WinRAR", ("7-zip", "lhaplus", "cubeice", "winrar", "explzh", "lhaz"),
        "7-Zip（7zip）", "zip はダブルクリックで開けます。7z や rar も使えるようにします。", "apt", "7zip", check="7zz"),
    Alt("OBS Studio", ("obs-studio", "=obs studio"),
        "OBS Studio", "配信・録画の定番。Windowsと同じものが使えます。", "apt", "obs-studio", check="obs"),
    Alt("AviUtl / PowerDirector / Filmora", ("aviutl", "powerdirector", "filmora", "cyberlink", "davinci resolve"),
        "Kdenlive", "本格的な動画編集ソフトです。", "apt", "kdenlive", check="kdenlive"),
    Alt("AviUtl / ゆっくりMovieMaker", ("aviutl", "yukkurimoviemaker", "ymm4", "ゆっくりmoviemaker"),
        "きりはり窓（自作）", "カット・テロップ・VOICEVOXの声入れができる自作の動画編集ソフトです。", "own",
        mado="kiriharimado"),
    Alt("フォトのスライドショー / ムービーメーカー", ("=clipchamp", "movie maker", "=フォト"),
        "つむぎ窓（自作）", "写真からスライドショー動画を作る自作ソフトです。", "own", mado="tsumugimado"),
    Alt("Audacity", ("=audacity",), "Audacity", "録音・音声編集ソフト。Windowsと同じものです。",
        "apt", "audacity", check="audacity"),
    Alt("Steam", ("=steam",), "Steam", "Linux 版があります。多くのWindowsゲームも Proton で動きます。",
        "snap", "steam", check="steam"),
    Alt("Discord", ("=discord",), "Discord", "Windowsと同じように使えます。", "snap", "discord", check="discord"),
    Alt("Zoom", ("=zoom", "zoom workplace"), "Zoom", "Linux 版の Zoom が使えます。", "snap", "zoom-client",
        check="zoom-client"),
    Alt("Spotify", ("=spotify",), "Spotify", "Linux 版の Spotify が使えます。", "snap", "spotify", check="spotify"),
    Alt("Slack", ("=slack",), "Slack", "Linux 版の Slack が使えます。", "snap", "slack", check="slack"),
    Alt("LINE", ("=line", "naver/line", "line corporation"),
        "LINE（Chrome拡張機能）", "Linux 版はありませんが、Chrome の拡張機能版の LINE が使えます。",
        "link", url="https://chromewebstore.google.com/search/LINE"),
    Alt("Microsoft Teams", ("=teams", "microsoft teams"), "Teams（ブラウザ版）",
        "ブラウザで使えます。", "link", url="https://teams.microsoft.com/"),
    Alt("OneDrive", ("=onedrive", "microsoft onedrive"), "OneDrive（ブラウザ版）",
        "ブラウザで開いてファイルを出し入れできます。", "link", url="https://onedrive.live.com/"),
    Alt("Dropbox", ("=dropbox",), "Dropbox（Linux版）", "Linux 版があります。", "link",
        url="https://www.dropbox.com/install-linux"),
    Alt("KeePass", ("keepass",), "KeePassXC", "パスワード管理。KeePass のファイルをそのまま開けます。",
        "snap", "keepassxc", check="keepassxc"),
    Alt("HandBrake", ("=handbrake",), "HandBrake", "動画の変換ソフト。Windowsと同じものです。",
        "apt", "handbrake", check="ghb"),
    Alt("Blender", ("blender foundation", "=blender"), "Blender", "3DCGソフト。Windowsと同じものです。",
        "snap", "blender", classic=True, check="blender"),
    Alt("Inkscape / Illustrator", ("=inkscape", "adobe illustrator"), "Inkscape",
        "ベクター画像（ロゴや図）を描くソフトです。", "apt", "inkscape", check="inkscape"),
    Alt("Everything（ファイル検索）", ("=everything", "voidtools"), "FSearch",
        "Everything のように、すばやくファイルを探せます。", "apt", "fsearch", check="fsearch"),
    Alt("qBittorrent", ("=qbittorrent",), "qBittorrent", "Windowsと同じものが使えます。",
        "apt", "qbittorrent", check="qbittorrent"),
    Alt("ATOK / Google日本語入力", ("justsystems", "=atok", "google japanese input", "google日本語入力"),
        "Mozc（日本語入力）", "Google日本語入力と同じしくみの日本語入力です。", "apt", "ibus-mozc", check="ibus-mozc"),
    Alt("Kindle", ("=kindle", "amazon kindle"), "Kindle（ブラウザ版）",
        "ブラウザで本を読めます。", "link", url="https://read.amazon.co.jp/"),
    Alt("Minecraft", ("minecraft launcher", "=minecraft"), "Minecraft（Java版）",
        "Java版は Linux でも遊べます。公式サイトの Linux 用を選んでください。", "link",
        url="https://www.minecraft.net/ja-jp/download"),
    Alt("筆まめ / 筆王 / 筆ぐるめ（年賀状）", ("fudemame", "筆まめ", "筆王", "fudeoh", "筆ぐるめ", "fudegurume"),
        "はがきデザインキット（Web）", "日本郵便の無料サービスで、ブラウザから年賀状を作れます。", "link",
        url="https://yubin-nenga.jp/design_kit/"),
    Alt("FastCopy / TeraCopy", ("fastcopy", "teracopy"), "UltraCopy for Ubuntu（自作）",
        "大量のファイルコピーに強い自作ソフトです。", "own", mado="ultracopy"),
    Alt("CPU-Z / HWiNFO", ("cpuid", "cpu-z", "hwinfo"), "くみ窓（自作）",
        "パソコンの部品情報を表示する自作ソフトです。", "own", mado="kumimado"),
    Alt("極窓", ("極窓", "gokumado"), "極み窓（自作）", "極窓と同じ使い方ができる自作ソフトです。",
        "own", mado="kiwami"),
    Alt("カシミール3D", ("kashmir3d", "カシミール"), "TOPOMIRU（自作）", "カシミール3Dのような自作の地図ソフトです。",
        "own", mado="topomiru"),
    Alt("Mitaka", ("=mitaka",), "そらみ窓（自作）", "Mitaka のような自作の宇宙シミュレーターです。",
        "own", mado="soramado"),
    Alt("IrfanView / MassiGra / フォト", ("irfanview", "massigra", "honeyview", "=フォト"),
        "ながめ窓（自作）", "サムネイル一覧で写真を見られる自作ソフトです。", "own", mado="nagamemado"),
    Alt("MAME", ("=mame", "mameui"), "アーケード棚（自作）", "MAME を日本語で使いやすくする自作ソフトです。",
        "own", mado="arcadetana"),
]


# 窓シリーズの URL と確認用コマンドを入れる
for _a in CATALOG:
    if _a.kind == "own" and _a.mado:
        _m = SERIES[_a.mado]
        _a.url = _m.releases
        _a.check = _m.cmd


def _collect_names(win_root: Path, user_dir: Path | None) -> set[str]:
    names: set[str] = set()

    def add_dir(d: Path | None, depth2: bool = True):
        if not d or not d.is_dir():
            return
        try:
            for e in os.scandir(d):
                if not e.is_dir(follow_symlinks=False):
                    continue
                names.add(e.name.lower())
                if depth2:
                    try:
                        for s in os.scandir(e.path):
                            if s.is_dir(follow_symlinks=False):
                                names.add(s.name.lower())
                                names.add(f"{e.name}/{s.name}".lower())
                    except OSError:
                        pass
        except OSError:
            pass

    def add_lnk(d: Path | None):
        if not d or not d.is_dir():
            return
        for dirpath, _dirs, files in os.walk(d):
            names.add(Path(dirpath).name.lower())
            for f in files:
                if f.lower().endswith((".lnk", ".url")):
                    names.add(f.rsplit(".", 1)[0].lower())

    add_dir(find_ci(win_root, "Program Files"))
    add_dir(find_ci(win_root, "Program Files (x86)"))
    add_lnk(find_ci(win_root, "ProgramData", "Microsoft", "Windows", "Start Menu", "Programs"))
    if user_dir:
        add_dir(find_ci(user_dir, "AppData", "Local", "Programs"))
        add_dir(find_ci(user_dir, "AppData", "Local"), depth2=False)
        add_lnk(find_ci(user_dir, "AppData", "Roaming", "Microsoft", "Windows", "Start Menu", "Programs"))
        add_lnk(find_ci(user_dir, "Desktop"))
    names.discard("")
    return names


def _match(alt: Alt, names: set[str]) -> bool:
    for k in alt.keys:
        if k.startswith("="):
            if k[1:] in names:
                return True
        elif any(k in n for n in names):
            return True
    return False


def has_program_info(win_root: Path, user_dir: Path | None) -> bool:
    """ソフトを調べられる情報（Program Files など）があるか。USB のコピーにはないことが多い。"""
    if find_ci(win_root, "Program Files") or find_ci(win_root, "Program Files (x86)"):
        return True
    return bool(user_dir and find_ci(user_dir, "AppData", "Local", "Programs"))


def all_alts() -> list[Alt]:
    seen, out = set(), []
    for a in CATALOG:
        if a.name not in seen:
            out.append(a)
            seen.add(a.name)
    return out


def detect(win_root: Path, user_dir: Path | None) -> list[Alt]:
    names = _collect_names(win_root, user_dir)
    seen = set()
    out = []
    for a in CATALOG:
        if a.name in seen:
            continue
        if _match(a, names):
            out.append(a)
            seen.add(a.name)
    return out


def is_installed(alt: Alt) -> bool:
    if alt.kind == "builtin":
        return True
    if alt.kind == "snap" and alt.pkg:
        try:
            if subprocess.run(["snap", "list", alt.pkg], capture_output=True, timeout=10).returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    if alt.kind == "apt" and alt.pkg:
        first = alt.pkg.split()[0]
        try:
            r = subprocess.run(["dpkg-query", "-W", "-f=${Status}", first],
                               capture_output=True, text=True, timeout=10)
            if "install ok installed" in r.stdout:
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    if alt.check and shutil.which(alt.check):
        return True
    return False


def install_command(alt: Alt) -> list[str] | None:
    if alt.kind == "apt":
        pkgs = " ".join(alt.pkg.split())
        script = ("export DEBIAN_FRONTEND=noninteractive; apt-get update -q; "
                  f"apt-get install -y {pkgs}")
        return ["pkexec", "/bin/sh", "-c", script]
    if alt.kind == "snap":
        cmd = ["pkexec", "snap", "install", alt.pkg]
        if alt.classic:
            cmd.append("--classic")
        return cmd
    return None
