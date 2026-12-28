"""桌面窗口版：不打开浏览器，用原生桌面窗口加载同一套界面。

    venv\\Scripts\\python.exe desktop.py
（也可双击「桌面启动.bat」，pythonw 无控制台窗口）

实现方式：
  1. 主线程先以 STA 初始化 COM（WebView2 的硬性要求）；
  2. 后台线程启动只监听 127.0.0.1 的本地 HTTP 服务；
  3. 用系统已装的 WebView2 运行时 + pywebview 自带的 WebView2 托管程序集，
     在 WinForms 原生窗口里显示与浏览器版完全相同的界面。
所有数据与临时文件都在 E 盘项目目录内，不写 C 盘。
"""

import ctypes
import os
import sys
import threading
from http.server import ThreadingHTTPServer

# pythonw（无控制台）下 sys.stdout / sys.stderr 为 None，
# 而 BaseHTTPRequestHandler 会写日志到 stderr，需要兜底否则首个请求即崩。
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

# ---- 必须在 import clr 之前以 STA 初始化 COM ----
COINIT_APARTMENTTHREADED = 0x2
_hr = ctypes.windll.ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)
if _hr not in (0, 1):  # S_OK / S_FALSE
    raise OSError(f"COM STA 初始化失败：0x{_hr & 0xFFFFFFFF:08X}")

import clr

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(PROJECT_ROOT, "venv", "Lib", "site-packages", "webview", "lib")

# WebView2Loader.dll 是原生 DLL，按架构把目录加到 PATH。
os.environ["Path"] = os.path.join(LIB, "x64") + ";" + os.environ["Path"]

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
clr.AddReference(os.path.join(LIB, "Microsoft.Web.WebView2.Core.dll"))
clr.AddReference(os.path.join(LIB, "Microsoft.Web.WebView2.WinForms.dll"))

import System.Windows.Forms as WinForms
from System import Uri
from System.Drawing import Size
from Microsoft.Web.WebView2.WinForms import WebView2, CoreWebView2CreationProperties

from app import find_port
from server import Handler

# 关掉 Edge/WebView2 的后台联网（更新检查、组件下载、遥测、同步等），
# 让桌面版在断网环境下也完全不发起任何对外连接。
# 这两个必须在创建 WebView2 环境之前设置，运行时才会读取。
OFFLINE_ARGS = " ".join([
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-sync",
    "--disable-domain-reliability",
    "--disable-features=OptimizationHints,MediaRouter",
    "--no-first-run",
    "--no-default-browser-check",
    # 把所有外部流量指向一个不存在的本地代理，等于让内核"断网"；
    # 同时放行 127.0.0.1，本机界面照常工作。
    # 这样即使内核内部有遥测/更新请求，也一个字节都发不出去。
    "--proxy-server=127.0.0.1:9",
    "--proxy-bypass-list=127.0.0.1;localhost",
])
os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = OFFLINE_ARGS


def main() -> int:
    # ---- 本地服务（后台线程）----
    port = find_port(8765)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/"

    # ---- 原生窗口 ----
    form = WinForms.Form()
    form.Text = "五线谱 → 简谱 · 本地工作台"
    form.Width = 1480
    form.Height = 920
    form.MinimumSize = Size(1080, 680)
    form.StartPosition = WinForms.FormStartPosition.CenterScreen

    props = CoreWebView2CreationProperties()
    props.UserDataFolder = os.path.join(PROJECT_ROOT, "workspace", "webview-profile")

    wv = WebView2()
    wv.CreationProperties = props
    wv.Dock = WinForms.DockStyle.Fill
    form.Controls.Add(wv)

    def on_ready(sender, args):
        if not args.IsSuccess:
            WinForms.MessageBox.Show(
                "WebView2 初始化失败：\n" + str(args.InitializationException),
                "启动失败",
            )
        else:
            settings = sender.CoreWebView2.Settings
            settings.AreDevToolsEnabled = False
            settings.IsStatusBarEnabled = False

    wv.CoreWebView2InitializationCompleted += on_ready
    wv.Source = Uri(url)

    WinForms.Application.Run(form)

    httpd.shutdown()
    httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
