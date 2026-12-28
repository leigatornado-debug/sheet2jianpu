"""把扫描/拍照的五线谱交给 Audiveris 做 OMR，先转成 MusicXML。

Audiveris 是开源 OMR（光学识谱）软件，需要单独安装：
  https://github.com/Audiveris/audiveris/releases
安装时可以把默认目录改到 E 盘。本模块会自动在常见位置找它，
也可以用环境变量 JIANPU_AUDIVERIS 指定可执行文件路径。

临时目录默认放在工作区（E 盘），不写 C 盘。
"""

import os
import shutil
import subprocess
import tempfile

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".pdf", ".webp"}

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CANDIDATES = [
    r"C:\Program Files\Audiveris\Audiveris.exe",
    r"C:\Program Files\Audiveris\bin\Audiveris.exe",
    r"C:\Program Files\Audiveris\runtime\bin\Audiveris.exe",
    r"C:\Program Files (x86)\Audiveris\Audiveris.exe",
    r"E:\Program Files\Audiveris\Audiveris.exe",
    r"E:\Program Files\Audiveris\bin\Audiveris.exe",
    r"E:\Program Files\Audiveris\runtime\bin\Audiveris.exe",
    r"E:\Audiveris\Audiveris.exe",
    r"E:\Audiveris\bin\Audiveris.exe",
    r"E:\Event\Audiveris\Audiveris.exe",
    r"E:\Event\Audiveris\bin\Audiveris.exe",
    os.path.join(PROJECT_ROOT, "Audiveris", "Audiveris.exe"),
    os.path.join(PROJECT_ROOT, "Audiveris", "bin", "Audiveris.exe"),
    os.path.expanduser(r"~\Audiveris\Audiveris.exe"),
]


def find_audiveris():
    env_path = os.environ.get("JIANPU_AUDIVERIS")
    if env_path and os.path.isfile(env_path):
        return env_path
    for name in ("audiveris", "Audiveris", "Audiveris.exe", "audiveris.bat"):
        found = shutil.which(name)
        if found:
            return found
    for path in CANDIDATES:
        if os.path.isfile(path):
            return path
    return None


def is_image(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in IMAGE_EXT


def _run_audiveris(exe, image_path, out_dir):
    """跑一次 Audiveris，返回 (是否成功, 日志, MusicXML 路径)。"""
    cmd = [exe, "-batch", "-export", "-output", out_dir, os.path.abspath(image_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    log = (proc.stdout or "") + (proc.stderr or "")
    xml_path = None
    for root, _dirs, files in os.walk(out_dir):
        for name in files:
            if name.lower().endswith((".mxl", ".musicxml", ".xml")):
                xml_path = os.path.join(root, name)
    return proc.returncode == 0 and xml_path is not None, log, xml_path


def _upscale(image_path, scale, out_dir):
    """用系统自带 PowerShell + System.Drawing 高质量放大，输出 PNG，全部在 E 盘。"""
    out = os.path.join(out_dir, f"upscale_{int(scale)}x.png")
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resize.ps1")
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", script, "-In", os.path.abspath(image_path),
         "-Out", out, "-Scale", str(scale)],
        capture_output=True, text=True,
    )
    if proc.returncode != 0 or not os.path.isfile(out):
        raise RuntimeError("图片放大失败：\n" + (proc.stderr or proc.stdout or "未知错误"))
    return out


def to_musicxml(image_path: str, work_dir: str = None) -> str:
    exe = find_audiveris()
    if not exe:
        raise RuntimeError(
            "没找到 Audiveris（图片五线谱需要它来识别）。\n"
            "  1. 到 https://github.com/Audiveris/audiveris/releases 下载安装，建议装到 E 盘；\n"
            "  2. 装完重新识别；也可以设置环境变量 JIANPU_AUDIVERIS 指向 Audiveris.exe；\n"
            "  或者先用「导入 MusicXML」走手动流程。"
        )
    base = work_dir or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                    "workspace", "tmp")
    os.makedirs(base, exist_ok=True)
    out_dir = tempfile.mkdtemp(prefix="omr_", dir=base)

    ok, log, xml_path = _run_audiveris(exe, image_path, out_dir)
    if ok:
        return xml_path

    # 小图/低分辨率会被 Audiveris 以“interline 太小 / Sheet ignored”拒绝，
    # 自动放大后重试，依次 2 倍、3 倍。
    last_log = log
    if "Sheet ignored" in log or "interline" in log.lower():
        for scale in (2, 3):
            big = _upscale(image_path, scale, out_dir)
            retry_dir = tempfile.mkdtemp(prefix="omr_retry_", dir=base)
            ok, last_log, xml_path = _run_audiveris(exe, big, retry_dir)
            if ok:
                return xml_path
            if "Sheet ignored" not in last_log and "interline" not in last_log.lower():
                break

    raise RuntimeError(f"Audiveris 识别失败（已自动放大重试）：\n{last_log[-2000:]}")
