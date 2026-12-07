"""うつし窓のメイン画面。"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGroupBox, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QRadioButton, QScrollArea, QStackedWidget, QTextBrowser, QVBoxLayout,
    QWidget,
)

from . import APP_NAME, __version__
from . import browsers, demo, files, guide, mado, mail, report, software, wallpaper, winfind, ziputil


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


class SideTabs(QWidget):
    """左に縦のメニュー、右にページ（タブが多いので見やすく）。QTabWidget と同じ使い方。"""
    currentChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.menu = QListWidget()
        self.menu.setFixedWidth(210)
        self.menu.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.menu.setStyleSheet("QListWidget{font-size:11pt} QListWidget::item{padding:7px 4px}"
                                "QListWidget::item:selected{background:#3b7dd8;color:white;border-radius:4px}")
        self.stack = QStackedWidget()
        h.addWidget(self.menu)
        h.addWidget(self.stack, 1)
        self.menu.currentRowChanged.connect(self._changed)

    def _changed(self, i: int):
        if i >= 0:
            self.stack.setCurrentIndex(i)
            self.currentChanged.emit(i)

    def addTab(self, w: QWidget, title: str) -> int:
        self.stack.addWidget(w)
        self.menu.addItem(QListWidgetItem(title))
        return self.stack.count() - 1

    def setCurrentIndex(self, i: int):
        self.menu.setCurrentRow(i)

    def currentIndex(self) -> int:
        return self.menu.currentRow()

    def setCurrentWidget(self, w: QWidget):
        self.setCurrentIndex(self.stack.indexOf(w))

    def widget(self, i: int) -> QWidget:
        return self.stack.widget(i)

    def setTabEnabled(self, i: int, on: bool):
        it = self.menu.item(i)
        flags = it.flags()
        it.setFlags(flags | Qt.ItemIsEnabled if on else flags & ~Qt.ItemIsEnabled)
        it.setToolTip("" if on else "先に上の「Windows・USBを探す」か「お試しモード」を押してください")


class ZipDropPage(QWidget):
    """ZIP ファイルをドラッグ＆ドロップで受け取るページ。"""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setAcceptDrops(True)

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        for u in ev.mimeData().urls():
            if u.isLocalFile() and u.toLocalFile().lower().endswith(".zip"):
                self.win.zip_load(Path(u.toLocalFile()))
                break


def note(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setWordWrap(True)
    lb.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lb


class MainWindow(QMainWindow):
    def __init__(self, test_root: str | None = None):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {__version__} — WindowsからUbuntuへお引越し")
        self.resize(980, 720)
        self.installs: list[winfind.WindowsInstall] = []
        self.workers: list[Worker] = []
        self.copy_worker: Worker | None = None
        self.jobs: list[files.CopyJob] = []
        self.found_browsers: list[browsers.BrowserFound] = []
        self.wall_current: Path | None = None
        self.wall_imported: Path | None = None
        self.proc: QProcess | None = None
        self.demo_base: Path | None = None  # お試しモード中のコピー先
        self.report = report.Report()
        self._copy_labels: list[str] = []

        central = QWidget()
        self.setCentralWidget(central)
        lay = QVBoxLayout(central)

        title = QLabel(f"<b>{APP_NAME}</b>　WindowsのファイルやブックマークをUbuntuへまとめてお引越し")
        f = title.font()
        f.setPointSize(f.pointSize() + 3)
        title.setFont(f)
        lay.addWidget(title)

        # --- 1. Windowsを探す
        box = QGroupBox("1. Windows（同じパソコン・USB・外付け）を探す")
        bl = QVBoxLayout(box)
        row = QHBoxLayout()
        self.btn_find = big_button("Windows・USBを探す", primary=True)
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
        self.lbl_find = note("同じパソコンのWindowsと、つないであるUSBメモリ・外付けディスク（Windowsで自分のフォルダをコピーしたもの）を探します。"
                             "どれも「読むだけ」で、元のファイルを消したり変えたりはしません。")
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
        self.tabs = SideTabs()
        self.page_guide = self._tab_guide()
        self.page_files = self._tab_files()
        self.page_browser = self._tab_browser()
        self.page_mail = self._tab_mail()
        self.page_wall = self._tab_wall()
        self.page_soft = self._tab_soft()
        self.page_zip = self._tab_zip()
        self.page_diff = self._tab_diff()
        self.page_after = self._tab_after()
        self.page_report = self._tab_report()
        for w, t in [(self.page_guide, "📝 Windowsでの準備"), (self.page_files, "📁 ファイル"),
                     (self.page_browser, "🔖 ブックマーク"), (self.page_mail, "✉ メール"),
                     (self.page_wall, "🖼 壁紙"), (self.page_soft, "🧰 ソフトの代わり"),
                     (self.page_zip, "🗜 ZIP解凍"), (self.page_diff, "🔁 ちがい早わかり"),
                     (self.page_after, "🪟 引越しのあとに"), (self.page_report, "✅ レポート")]:
            self.tabs.addTab(w, t)
        self.source_pages = [self.page_files, self.page_browser, self.page_mail, self.page_wall, self.page_soft]
        self.tabs.currentChanged.connect(self._on_tab)
        self._enable_source_tabs(False)
        self.tabs.setCurrentIndex(0)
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
        self.report = report.Report(demo.DEMO_OUT / "report.json")
        self.lbl_demo.setText(
            "🧪 <b>お試しモード中</b>：本物のWindowsの代わりに、ニセのWindowsを使っています。"
            f"コピーしたものは全部ホームの「{demo.DEMO_OUT.name}」フォルダに入ります。"
            "今の壁紙は変えず、ソフトのインストールもしません。終わったらそのフォルダを消すだけで元通りです。")
        self.demo_bar.show()
        self._set_installs([inst], [])
        try:
            z = demo.make_sample_zip(demo.DEMO_OUT / "文字化けするZIP（お試し）.zip")
            self.zip_load(z, switch=False)
        except OSError:
            pass

    def _leave_demo(self):
        if self.demo_base:
            self.report = report.Report()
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
        d = QFileDialog.getExistingDirectory(
            self, "Windowsのドライブ、またはUSBなどにコピーした自分のフォルダを選んでください")
        if not d:
            return
        inst = winfind.from_folder(d)
        if inst:
            self._leave_demo()
        if not inst:
            QMessageBox.information(self, APP_NAME, "そのフォルダからは、Windowsのファイルが見つかりませんでした。\n"
                                    "Windowsのドライブか、「Documents」「Pictures」などが入ったフォルダを選んでください。")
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
            msg.append(f"✅ 見つかりました（{self.cmb.count()} 件）。移したいものを選んで、下のタブから進めてください。")
        else:
            msg.append("Windowsも、USBにコピーしたフォルダも見つかりませんでした。"
                       "USBメモリをつないでから、もう一度「Windows・USBを探す」を押してください。")
        msg += ["⚠ " + p for p in problems]
        self.lbl_find.setText("\n".join(msg))
        self._enable_source_tabs(self.cmb.count() > 0)
        if self.cmb.count():
            self.tabs.setCurrentWidget(self.page_files)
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
        self.report.set_source(inst.title(), self.cmb.currentData()[1])
        self.files_measure()
        self.browser_scan()
        self.wall_scan()
        self.soft_scan()
        self.mail_scan()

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
        self._copy_labels = [j.label.split("（")[0] for j in sel]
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
        self.report.add_files(self._copy_labels, rep.copied, rep.skipped, len(rep.failed), rep.cancelled)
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
        self.report.add_bookmarks(n, str(p))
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
        self.report.add_wallpaper(bool(set_it and main), str(main or dest))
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
        inner = QWidget()
        v = QVBoxLayout(inner)
        if software.has_program_info(inst.root, udir):
            alts = software.detect(inst.root, udir)
            head = f"{len(alts)} 個のソフトが見つかりました。"
        else:
            alts = software.all_alts()
            head = "このフォルダからは入っていたソフトが分からないので、よく使われるソフトの代わりを全部表示しています。"
            v.addWidget(note("💡 Windowsで使っていたソフトを探してください。"))
        if not alts:
            v.addWidget(QLabel("案内できるソフトは見つかりませんでした。"))
        for a in alts:
            v.addWidget(self._soft_row(a))
        v.addStretch()
        self.soft_area.setWidget(inner)
        self.lbl_soft.setText(head)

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
        if a.kind == "own" and a.mado and mado.is_installed(mado.SERIES[a.mado]):
            btn.setText("開く")
            btn.clicked.connect(lambda _=False, m=mado.SERIES[a.mado]: mado.launch(m))
        elif a.kind in ("link", "own"):
            if a.check and software.is_installed(a):
                btn.setText("入っています ✓")
                btn.setEnabled(False)
            else:
                btn.setText("ページを開く" if a.kind == "own" else "サイトを開く")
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
                self.report.add_software(a.name)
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

    # ================= Windowsでの準備 =================
    def _tab_guide(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(note("引越しの前に <b>Windows で</b> やっておくと安心なことです。"
                         "まだ Windows を使える人は、このページを USB メモリに保存して Windows で開くと便利です。"))
        tb = QTextBrowser()
        tb.setHtml(guide.to_html(False))
        l.addWidget(tb, 1)
        l.addWidget(self._moji_font_panel())
        row = QHBoxLayout()
        b = big_button("このページを保存する（USBなどへ）", primary=True)
        b.clicked.connect(self.guide_save)
        row.addWidget(b)
        row.addStretch()
        l.addLayout(row)
        self.lbl_guide = note("")
        l.addWidget(self.lbl_guide)
        return w

    def guide_save(self):
        start = str(files.xdg_dir("DOCUMENTS") / "Windowsでやっておくこと.html")
        path, _ = QFileDialog.getSaveFileName(self, "保存する場所（USBメモリなど）", start, "Webページ (*.html)")
        if not path:
            return
        try:
            Path(path).write_text(guide.to_html(True), encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"保存できませんでした：{e}")
            return
        self.lbl_guide.setText(f"✅ 保存しました：{path}\nWindows でダブルクリックすると、ブラウザで開けます。")

    # ================= メール =================
    def _tab_mail(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(note("Windows の Thunderbird のメール・アドレス帳・設定を、そのまま Ubuntu の Thunderbird へ移します。"
                         "Outlook のメール（.pst ファイル）は、変換して Thunderbird に入れます。"
                         "Gmail などの Web メールは移さなくても、ブラウザでそのまま使えます。"))
        self.mail_box = QVBoxLayout()
        l.addLayout(self.mail_box)
        self.mail_bar = QProgressBar()
        self.mail_bar.setRange(0, 1000)
        self.mail_bar.hide()
        l.addWidget(self.mail_bar)
        self.lbl_mail = note("")
        l.addWidget(self.lbl_mail)
        l.addStretch()
        self.mail_widgets: list[QWidget] = []
        self.tb_profiles: list[mail.TbProfile] = []
        self.psts: list[Path] = []
        self.mail_worker: Worker | None = None
        return w

    def _tb_root(self) -> Path:
        if self.demo_base:
            return self.demo_base / "Thunderbird（お試し）"
        return mail.ubuntu_tb_root()

    def mail_scan(self):
        inst, udir = self.current()
        for x in self.mail_widgets:
            x.deleteLater()
        self.mail_widgets = []
        self.tb_profiles = mail.windows_thunderbird(udir)
        self.psts = mail.windows_pst(udir)

        def add(wd):
            self.mail_box.addWidget(wd)
            self.mail_widgets.append(wd)
            return wd

        if not self.tb_profiles and not self.psts:
            add(note("📭 Windows にメールソフトのデータは見つかりませんでした。"
                     "（USB で移す人は、AppData フォルダもコピーしたか確かめてください）"))
        if self.tb_profiles:
            g = add(QGroupBox("Thunderbird（Windows）"))
            gl = QVBoxLayout(g)
            self.rb_tb: list[QRadioButton] = []
            for i, p in enumerate(self.tb_profiles):
                rb = QRadioButton(f"{p.name}　{files.human(p.size)}")
                rb.setChecked(i == 0)
                gl.addWidget(rb)
                self.rb_tb.append(rb)
            row = QHBoxLayout()
            self.btn_tb_install = QPushButton("先に Thunderbird を入れる")
            self.btn_tb_install.clicked.connect(self.mail_install_tb)
            self.btn_tb = big_button("Thunderbird のメールを移す", primary=True)
            self.btn_tb.clicked.connect(self.mail_copy_tb)
            row.addWidget(self.btn_tb_install)
            row.addWidget(self.btn_tb)
            row.addStretch()
            gl.addLayout(row)
        if self.psts:
            g = add(QGroupBox("Outlook のデータ（.pst）"))
            gl = QVBoxLayout(g)
            self.rb_pst: list[QRadioButton] = []
            for i, p in enumerate(self.psts):
                try:
                    size = files.human(p.stat().st_size)
                except OSError:
                    size = "?"
                rb = QRadioButton(f"{p.name}　{size}")
                rb.setChecked(i == 0)
                gl.addWidget(rb)
                self.rb_pst.append(rb)
            gl.addWidget(note("Outlook で IMAP・Exchange（会社のメールや Microsoft 365）を使っていた人は、"
                              "メールはサーバーにあるので、Thunderbird にアカウントを登録するだけで読めます。"))
            row = QHBoxLayout()
            self.btn_pst_tool = QPushButton("変換ソフト（pst-utils）を入れる")
            self.btn_pst_tool.clicked.connect(self.mail_install_readpst)
            self.btn_pst = big_button("Outlook のメールを変換して入れる", primary=True)
            self.btn_pst.clicked.connect(self.mail_convert_pst)
            row.addWidget(self.btn_pst_tool)
            row.addWidget(self.btn_pst)
            row.addStretch()
            gl.addLayout(row)
        self.lbl_mail.setText("")
        self._mail_update_buttons()

    def _mail_update_buttons(self):
        busy = self.mail_worker is not None or self.proc is not None
        tb_ok = bool(self.demo_base) or mail.thunderbird_installed()
        if self.tb_profiles:
            self.btn_tb_install.setVisible(not tb_ok)
            self.btn_tb_install.setEnabled(not busy)
            self.btn_tb.setEnabled(tb_ok and not busy)
        if self.psts:
            tool = mail.readpst_available()
            self.btn_pst_tool.setVisible(not tool)
            self.btn_pst_tool.setEnabled(not busy and not self.demo_base)
            self.btn_pst.setEnabled(tool and tb_ok and not busy)

    def _run_pkexec(self, cmd: list[str], what: str, done_cb):
        if self.proc is not None:
            QMessageBox.information(self, APP_NAME, "ほかのソフトを入れている途中です。終わるまでお待ちください。")
            return
        self.lbl_mail.setText(f"{what}を入れています…（パスワードを聞かれたら入れてください）")
        p = QProcess(self)
        p.setProcessChannelMode(QProcess.MergedChannels)

        def fin(code, _st):
            self.proc = None
            done_cb(code == 0)
            self._mail_update_buttons()
        p.finished.connect(fin)
        self.proc = p
        p.start(cmd[0], cmd[1:])
        self._mail_update_buttons()

    def mail_install_tb(self):
        self._run_pkexec(["pkexec", "snap", "install", "thunderbird"], "Thunderbird ",
                         lambda ok: self.lbl_mail.setText("✅ Thunderbird を入れました。" if ok
                                                          else "⚠ Thunderbird を入れられませんでした。"))

    def mail_install_readpst(self):
        self._run_pkexec(["pkexec", "/bin/sh", "-c",
                          "export DEBIAN_FRONTEND=noninteractive; apt-get update -q; apt-get install -y pst-utils"],
                         "変換ソフト（pst-utils）",
                         lambda ok: self.lbl_mail.setText("✅ 変換ソフトを入れました。" if ok
                                                          else "⚠ 変換ソフトを入れられませんでした。"))

    def mail_copy_tb(self):
        if not self.demo_base and mail.thunderbird_running():
            QMessageBox.information(self, APP_NAME, "Ubuntu の Thunderbird が開いています。閉じてからもう一度押してください。")
            return
        src = next((p for p, rb in zip(self.tb_profiles, self.rb_tb) if rb.isChecked()), None)
        if not src:
            return
        root = self._tb_root()
        self.mail_bar.setValue(0)
        self.mail_bar.show()
        self.lbl_mail.setText("Thunderbird のメールをコピーしています…")
        w = Worker(lambda p, c: mail.copy_thunderbird(src, root, p, c))
        w.progress.connect(lambda d, t, n: self.mail_bar.setValue(int(d * 1000 / max(t, 1))))

        def ok(dest):
            self.mail_bar.setValue(1000)
            self.report.add_mail(f"Thunderbird（{src.name}・{files.human(src.size)}）")
            msg = "✅ Thunderbird のメールを移しました。"
            if self.demo_base:
                msg += f"\n（お試し：{dest} にコピーしました）"
            else:
                msg += ("\nUbuntu の Thunderbird を開くと、Windows と同じメール・アドレス帳が出てきます。"
                        "\n「プロフィールが古いバージョン」と出たときは、Ubuntu の Thunderbird を更新してください。")
            self.lbl_mail.setText(msg)
        w.finished_ok.connect(ok)
        w.failed.connect(lambda m: self.lbl_mail.setText("⚠ 移せませんでした：" + m))
        w.finished.connect(self._mail_end)
        self.mail_worker = w
        self._start(w)
        self._mail_update_buttons()

    def mail_convert_pst(self):
        pst = next((p for p, rb in zip(self.psts, self.rb_pst) if rb.isChecked()), None)
        if not pst:
            return
        if not self.demo_base and mail.thunderbird_running():
            QMessageBox.information(self, APP_NAME, "Ubuntu の Thunderbird が開いています。閉じてからもう一度押してください。")
            return
        prof = mail.default_ubuntu_profile(self._tb_root())
        if not prof:
            QMessageBox.information(self, APP_NAME, "Ubuntu の Thunderbird の準備ができていません。\n"
                                    "Thunderbird を一度開いて閉じてから、もう一度押してください。")
            return
        self.mail_bar.setRange(0, 0)
        self.mail_bar.show()
        self.lbl_mail.setText("Outlook のメールを変換しています…（大きいと時間がかかります）")
        w = Worker(lambda p, c: mail.convert_pst(pst, prof))

        def ok(n):
            self.report.add_mail(f"Outlook（{pst.name}・{n} フォルダ）")
            self.lbl_mail.setText(f"✅ {n} 個のフォルダを変換しました。Thunderbird の「ローカルフォルダ」→"
                                  "「Outlookから」に入っています。")
        w.finished_ok.connect(ok)
        w.failed.connect(lambda m: self.lbl_mail.setText("⚠ " + m))
        w.finished.connect(self._mail_end)
        self.mail_worker = w
        self._start(w)
        self._mail_update_buttons()

    def _mail_end(self):
        self.mail_worker = None
        self.mail_bar.setRange(0, 1000)
        self._mail_update_buttons()

    # ================= ZIP解凍 =================
    def _tab_zip(self):
        w = ZipDropPage(self)
        l = QVBoxLayout(w)
        l.addWidget(note("Windows で作った ZIP を Ubuntu で開くと、日本語のファイル名が「ò±ìÉ」のように化けることがあります。"
                         "ここで解凍すると、正しい日本語の名前のまま取り出せます。"))
        drop = QLabel("ここに ZIP ファイルをドラッグ＆ドロップ\nまたは下のボタンで選んでください")
        drop.setAlignment(Qt.AlignCenter)
        drop.setMinimumHeight(90)
        drop.setStyleSheet("QLabel{border:2px dashed #3b7dd8;border-radius:10px;color:#3b7dd8;font-size:12pt}")
        l.addWidget(drop)
        row = QHBoxLayout()
        b = QPushButton("ZIP ファイルを選ぶ…")
        b.clicked.connect(self.zip_choose)
        self.btn_unzip = big_button("解凍する", primary=True)
        self.btn_unzip.setEnabled(False)
        self.btn_unzip.clicked.connect(self.zip_extract)
        self.btn_zip_open = QPushButton("解凍したフォルダを開く")
        self.btn_zip_open.setEnabled(False)
        self.btn_zip_open.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.zip_dest))))
        row.addWidget(b)
        row.addWidget(self.btn_unzip)
        row.addWidget(self.btn_zip_open)
        row.addStretch()
        l.addLayout(row)
        self.lbl_zip = note("")
        l.addWidget(self.lbl_zip)
        self.zip_list = QPlainTextEdit()
        self.zip_list.setReadOnly(True)
        l.addWidget(self.zip_list, 1)
        self.zip_bar = QProgressBar()
        self.zip_bar.setRange(0, 1000)
        l.addWidget(self.zip_bar)
        self.zip_path: Path | None = None
        self.zip_dest: Path | None = None
        return w

    def zip_choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "ZIP ファイルを選んでください", str(files.xdg_dir("DOWNLOAD")),
                                              "ZIP ファイル (*.zip *.ZIP)")
        if path:
            self.zip_load(Path(path))

    def zip_load(self, path: Path, switch: bool = True):
        try:
            pv = ziputil.preview(path)
        except (OSError, ziputil.zipfile.BadZipFile) as e:
            self.lbl_zip.setText(f"⚠ ZIP ファイルとして読めませんでした：{e}")
            self.btn_unzip.setEnabled(False)
            return
        self.zip_path = path
        self.zip_dest = ziputil.default_dest(path)
        msg = f"<b>{path.name}</b>　{len(pv.names):,} 個・{files.human(pv.total_size)}"
        if pv.garbled:
            msg += f"<br>🔧 文字化けする名前 {pv.garbled} 個を、正しい日本語に直して取り出します。"
        if pv.encrypted:
            msg += "<br>🔒 パスワード付きです（解凍するときに聞きます）。"
        msg += f"<br>取り出す場所：{self.zip_dest}"
        self.lbl_zip.setText(msg)
        names = pv.names[:200]
        self.zip_list.setPlainText("\n".join(names) + ("\n…" if len(pv.names) > 200 else ""))
        self.btn_unzip.setEnabled(True)
        self.btn_zip_open.setEnabled(False)
        self.zip_bar.setValue(0)
        if switch:
            self.tabs.setCurrentWidget(self.page_zip)

    def zip_extract(self, password: str | None = None):
        if not self.zip_path:
            return
        path, dest = self.zip_path, self.zip_dest
        self.btn_unzip.setEnabled(False)

        def job(p, c):
            try:
                return ziputil.extract(path, dest, password, p, c)
            except ziputil.NeedPassword:
                return "need"
            except ziputil.BadPassword:
                return "bad"

        w = Worker(job)
        w.progress.connect(lambda d, t, n: self.zip_bar.setValue(int(d * 1000 / max(t, 1))))
        w.finished_ok.connect(self._zip_done)
        w.failed.connect(lambda m: (self.btn_unzip.setEnabled(True),
                                    self.lbl_zip.setText("⚠ 解凍できませんでした：" + m)))
        self._start(w)

    def _zip_done(self, res):
        self.btn_unzip.setEnabled(True)
        if res in ("need", "bad"):
            title = ("パスワードがちがいます。もう一度入れてください：" if res == "bad"
                     else "この ZIP のパスワードを入れてください：")
            pw, ok = QInputDialog.getText(self, APP_NAME, title, QLineEdit.Password)
            if ok and pw:
                self.zip_extract(pw)
            return
        self.zip_bar.setValue(1000)
        txt = f"✅ {res.files:,} 個のファイルを取り出しました：{res.dest}"
        if res.skipped:
            txt += f"\n⚠ 取り出せなかったもの {len(res.skipped)} 個：" + "、".join(res.skipped[:5])
        self.lbl_zip.setText(txt)
        self.btn_zip_open.setEnabled(True)
        self.report.add_zip()

    # ================= ちがい早わかり =================
    DIFF = [
        ("スタートボタン・スタートメニュー", "左下の「アプリを表示」（点が9つのボタン）か、キーボードの Windowsキー（Super キー）"),
        ("タスクバー", "画面の左の「Dock（ドック）」。よく使うアプリは右クリック →「ダッシュボードに追加」"),
        ("エクスプローラー", "「ファイル」アプリ。C:ドライブの代わりは「ホーム」フォルダ"),
        ("コントロールパネル・設定", "「設定」アプリ。右上のメニュー（⚙）からも開けます"),
        ("タスクマネージャー（Ctrl+Alt+Del）", "「システムモニター」アプリ。固まったアプリは「強制終了」で閉じられます"),
        (".exe ファイル", "そのままでは動きません。ソフトは「アプリセンター」から入れます（.deb は いれ窓 でかんたん）"),
        ("Windows Update", "「ソフトウェアの更新」が自動で知らせてくれます。出てきたら「今すぐインストール」"),
        ("半角/全角キーで日本語入力", "右上の「あ / A」で切り替え。キーの設定は もじ窓 でWindowsと同じにできます"),
        ("ロック（Windows+L）", "Super+L"),
        ("スクリーンショット（Windows+Shift+S）", "PrintScreen キー（範囲・ウィンドウ・画面全体を選べます）"),
        ("ウィンドウの切り替え（Alt+Tab）", "同じ Alt+Tab。Super キーで全部のウィンドウを一覧できます"),
        ("シャットダウン", "右上のメニュー（電源マーク）→「電源オフ」"),
        ("右クリック →「新規作成」", "ホームの「テンプレート」フォルダにファイルを置くと、右クリックで作れるようになります"),
        ("ごみ箱", "同じく「ゴミ箱」。ファイルアプリの左側にあります"),
        ("Word・Excel", "LibreOffice（Writer・Calc）。保存するときに「Word 形式」「Excel 形式」を選べます。"
                         "Windowsに似たフォントは もじ窓 で入れられます"),
    ]

    def _tab_diff(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(note("Ubuntuを使い始めた日に「あれはどこ？」となりやすいものをまとめました。"))
        tb = QTextBrowser()
        tb.setOpenExternalLinks(True)
        rows = "".join(
            f"<tr><td style='padding:6px 10px;color:#555'>{a}</td>"
            f"<td style='padding:6px 4px'>→</td><td style='padding:6px 10px'><b>{b}</b></td></tr>"
            for a, b in self.DIFF)
        tb.setHtml("<table cellspacing='0' style='font-size:11pt'>"
                   "<tr><th align='left' style='padding:6px 10px'>Windowsでは</th><th></th>"
                   "<th align='left' style='padding:6px 10px'>Ubuntuでは</th></tr>" + rows + "</table>")
        l.addWidget(tb, 1)
        return w

    # ================= 引越しのあとに（窓シリーズ） =================
    def _tab_after(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(note("引越しのあとに困りやすいことを助ける「窓シリーズ」です（うつし窓と同じ作者の無料ソフト）。"))
        area = QScrollArea()
        area.setWidgetResizable(True)
        self.after_area = area
        l.addWidget(area, 1)
        self._fill_after()
        return w

    def _fill_after(self):
        inner = QWidget()
        v = QVBoxLayout(inner)
        for m in mado.SERIES.values():
            if not m.after:
                continue
            fr = QFrame()
            fr.setFrameShape(QFrame.StyledPanel)
            h = QHBoxLayout(fr)
            t = QLabel(f"<b>{m.name}</b>　<span style='color:gray'>{m.when}</span>")
            t.setWordWrap(True)
            h.addWidget(t, 1)
            btn = QPushButton()
            btn.setMinimumWidth(130)
            if mado.is_installed(m):
                btn.setText("開く")
                btn.clicked.connect(lambda _=False, x=m: mado.launch(x))
            else:
                btn.setText("ページを開く")
                btn.clicked.connect(lambda _=False, x=m: QDesktopServices.openUrl(QUrl(x.releases)))
            h.addWidget(btn)
            v.addWidget(fr)
        v.addStretch()
        self.after_area.setWidget(inner)

    # ================= レポート =================
    def _tab_report(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(note("引越しがどこまで進んだかのチェック表です。うつし窓を閉じても記録は残ります。"))
        self.rep_bar = QProgressBar()
        l.addWidget(self.rep_bar)
        area = QScrollArea()
        area.setWidgetResizable(True)
        self.rep_area = area
        l.addWidget(area, 1)
        l.addWidget(self._moji_font_panel())
        row = QHBoxLayout()
        b = big_button("レポートを保存して開く", primary=True)
        b.clicked.connect(self.report_save)
        r = QPushButton("記録を消してやり直す")
        r.clicked.connect(self.report_reset)
        row.addWidget(b)
        row.addWidget(r)
        row.addStretch()
        l.addLayout(row)
        self.lbl_rep = note("")
        l.addWidget(self.lbl_rep)
        self.report_refresh()
        return w

    def _moji_font_panel(self) -> QFrame:
        fr = QFrame()
        fr.setObjectName("mojiPanel")
        fr.setStyleSheet("#mojiPanel{background:#eef5ff;border:1px solid #9cc0ee;border-radius:6px}")
        h = QHBoxLayout(fr)
        t = QLabel("🔤 <b>Windowsに似たフォントは、もじ窓で入れられます</b><br>"
                   "<span style='color:#555'>Word・Excel の文書を LibreOffice で開いても、レイアウトがくずれにくくなります。</span>")
        t.setWordWrap(True)
        h.addWidget(t, 1)
        b = QPushButton("もじ窓でフォントを整える")
        b.setMinimumHeight(36)
        b.clicked.connect(lambda: self.open_moji("fonts"))
        h.addWidget(b)
        return fr

    def open_moji(self, page: str | None):
        """もじ窓が入っていれば開き、なければ GitHub のページを開く。"""
        if not mado.open_mojimado(page):
            QDesktopServices.openUrl(QUrl(mado.MOJI_URL))

    def report_refresh(self):
        inner = QWidget()
        v = QVBoxLayout(inner)
        moji = mado.moji_japanese_ready()
        for key, ok, title, detail in self.report.items(moji):
            fr = QFrame()
            fr.setFrameShape(QFrame.StyledPanel)
            h = QHBoxLayout(fr)
            if key.startswith("c:"):
                cb = QCheckBox()
                cb.setChecked(ok)
                cb.toggled.connect(lambda val, k=key: (self.report.check(k, val),
                                                      QTimer.singleShot(0, self.report_refresh)))
                h.addWidget(cb)
            else:
                h.addWidget(QLabel("✅" if ok else "⬜"))
            t = QLabel(f"<b>{title}</b><br><span style='color:gray'>{detail}</span>")
            t.setWordWrap(True)
            h.addWidget(t, 1)
            if key in ("japanese", "c:japanese") and not ok:
                jb = QPushButton("もじ窓で日本語入力を設定する")
                jb.clicked.connect(lambda: self.open_moji("input"))
                h.addWidget(jb)
            v.addWidget(fr)
        v.addStretch()
        self.rep_area.setWidget(inner)
        done, total = self.report.progress(moji)
        self.rep_bar.setRange(0, total)
        self.rep_bar.setValue(done)
        self.rep_bar.setFormat(f"できたこと {done} / {total}")

    def _report_dest(self) -> Path:
        if self.demo_base:
            return self.demo_base / "引越し完了レポート.html"
        return files.xdg_dir("DOCUMENTS") / "Windowsから（うつし窓）" / "引越し完了レポート.html"

    def report_save(self):
        dest = self._report_dest()
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(self.report.to_html(mado.moji_japanese_ready()), encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"保存できませんでした：{e}")
            return
        self.lbl_rep.setText(f"✅ 保存しました：{dest}")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(dest)))

    def report_reset(self):
        r = QMessageBox.question(self, APP_NAME, "引越しの記録を消して、最初からにしますか？\n（コピーしたファイルは消えません）")
        if r == QMessageBox.Yes:
            self.report.reset()
            self.report_refresh()

    def _enable_source_tabs(self, on: bool):
        for w in self.source_pages:
            self.tabs.setTabEnabled(self.tabs.stack.indexOf(w), on)

    def _on_tab(self, i: int):
        w = self.tabs.widget(i)
        if w is self.page_report:
            self.report_refresh()
        elif w is self.page_after:
            self._fill_after()
        elif w is self.page_mail and self.current()[0]:
            self._mail_update_buttons()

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
    if "--unzip" in sys.argv:
        i = sys.argv.index("--unzip")
        if i + 1 < len(sys.argv):
            win.zip_load(Path(sys.argv[i + 1]))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
