"""启动本地应用：起服务 + 自动打开浏览器。

    python app.py
    python app.py --port 9000 --no-browser
"""

import argparse
import functools
import os
import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer

from server import Handler


def find_port(preferred: int) -> int:
    import socket
    for port in [preferred] + list(range(preferred + 1, preferred + 30)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("找不到可用端口")


def main() -> int:
    parser = argparse.ArgumentParser(description="五线谱转简谱本地应用")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    port = find_port(args.port)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"

    print("=" * 56)
    print("  五线谱 -> 简谱  本地应用已启动")
    print(f"  地址：{url}")
    print("  关闭本窗口即停止服务。所有数据只在本机，不联网。")
    print("=" * 56)

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
