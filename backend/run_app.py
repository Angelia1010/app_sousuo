"""PyInstaller 打包入口（不要用相对导入）。"""
import sys

from app.launcher import main

if __name__ == "__main__":
    sys.exit(main())
