# うつし窓（UtsushiMado）

**WindowsからUbuntuへ、まとめてお引越し。**

Windows 10 のサポートが終わって Ubuntu に乗り換えた人のためのソフトです。
同じパソコンに残っている Windows（デュアルブート）を見つけて、**読むだけ**で開き、
大事なものを Ubuntu へ移します。Windows 側のファイルは変えません。

## できること（v0.1.0）

| タブ | 内容 |
|---|---|
| 📁 ファイル | ドキュメント・ピクチャ・ミュージック・ビデオ・デスクトップ・ダウンロードを、Ubuntu の同じ役割のフォルダへコピー。OneDrive の中のフォルダも探します。途中でやめても続きからコピーできます |
| 🔖 ブックマーク | Chrome・Edge・Firefox（Brave・Vivaldi も）のブックマークを 1 つの HTML にまとめて書き出し。どのブラウザでも取り込めます |
| 🖼 壁紙 | Windows で使っていた壁紙をそのまま Ubuntu の壁紙に |
| 🧰 ソフトの代わり | Windows に入っていたソフトを調べ、Ubuntu で使える代わりを案内。ボタン 1 つでインストール |

## インストール

[Releases](https://github.com/kenjiiida-commits/UtsushiMado/releases) から `utsushimado_0.1.1_all.deb` をダウンロードして、ダブルクリックで入れてください。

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
