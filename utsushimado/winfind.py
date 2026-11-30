"""同じパソコンに入っている Windows を探して、読み取り専用で開く。"""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

# ユーザーフォルダとして扱わない名前
SKIP_USERS = {
    "public", "default", "default user", "all users", "defaultapppool",
    "wdagutilityaccount", "desktop.ini",
}


def find_ci(base, *parts) -> Path | None:
    """大文字・小文字を区別せずにパスをたどる（NTFS 対策）。"""
    cur = Path(base)
    for part in parts:
        cand = cur / part
        if cand.exists():
            cur = cand
            continue
        low = part.lower()
        try:
            for entry in os.scandir(cur):
                if entry.name.lower() == low:
                    cur = Path(entry.path)
                    break
            else:
                return None
        except OSError:
            return None
    return cur


def is_windows_root(path) -> bool:
    return bool(find_ci(path, "Windows", "System32")) and bool(find_ci(path, "Users"))


def list_users(root) -> list[str]:
    users_dir = find_ci(root, "Users")
    if not users_dir:
        return []
    result = []
    try:
        entries = sorted(os.scandir(users_dir), key=lambda e: e.name.lower())
    except OSError:
        return []
    for e in entries:
        if e.name.lower() in SKIP_USERS or e.is_symlink() or not e.is_dir():
            continue
        p = Path(e.path)
        if find_ci(p, "NTUSER.DAT") or find_ci(p, "Desktop") or find_ci(p, "Documents"):
            result.append(e.name)
    return result


@dataclass
class WindowsInstall:
    root: Path
    device: str = ""
    label: str = ""
    size: int = 0
    mounted_by_us: bool = False
    users: list[str] = field(default_factory=list)

    def title(self) -> str:
        name = self.label or "Windows"
        size = f"{self.size / 1e9:.0f}GB" if self.size else ""
        dev = self.device or str(self.root)
        return " ".join(x for x in (name, size, f"（{dev}）") if x)

    def user_dir(self, user: str) -> Path:
        return find_ci(self.root, "Users", user) or (self.root / "Users" / user)


@dataclass
class ScanResult:
    installs: list[WindowsInstall] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    other_mounted: list[str] = field(default_factory=list)  # 自分で開いたが Windows ではなかったもの


def _walk_lsblk(devs, out):
    for d in devs:
        out.append(d)
        _walk_lsblk(d.get("children") or [], out)


def list_partitions() -> list[dict]:
    try:
        r = subprocess.run(
            ["lsblk", "-J", "-b", "-o", "PATH,FSTYPE,LABEL,SIZE,MOUNTPOINT"],
            capture_output=True, text=True, timeout=20,
        )
        data = json.loads(r.stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    out: list[dict] = []
    _walk_lsblk(data.get("blockdevices") or [], out)
    return out


def friendly_mount_error(msg: str) -> str:
    low = msg.lower()
    if "hibernat" in low or "fast restart" in low or "unclean" in low or "dirty" in low:
        return ("Windowsの「高速スタートアップ」か休止状態のため開けませんでした。"
                "Windowsを起動して、コントロールパネル →電源オプション →「電源ボタンの動作を選択する」で"
                "「高速スタートアップを有効にする」のチェックを外し、Windowsを「シャットダウン」してから"
                "もう一度お試しください。")
    if "not authorized" in low or "dismissed" in low or "cancel" in low:
        return "パスワードの入力がキャンセルされたため、開けませんでした。"
    return "開けませんでした：" + msg.strip().splitlines()[-1] if msg.strip() else "開けませんでした。"


def mount_ro(device: str) -> str:
    """udisksctl で読み取り専用マウントし、マウント先を返す。失敗時は RuntimeError。"""
    try:
        r = subprocess.run(
            ["udisksctl", "mount", "-b", device, "--options", "ro"],
            capture_output=True, text=True, timeout=120,
        )
    except FileNotFoundError:
        raise RuntimeError("udisksctl が見つかりません（udisks2 をインストールしてください）。")
    except subprocess.TimeoutExpired:
        raise RuntimeError("時間がかかりすぎたため中止しました。")
    if r.returncode != 0:
        raise RuntimeError(friendly_mount_error(r.stderr or r.stdout))
    m = re.search(r" at (.+?)\.?\s*$", r.stdout.strip())
    if not m:
        raise RuntimeError("開いた場所が分かりませんでした：" + r.stdout)
    return m.group(1).strip()


def unmount(device: str) -> None:
    try:
        subprocess.run(["udisksctl", "unmount", "-b", device],
                       capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        pass


def scan(mount_unmounted: bool = True) -> ScanResult:
    res = ScanResult()
    for part in list_partitions():
        fstype = (part.get("fstype") or "").lower()
        dev = part.get("path") or ""
        label = part.get("label") or ""
        size = int(part.get("size") or 0)
        if fstype == "bitlocker":
            res.problems.append(
                f"{dev} は BitLocker（デバイスの暗号化）で鍵がかかっているため読めません。"
                "Windowsの「設定 → プライバシーとセキュリティ → デバイスの暗号化」をオフにすると読めるようになります。")
            continue
        if fstype != "ntfs":
            continue
        mp = part.get("mountpoint")
        ours = False
        if not mp:
            if not mount_unmounted:
                continue
            # 小さい回復パーティションは飛ばす
            if size and size < 2_000_000_000:
                continue
            try:
                mp = mount_ro(dev)
                ours = True
            except RuntimeError as e:
                res.problems.append(f"{dev}（{label or 'NTFS'}）：{e}")
                continue
        if is_windows_root(mp):
            inst = WindowsInstall(Path(mp), dev, label, size, ours)
            inst.users = list_users(mp)
            res.installs.append(inst)
        elif ours:
            unmount(dev)
    return res


def from_folder(path: str) -> WindowsInstall | None:
    """自分で選んだフォルダ（Windowsドライブ）を使う。"""
    p = Path(path)
    if is_windows_root(p):
        inst = WindowsInstall(p, label="Windows")
        inst.users = list_users(p)
        return inst
    # Users フォルダや、ユーザーフォルダそのものを選んだ場合
    if p.name.lower() == "users" and is_windows_root(p.parent):
        return from_folder(str(p.parent))
    if p.parent.name.lower() == "users" and is_windows_root(p.parent.parent):
        return from_folder(str(p.parent.parent))
    return None
