# うつし窓（UtsushiMado）

**WindowsからUbuntuへ、まとめてお引越し。**

Windows 10 のサポートが終わって Ubuntu に乗り換えた人のためのソフトです。
同じパソコンに残っている Windows（デュアルブート）や、USBメモリ・外付けディスクに
Windowsでコピーしておいた自分のフォルダを見つけて、**読むだけ**で開き、大事なものを Ubuntu へ移します。
元のファイルは変えません。

## できること（v0.3.2）

| タブ | 内容 |
|---|---|
| 📁 ファイル | ドキュメント・ピクチャ・ミュージック・ビデオ・デスクトップ・ダウンロードを、Ubuntu の同じ役割のフォルダへコピー。OneDrive の中のフォルダも探します。途中でやめても続きからコピーできます |
| 📝 Windowsでの準備 | 引越しの前に Windows でやっておくこと（OneDrive・高速スタートアップ・USBへのコピーなど）。保存して Windows で開けます |
| 🔖 ブックマーク | Chrome・Edge・Firefox（Brave・Vivaldi も）のブックマークを 1 つの HTML にまとめて書き出し。どのブラウザでも取り込めます |
| ✉ メール | Windows の Thunderbird をメール・アドレス帳ごと Ubuntu へ。Outlook の .pst は変換して Thunderbird に入れます |
| 🖼 壁紙 | Windows で使っていた壁紙をそのまま Ubuntu の壁紙に |
| 🧰 ソフトの代わり | Windows に入っていたソフトを調べ、Ubuntu で使える代わりを案内。ボタン 1 つでインストール |
| 🗜 ZIP解凍 | Windows で作った ZIP を、日本語のファイル名を文字化けさせずに解凍（パスワード付きも可）。ZIP を右クリック →「別のアプリで開く」→「うつし窓で解凍」でも使えます |
| 🔁 ちがい早わかり | 「スタートメニューは？」「タスクマネージャーは？」など、使い始めの日に困ることを一覧で |
| 🪟 引越しのあとに | 日本語入力・Wi-Fi・ソフト探しなど、引越し後に役立つ「窓シリーズ」を案内 |
| ✅ レポート | 何をどれだけ移したか、残りのやることをチェック表に。HTML で保存できます |

### もじ窓との連携

- Windowsに似たフォント（BIZ UD・IPAex・Liberation・Carlito など）は、文字の係の [もじ窓](https://github.com/kenjiiida-commits/MojiMado) で入れられます。「もじ窓でフォントを整える」ボタンから開けます。
- もじ窓が記録した日本語入力の状態（`~/.config/mojimado/status.json`）を読み、まだ使えないときは「もじ窓で日本語入力を設定する」ボタン（`mojimado --page=input`）を出します。

### USBメモリで移すには

Windowsで `C:\Users\（自分の名前）` フォルダ（または ドキュメント・ピクチャ などのフォルダ）を
USBメモリにコピーし、Ubuntuにつないで「Windows・USBを探す」を押してください。

## インストール

[Releases](https://github.com/kenjiiida-commits/UtsushiMado/releases) から `utsushimado_0.3.2_all.deb` をダウンロードして、ダブルクリックで入れてください。

対応：Ubuntu 24.04 以降

## お試しモード

Windowsがないパソコンでも、「お試しモード」ボタンを押すだけで全部の機能を試せます。
コピーしたものはホームの「うつし窓のお試し」フォルダに入るだけで、壁紙やソフトは変えません。

## うまくいかないとき

- **「高速スタートアップ」で開けない**：Windows を起動 → コントロールパネル → 電源オプション →「電源ボタンの動作を選択する」→「高速スタートアップを有効にする」のチェックを外して、Windows をシャットダウンしてから試してください。
- **BitLocker（デバイスの暗号化）で読めない**：Windows の「設定 → プライバシーとセキュリティ → デバイスの暗号化」をオフにしてください。
- **OneDrive のファイルがコピーできない**：「オンラインのみ」のファイルはパソコンに中身がありません。Windows で「このデバイス上に常に保持する」にしてから試してください。

## 自分で動かす（開発者向け）

```sh
sudo apt install python3-pyside6.qtwidgets
python3 -m utsushimado
# テスト用のニセWindowsで試す
python3 tests/make_fake_windows.py /tmp/fakewin
python3 -m utsushimado --root /tmp/fakewin
# DEB を作る
sh packaging/build_deb.sh
```

## ライセンス

MIT License © 2026 飯田顕治
