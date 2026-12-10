"""桌面启动器（Windows 安装包的入口，源码下也可用 `python -m app.launcher`）。

    MallAISearch.exe             启动服务并打开浏览器
    MallAISearch.exe --config    用记事本打开 .env 配置大模型
    MallAISearch.exe --ingest    从内置 Excel 重建商品库（改了 knowledge 词表后使用）
    MallAISearch.exe --no-browser --port 8000
"""
from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import threading
import webbrowser


def _free_port(host: str, preferred: int) -> int:
    for port in [preferred] + list(range(preferred + 1, preferred + 50)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return s.getsockname()[1]


def _open_file(path: str) -> None:
    if sys.platform.startswith("win"):
        subprocess.Popen(["notepad.exe", path])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-t", path])
    else:
        subprocess.Popen(["xdg-open", path])


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", line_buffering=True)
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="商城 AI 搜索")
    ap.add_argument("--port", type=int)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--config", action="store_true", help="打开 .env 配置文件")
    ap.add_argument("--ingest", action="store_true", help="重建商品库")
    a = ap.parse_args(argv)

    from .config import APP_HOME, settings

    if a.config:
        _open_file(str(APP_HOME / ".env"))
        print(f"配置文件：{APP_HOME / '.env'}（修改后重启程序生效）")
        return 0
    if a.ingest:
        from .ingest import build

        print(build())
        return 0

    import uvicorn

    from .main import app

    host = settings.host
    port = _free_port(host, a.port or settings.port)
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '') else host}:{port}/"
    llm = f"大模型：{settings.llm.model}" if settings.llm.enabled else "未配置大模型（规则模式）"
    print("=" * 56)
    print(" 商城 AI 搜索 已启动")
    print(f" 访问地址：{url}")
    print(f" {llm}")
    print(f" 配置文件：{APP_HOME / '.env'}")
    print(" 关闭本窗口即退出程序")
    print("=" * 56)
    if settings.open_browser and not a.no_browser and not os.environ.get("NO_BROWSER"):
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
