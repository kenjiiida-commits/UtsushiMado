"""Windows側の準備ガイド：引越しの前に Windows でやっておくこと。"""

from __future__ import annotations

import html

from . import __version__

# (見出し, [(項目, くわしく)], だれ向け)
SECTIONS = [
    ("みんなやること", [
        ("大事なファイルの場所を確かめる",
         "ドキュメント・ピクチャ・デスクトップ以外（Cドライブの直下や別のドライブ）に置いているファイルがないか見ておきます。"),
        ("OneDrive のファイルをパソコンに保存する",
         "OneDrive のフォルダを右クリック →「このデバイス上に常に保持する」。雲のマークのファイルは中身がパソコンにありません。"),
        ("パスワードを確かめる",
         "ブラウザに保存したパスワードは、Googleアカウント（Chrome）や Firefox アカウントで同期すると Ubuntu でも使えます。"
         "Wi-Fi のパスワードも控えておきましょう。"),
        ("メールのことを確かめる",
         "Gmail などのWebメールはそのまま使えます。Thunderbird や Outlook でメールをパソコンに保存している人は、"
         "うつし窓の「メール」で移せます。"),
        ("使っているソフトとプリンターをメモする",
         "ソフトの名前・シリアル番号、プリンターの型番を控えておくと、Ubuntu で代わりを探すときに役立ちます。"),
    ], ""),
    ("USBメモリ・外付けディスクで移す人", [
        ("隠しフォルダを表示する",
         "エクスプローラーの「表示」→「表示」→「隠しファイル」をオンにします（ブックマーク・メール・壁紙は隠しフォルダ AppData に入っています）。"),
        ("自分のフォルダを丸ごとコピーする",
         "エクスプローラーのアドレス欄に %USERPROFILE% と入れて Enter。開いたフォルダ（自分の名前）を、上の階層に戻って USB へコピーします。"
         "大きすぎるときは、ドキュメント・ピクチャ・デスクトップ と AppData だけでもかまいません。"),
        ("USBは exFAT か NTFS で",
         "4GB を超える動画などは FAT32 の USB には入りません。USB の形式は、右クリック →「プロパティ」で確かめられます。"),
    ], ""),
    ("同じパソコンにUbuntuを入れた人（デュアルブート）", [
        ("高速スタートアップを切る",
         "コントロールパネル → 電源オプション →「電源ボタンの動作を選択する」→「現在利用可能ではない設定を変更します」→"
         "「高速スタートアップを有効にする」のチェックを外して保存。これをしないと Ubuntu から Windows のドライブが開けません。"),
        ("BitLocker（デバイスの暗号化）を確かめる",
         "設定 → プライバシーとセキュリティ →「デバイスの暗号化」がオンならオフにします（回復キーを控えてから）。"),
        ("最後は「シャットダウン」で終わる",
         "再起動や休止状態ではなく、スタート → 電源 →「シャットダウン」で終わってから Ubuntu を起動します。"),
    ], ""),
]


def to_html(printable: bool = False) -> str:
    parts = []
    for title, items, _ in SECTIONS:
        lis = "".join(
            f"<li><b>☐ {html.escape(a)}</b><br><span class='d'>{html.escape(b)}</span></li>" for a, b in items)
        parts.append(f"<h2>{html.escape(title)}</h2><ul>{lis}</ul>")
    style = ("body{font-family:sans-serif;max-width:760px;margin:1.5em auto;color:#222;line-height:1.5}"
             "h1{color:#3b7dd8;font-size:1.5em} h2{border-left:6px solid #e95420;padding-left:8px;font-size:1.15em}"
             "ul{list-style:none;padding-left:0} li{margin:0 0 12px} .d{color:#555;font-size:.95em}")
    head = ("<h1>Windowsでやっておくこと（引越しの前に）</h1>"
            "<p>うつし窓で Ubuntu へ移す前に、Windows で確かめておくと安心なことです。</p>") if printable else ""
    foot = (f"<p style='color:#888'>うつし窓 {__version__} ／ https://github.com/kenjiiida-commits/UtsushiMado</p>"
            if printable else "")
    return (f"<!DOCTYPE html><html lang='ja'><head><meta charset='utf-8'><title>Windowsでやっておくこと</title>"
            f"<style>{style}</style></head><body>{head}{''.join(parts)}{foot}</body></html>")
