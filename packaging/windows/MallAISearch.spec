# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置。由 build_windows.ps1 调用：
#   pyinstaller packaging/windows/MallAISearch.spec --noconfirm --distpath build/dist --workpath build/work
# 运行前需要：frontend/dist（npm run build）和 backend/data/mall.db（python -m app.ingest）。
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent.parent
BACKEND = ROOT / "backend"

for need in (ROOT / "frontend" / "dist" / "index.html", BACKEND / "data" / "mall.db"):
    if not need.exists():
        raise SystemExit(f"缺少 {need}，请先构建前端并执行入库（build_windows.ps1 会自动完成）")

datas = [
    (str(ROOT / "frontend" / "dist"), "web"),
    (str(BACKEND / "knowledge"), "knowledge"),
    (str(BACKEND / "data" / "mall.db"), "data"),
    (str(BACKEND / ".env.example"), "."),
]
xlsx = ROOT / "北京商品数据-100.xlsx"
if xlsx.exists():
    # 用 ASCII 文件名打包，避免安装路径编码问题；config._default_xlsx 会找 source.xlsx
    import shutil
    staged = Path(workpath) / "source.xlsx"
    staged.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(xlsx, staged)
    datas.append((str(staged), "."))

hiddenimports = collect_submodules("uvicorn") + collect_submodules("app") + ["openpyxl", "numpy"]

icon = Path(SPECPATH) / "app.ico"

a = Analysis(
    [str(BACKEND / "run_app.py")],
    pathex=[str(BACKEND)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "pandas", "pytest", "IPython"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MallAISearch",
    console=True,  # 保留控制台窗口：显示访问地址，关闭窗口即退出
    icon=str(icon) if icon.exists() else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="MallAISearch")
