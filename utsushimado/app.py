"""うつし窓のメイン画面。"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGroupBox, QHBoxLayout,
    QLabel, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QRadioButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from . import APP_NAME, __version__
from . import browsers, demo, files, software, wallpaper, winfind


class Worker(QThread):
    """重い処理を裏で動かす。fn(progress, cancel) を呼ぶ。"""
    progress = Signal(object, object, str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn
        self._cancel = threading.Event()

    def cancel(self):
        self._cancel.set()

    def run(self):
        try:
            res = self._fn(lambda a, b, c="": self.progress.emit(a, b, c), self._cancel.is_set)
            self.finished_ok.emit(res)
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))


def big_button(text: str, primary: bool = False) -> QPushButton:
    b = QPushButton(text)
    b.setMinimumHeight(40)
    if primary:
        b.setStyleSheet("QPushButton{background:#3b7dd8;color:white;border-radius:6px;"
                        "padding:6px 18px;font-weight:bold}"
                        "QPushButton:disabled{background:#9db8de}")
    return b


def note(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setWordWrap(True)
    lb.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lb


class MainWindow(QMainWindow):
    def __init__(self, test_root: str | None = None):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {__version__} — WindowsからUbuntuへお引越し")
        self.resize(880, 680)
        self.installs: list[winfind.WindowsInstall] = []
        self.workers: list[Worker] = []
        self.copy_worker: Worker | None = None
        self.jobs: list[files.CopyJob] = []
        self.found_browsers: list[browsers.BrowserFound] = []
        self.wall_current: Path | None = None
        self.wall_imported: Path | None = None
        self.proc: QProcess | None = None
        self.demo_base: Path | None = None  # お試しモード中のコピー先

        central = QWidget()
        self.setCentralWidget(central)
        lay = QVBoxLayout(central)

        title = QLabel(f"<b>{APP_NAME}</b>　WindowsのファイルやブックマークをUbuntuへまとめてお引越し")
        f = title.font()
        f.setPointSize(f.pointSize() + 3)
        title.setFont(f)
        lay.addWidget(title)

        # --- 1. Windowsを探す
        box = QGroupBox("1. 同じパソコンのWindowsを探す")
        bl = QVBoxLayout(box)
        row = QHBoxLayout()
        self.btn_find = big_button("Windowsを探す", primary=True)
        self.btn_find.clicked.connect(self.find_windows)
        self.btn_folder = QPushButton("自分でフォルダを選ぶ…")
        self.btn_folder.clicked.connect(self.choose_folder)
        self.btn_demo = big_button("お試しモード（Windowsがなくても試せる）")
        self.btn_demo.clicked.connect(self.start_demo)
        row.addWidget(self.btn_find)
        row.addWidget(self.btn_demo)
        row.addWidget(self.btn_folder)
        row.addStretch()
        bl.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("移すWindowsとユーザー："))
        self.cmb = QComboBox()
        self.cmb.setMinimumWidth(420)
        self.cmb.currentIndexChanged.connect(self.on_select)
        row2.addWidget(self.cmb, 1)
        bl.addLayout(row2)
        self.lbl_find = note("Windowsのドライブは「読むだけ」で開きます。Windows側のファイルを消したり変えたりはしません。")
        bl.addWidget(self.lbl_find)
        lay.addWidget(box)

        # お試しモードのお知らせ
        self.demo_bar = QFrame()
        self.demo_bar.setObjectName("demoBar")
        self.demo_bar.setStyleSheet("#demoBar{background:#fff4d6;border:1px solid #e8c15a;border-radius:6px}")
        dl = QHBoxLayout(self.demo_bar)
        self.lbl_demo = QLabel()
        self.lbl_demo.setWordWrap(True)
        dl.addWidget(self.lbl_demo, 1)
        b = QPushButton("お試しフォルダを開く")
        b.clicked.connect(self._open_demo_dir)
        dl.addWidget(b)
        self.demo_bar.hide()
        lay.addWidget(self.demo_bar)

        # --- 2. タブ
        self.tabs = QTabWidget()
        self.tabs.addTab(self._tab_files(), "📁 ファイル")
        self.tabs.addTab(self._tab_browser(), "🔖 ブックマーク")
        self.tabs.addTab(self._tab_wall(), "🖼 壁紙")
        self.tabs.addTab(self._tab_soft(), "🧰 ソフトの代わり")
        self.tabs.setEnabled(False)
        lay.addWidget(self.tabs, 1)

        if test_root:
            inst = winfind.from_folder(test_root)
            if inst:
                self._set_installs([inst], [])

    # ================= 1. 検出 =================
    def start_demo(self):
        try:
            root = demo.make_fake_windows()
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"お試しの準備ができませんでした：{e}")
            return
        inst = winfind.from_folder(str(root))
        if not inst:
            return
        inst.label = "お試し用のニセWindows"
        self.demo_base = demo.DEMO_OUT
        self.lbl_demo.setText(
            "🧪 <b>お試しモード中</b>：本物のWindowsの代わりに、ニセのWindowsを使っています。"
            f"コピーしたものは全部ホームの「{demo.DEMO_OUT.name}」フォルダに入ります。"
            "今の壁紙は変えず、ソフトのインストールもしません。終わったらそのフォルダを消すだけで元通りです。")
        self.demo_bar.show()
        self._set_installs([inst], [])

    def _leave_demo(self):
        self.demo_base = None
        self.demo_bar.hide()

    def _open_demo_dir(self):
        demo.DEMO_OUT.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(demo.DEMO_OUT)))

    def find_windows(self):
        self._leave_demo()
        self.btn_find.setEnabled(False)
        self.lbl_find.setText("探しています…（パスワードを聞かれたら、Ubuntuのログインパスワードを入れてください）")
        w = Worker(lambda p, c: winfind.scan())
        w.finished_ok.connect(lambda r: self._set_installs(r.installs, r.problems))
        w.failed.connect(lambda m: self.lbl_find.setText("探せませんでした：" + m))
        w.finished.connect(lambda: self.btn_find.setEnabled(True))
        self._start(w)

    def choose_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Windowsのドライブ（Users と Windows があるフォルダ）を選んでください")
        if not d:
            return
        inst = winfind.from_folder(d)
        if inst:
            self._leave_demo()
        if not inst:
            QMessageBox.information(self, APP_NAME, "そのフォルダは Windows のドライブではないようです。\n"
                                    "「Users」と「Windows」フォルダが入っている場所を選んでください。")
            return
        self._set_installs([i for i in self.installs if i.label != "お試し用のニセWindows"] + [inst], [])

    def _set_installs(self, installs, problems):
        for old in self.installs:
            if old.mounted_by_us and old not in installs:
                winfind.unmount(old.device)
        self.installs = installs
        self.cmb.blockSignals(True)
        self.cmb.clear()
        for i, inst in enumerate(installs):
            for u in inst.users:
                self.cmb.addItem(f"{inst.title()} ／ ユーザー：{u}", (i, u))
        self.cmb.blockSignals(False)
        msg = []
        if self.cmb.count():
            msg.append(f"✅ Windowsが見つかりました（ユーザー {self.cmb.count()} 人）。移したい人を選んで、下のタブから進めてください。")
        else:
            msg.append("Windowsが見つかりませんでした。")
        msg += ["⚠ " + p for p in problems]
        self.lbl_find.setText("\n".join(msg))
        self.tabs.setEnabled(self.cmb.count() > 0)
        if self.cmb.count():
            self.on_select()

    def current(self):
        data = self.cmb.currentData()
        if not data:
            return None, None
        i, u = data
        inst = self.installs[i]
        return inst, inst.user_dir(u)

    def on_select(self, *_):
        inst, udir = self.current()
        if not inst:
            return
        self.files_measure()
        self.browser_scan()
        self.wall_scan()
        self.soft_scan()

    # ================= ファイル =================
    def _tab_files(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(note("Windowsのフォルダを、Ubuntuの同じ役割のフォルダへコピーします。"
                         "OneDriveに入っているドキュメントや写真も一緒に探します。"))
        self.chk_cat: dict[str, QCheckBox] = {}
        grid = QVBoxLayout()
        for key, label, *_ in files.CATEGORIES:
            cb = QCheckBox(label)
            cb.setChecked(key != "downloads")
            cb.toggled.connect(self._files_summary)
            self.chk_cat[key] = cb
            grid.addWidget(cb)
        l.addLayout(grid)
        self.rb_same = QRadioButton("Ubuntuの同じ名前のフォルダにそのまま入れる（おすすめ）")
        self.rb_sub = QRadioButton("各フォルダの中の「Windowsから」フォルダにまとめて入れる")
        self.rb_same.setChecked(True)
        self.rb_same.toggled.connect(lambda *_: self.files_measure())
        l.addWidget(self.rb_same)
        l.addWidget(self.rb_sub)
        self.lbl_files = note("")
        l.addWidget(self.lbl_files)
        row = QHBoxLayout()
        self.btn_copy = big_button("コピーを始める", primary=True)
        self.btn_copy.clicked.connect(self.files_copy)
        self.btn_cancel = QPushButton("やめる")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(lambda: self.copy_worker and self.copy_worker.cancel())
        row.addWidget(self.btn_copy)
        row.addWidget(self.btn_cancel)
        row.addStretch()
        l.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        l.addWidget(self.bar)
        self.lbl_now = QLabel("")
        l.addWidget(self.lbl_now)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(120)
        l.addWidget(self.log)
        l.addStretch()
        return w

    def files_measure(self):
        inst, udir = self.current()
        if not udir:
            return
        self.jobs = files.build_jobs(udir, [k for k, *_ in files.CATEGORIES], self.rb_sub.isChecked(),
                                     self.demo_base)
        self.btn_copy.setEnabled(False)
        self.lbl_files.setText("ファイルの数と大きさを調べています…")
        jobs = self.jobs
        w = Worker(lambda p, c: files.measure(jobs, c) or jobs)
        w.finished_ok.connect(lambda j: self._files_summary() if j is self.jobs else None)
        self._start(w)

    def _files_summary(self, *_):
        sel = [j for j in self.jobs if self.chk_cat[j.key].isChecked()]
        for j in self.jobs:
            cb = self.chk_cat[j.key]
            label = next(lb for k, lb, *_ in files.CATEGORIES if k == j.key)
            if not j.sources:
                cb.setText(f"{label}　— 見つかりません")
            else:
                cb.setText(f"{label}　{j.files:,} 個・{files.human(j.bytes)}　→ {j.dest}")
        total = sum(j.bytes for j in sel)
        free = files.free_space(Path.home())
        txt = f"選んだ合計：{sum(j.files for j in sel):,} 個・{files.human(total)}　／　Ubuntuの空き：{files.human(free)}"
        if total > free * 0.95:
            txt += "\n⚠ 空きが足りません。選ぶフォルダを減らしてください。"
            self.btn_copy.setEnabled(False)
        else:
            self.btn_copy.setEnabled(total > 0 and self.copy_worker is None)
        self.lbl_files.setText(txt)

    def files_copy(self):
        sel = [j for j in self.jobs if self.chk_cat[j.key].isChecked() and j.files]
        if not sel:
            return
        self.btn_copy.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.log.appendPlainText("コピーを始めました。")
        w = Worker(lambda p, c: files.run_copy(sel, p, c))
        w.progress.connect(self._copy_progress)
        w.finished_ok.connect(self._copy_done)
        w.failed.connect(lambda m: self.log.appendPlainText("エラー：" + m))
        w.finished.connect(self._copy_end)
        self.copy_worker = w
        self._start(w)

    def _copy_progress(self, done, total, name):
        self.bar.setValue(int(done * 1000 / max(total, 1)))
        self.lbl_now.setText(f"{files.human(done)} / {files.human(total)}　{name}")

    def _copy_done(self, rep: files.CopyReport):
        if rep.cancelled:
            self.log.appendPlainText("途中でやめました。もう一度「コピーを始める」を押すと、続きからコピーします。")
        else:
            self.bar.setValue(1000)
            self.log.appendPlainText("✅ コピーが終わりました。")
        self.log.appendPlainText(f"コピーした：{rep.copied} 個　コピー済みで飛ばした：{rep.skipped} 個　"
                                 f"同じ名前があったので名前を変えた：{rep.renamed} 個")
        if rep.failed:
            self.log.appendPlainText(f"⚠ コピーできなかった：{len(rep.failed)} 個"
                                     "（OneDriveの「オンラインのみ」のファイルは、Windowsで一度ダウンロードしておく必要があります）")
            for f in rep.failed[:30]:
                self.log.appendPlainText("　・" + f)

    def _copy_end(self):
        self.copy_worker = None
        self.btn_cancel.setEnabled(False)
        self._files_summary()

    # ================= ブックマーク =================
    def _tab_browser(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(note("WindowsのChrome・Edge・Firefoxのブックマークを1つのファイルにまとめます。"
                         "そのファイルをUbuntuのブラウザで「インポート」すると、ブックマークが戻ります。"))
        self.lbl_br = note("")
        l.addWidget(self.lbl_br)
        self.br_checks: list[QCheckBox] = []
        self.br_box = QVBoxLayout()
        l.addLayout(self.br_box)
        row = QHBoxLayout()
        self.btn_br = big_button("ブックマークを書き出す", primary=True)
        self.btn_br.clicked.connect(self.browser_export)
        self.btn_fx = QPushButton("Firefoxを開く")
        self.btn_fx.clicked.connect(lambda: QProcess.startDetached("firefox", []))
        self.btn_brdir = QPushButton("保存したフォルダを開く")
        self.btn_brdir.clicked.connect(self._open_br_dir)
        for b in (self.btn_br, self.btn_fx, self.btn_brdir):
            row.addWidget(b)
        row.addStretch()
        l.addLayout(row)
        self.lbl_brdone = note("")
        l.addWidget(self.lbl_brdone)
        how = QLabel(
            "<b>取り込み方</b><br>"
            "・<b>Firefox</b>：Ctrl+Shift+O でブックマーク管理を開く → 「インポートとバックアップ」"
            " → 「HTML からインポート」 → 書き出したファイルを選ぶ<br>"
            "・<b>Chrome / Edge</b>：Ctrl+Shift+O → 右上の「︙」 → 「ブックマークをインポート」 → ファイルを選ぶ")
        how.setWordWrap(True)
        l.addWidget(how)
        l.addStretch()
        return w

    def _br_dest(self) -> Path:
        if self.demo_base:
            return self.demo_base / "Windowsのブックマーク.html"
        return files.xdg_dir("DOCUMENTS") / "Windowsから（うつし窓）" / "Windowsのブックマーク.html"

    def _open_br_dir(self):
        d = self._br_dest().parent
        d.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def browser_scan(self):
        inst, udir = self.current()
        for cb in self.br_checks:
            cb.deleteLater()
        self.br_checks = []
        found, errors = browsers.find_all(udir)
        self.found_browsers = found
        for b in found:
            cb = QCheckBox(f"{b.name}　ブックマーク {b.count:,} 件")
            cb.setChecked(True)
            self.br_box.addWidget(cb)
            self.br_checks.append(cb)
        msg = "見つかったブラウザ：" if found else "ブックマークの入ったブラウザは見つかりませんでした。"
        if errors:
            msg += "\n" + "\n".join("⚠ " + e for e in errors)
        self.lbl_br.setText(msg)
        self.btn_br.setEnabled(bool(found))
        self.lbl_brdone.setText("")

    def browser_export(self):
        sel = [b for b, cb in zip(self.found_browsers, self.br_checks) if cb.isChecked()]
        if not sel:
            return
        try:
            p = browsers.export_html(sel, self._br_dest())
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"書き出せませんでした：{e}")
            return
        n = sum(b.count for b in sel)
        self.lbl_brdone.setText(f"✅ {n:,} 件のブックマークを書き出しました：\n{p}\n下の「取り込み方」を見て、ブラウザに取り込んでください。")

    # ================= 壁紙 =================
    def _tab_wall(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(note("Windowsで使っていた壁紙を、Ubuntuでもそのまま使えるようにします。"))
        self.wall_preview = QLabel("（壁紙を探しています）")
        self.wall_preview.setAlignment(Qt.AlignCenter)
        self.wall_preview.setMinimumHeight(260)
        self.wall_preview.setFrameShape(QFrame.StyledPanel)
        l.addWidget(self.wall_preview)
        self.chk_std = QCheckBox("Windows標準の壁紙もピクチャにコピーする")
        l.addWidget(self.chk_std)
        row = QHBoxLayout()
        self.btn_wall = big_button("この壁紙をUbuntuの壁紙にする", primary=True)
        self.btn_wall.clicked.connect(lambda: self.wall_apply(True))
        self.btn_wall_copy = QPushButton("コピーだけする")
        self.btn_wall_copy.clicked.connect(lambda: self.wall_apply(False))
        row.addWidget(self.btn_wall)
        row.addWidget(self.btn_wall_copy)
        row.addStretch()
        l.addLayout(row)
        self.lbl_wall = note("")
        l.addWidget(self.lbl_wall)
        l.addStretch()
        return w

    def wall_scan(self):
        inst, udir = self.current()
        self.wall_current = wallpaper.current_wallpaper(udir)
        std = wallpaper.standard_wallpapers(inst.root)
        self.chk_std.setText(f"Windows標準の壁紙（{len(std)} 枚）もピクチャにコピーする")
        self.chk_std.setEnabled(bool(std))
        if self.wall_current:
            pm = QPixmap(str(self.wall_current))
            if not pm.isNull():
                self.wall_preview.setPixmap(pm.scaled(460, 260, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                self.wall_preview.setText("（壁紙は見つかりましたが、表示できませんでした）")
        else:
            self.wall_preview.setText("Windowsの壁紙は見つかりませんでした。")
        self.btn_wall.setEnabled(bool(self.wall_current) and not self.demo_base)
        self.btn_wall_copy.setEnabled(bool(self.wall_current) or bool(std))
        self.lbl_wall.setText("")

    def wall_apply(self, set_it: bool):
        inst, udir = self.current()
        dest = (self.demo_base / "壁紙") if self.demo_base else files.xdg_dir("PICTURES") / "壁紙（Windowsから）"
        extra = wallpaper.standard_wallpapers(inst.root) if self.chk_std.isChecked() else []
        try:
            main = wallpaper.import_wallpapers(self.wall_current, extra, dest)
            if set_it and main:
                wallpaper.set_wallpaper(main)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"できませんでした：{e}")
            return
        msg = f"✅ {dest} にコピーしました。"
        if set_it and main:
            msg += "\nUbuntuの壁紙を変えました（ライト・ダーク両方）。"
        self.lbl_wall.setText(msg)

    # ================= ソフト =================
    def _tab_soft(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(note("Windowsに入っていたソフトを調べて、Ubuntuで使える代わりのソフトを案内します。"
                         "「入れる」を押すとパスワードを聞かれ、インストールが始まります。"))
        self.soft_area = QScrollArea()
        self.soft_area.setWidgetResizable(True)
        l.addWidget(self.soft_area, 1)
        self.lbl_soft = QLabel("")
        l.addWidget(self.lbl_soft)
        return w

    def soft_scan(self):
        inst, udir = self.current()
        alts = software.detect(inst.root, udir)
        inner = QWidget()
        v = QVBoxLayout(inner)
        if not alts:
            v.addWidget(QLabel("案内できるソフトは見つかりませんでした。"))
        for a in alts:
            v.addWidget(self._soft_row(a))
        v.addStretch()
        self.soft_area.setWidget(inner)
        self.lbl_soft.setText(f"{len(alts)} 個のソフトが見つかりました。")

    def _soft_row(self, a: software.Alt) -> QWidget:
        fr = QFrame()
        fr.setFrameShape(QFrame.StyledPanel)
        h = QHBoxLayout(fr)
        txt = QLabel(f"<span style='color:gray'>Windows：{a.win}</span><br>"
                     f"→ <b>{a.name}</b>　{a.desc}")
        txt.setWordWrap(True)
        h.addWidget(txt, 1)
        btn = QPushButton()
        btn.setMinimumWidth(130)
        if a.kind in ("link", "own"):
            if a.check and software.is_installed(a):
                btn.setText("入っています ✓")
                btn.setEnabled(False)
            else:
                btn.setText("サイトを開く")
                btn.clicked.connect(lambda _=False, u=a.url: QDesktopServices.openUrl(QUrl(u)))
        elif software.is_installed(a):
            btn.setText("入っています ✓")
            btn.setEnabled(False)
        elif self.demo_base:
            btn.setText("（お試し中は入れません）")
            btn.setEnabled(False)
        else:
            btn.setText("入れる")
            btn.clicked.connect(lambda _=False, alt=a, b=btn: self.soft_install(alt, b))
        h.addWidget(btn)
        return fr

    def soft_install(self, a: software.Alt, btn: QPushButton):
        if self.proc is not None:
            QMessageBox.information(self, APP_NAME, "ほかのソフトを入れている途中です。終わるまでお待ちください。")
            return
        cmd = software.install_command(a)
        if not cmd:
            return
        btn.setEnabled(False)
        btn.setText("入れています…")
        self.lbl_soft.setText(f"{a.name} を入れています…（少し時間がかかります）")
        p = QProcess(self)
        p.setProcessChannelMode(QProcess.MergedChannels)
        out: list[str] = []
        p.readyRead.connect(lambda: out.append(bytes(p.readAll()).decode(errors="replace")))

        def done(code, _status):
            self.proc = None
            if code == 0 and software.is_installed(a):
                btn.setText("入っています ✓")
                self.lbl_soft.setText(f"✅ {a.name} を入れました。アプリ一覧から開けます。")
            else:
                btn.setText("入れる")
                btn.setEnabled(True)
                tail = "".join(out).strip().splitlines()[-3:]
                if code in (126, 127):
                    msg = "パスワードの入力がキャンセルされました。"
                else:
                    msg = "入れられませんでした。インターネットにつながっているか確認してください。"
                self.lbl_soft.setText(f"⚠ {a.name}：{msg}\n" + "\n".join(tail))

        p.finished.connect(done)
        self.proc = p
        p.start(cmd[0], cmd[1:])

    # ================= 共通 =================
    def _start(self, w: Worker):
        self.workers.append(w)
        w.finished.connect(lambda: self.workers.remove(w) if w in self.workers else None)
        w.start()

    def closeEvent(self, ev):
        if self.copy_worker is not None:
            r = QMessageBox.question(self, APP_NAME, "コピーの途中です。やめて閉じますか？")
            if r != QMessageBox.Yes:
                ev.ignore()
                return
            self.copy_worker.cancel()
        for w in list(self.workers):
            w.cancel()
            w.wait(5000)
        for inst in self.installs:
            if inst.mounted_by_us:
                winfind.unmount(inst.device)
        ev.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("utsushimado")
    app.setDesktopFileName("utsushimado")
    icon = Path("/usr/share/icons/hicolor/scalable/apps/utsushimado.svg")
    if not icon.exists():
        icon = Path(__file__).with_name("utsushimado.svg")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    test_root = None
    if "--root" in sys.argv:
        i = sys.argv.index("--root")
        if i + 1 < len(sys.argv):
            test_root = sys.argv[i + 1]
    win = MainWindow(test_root)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
