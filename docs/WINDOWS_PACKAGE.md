# Windows 一键打包安装包

把前端页面、后端服务、商品库一起打成一个 Windows 安装包（`setup.exe`）。安装后双击桌面图标即可使用，不需要另装 Python 或 Node。

## 一、一键打包

在一台 Windows 10/11 电脑上：

1. 安装 [Python 3.10+](https://www.python.org/downloads/)（安装时勾选 **Add python.exe to PATH**）和 [Node.js 18+](https://nodejs.org/)。
2. 双击 `packaging\windows\build_windows.bat`。

或者在 PowerShell 里执行：

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build_windows.ps1 -Version 0.1.0 -SmokeTest
```

脚本会依次完成：创建打包用虚拟环境并安装依赖 → 构建前端 → Excel 入库 → PyInstaller 打包 → 生成绿色版 zip →（可选）冒烟测试 → Inno Setup 生成安装包。**Inno Setup 6 是可选的**：只有装了它才会额外生成 `setup.exe` 安装包；没装时脚本只出免安装绿色版 zip，解压后双击 `MallAISearch.exe` 就能用，功能完全一样。需要安装包时，从 <https://jrsoftware.org/isdl.php> 下载安装 Inno Setup 6 后重跑即可（脚本不会自动下载）。

| 参数 | 作用 |
|---|---|
| `-Version 0.2.0` | 安装包版本号，默认 0.1.0 |
| `-SmokeTest` | 打包后启动程序，检查首页、`/api/health`、需求搜索都正常 |
| `-SkipInstaller` | 只出绿色版，不生成 setup.exe |

产物：

| 文件 | 说明 |
|---|---|
| `build\installer\MallAISearch-Setup-<版本>.exe` | 安装包（需已安装 Inno Setup 6） |
| `build\MallAISearch-<版本>-portable.zip` | 免安装绿色版，解压后运行 `MallAISearch.exe` |

## 二、没有 Windows 电脑：用 GitHub 自动打包

仓库里的 `.github/workflows/windows-installer.yml` 会在 GitHub 的 Windows 机器上跑同一个打包脚本（含冒烟测试）：

- 每次推送到 PR 或 main 自动运行；
- 也可以在 GitHub 仓库的 **Actions → Windows 安装包 → Run workflow** 手动运行，并填写版本号。

运行完成后，在该次运行页面底部的 **Artifacts** 里下载 `MallAISearch-windows`（内含安装包和绿色版，保留 30 天）。

**发布到 Releases（长期有效）**：

1. 打开仓库 **Releases → Draft a new release**；
2. **Choose a tag** 里输入新标签，如 `v0.1.0`，选 “Create new tag on publish”；**Target** 选要打包的分支（合并前选 `claude/project-thread-3qjd9s`，合并后选 `main`）；
3. 标题随意，正文可粘贴 [安装使用说明.md](安装使用说明.md)，点 **Publish release**。

发布后工作流会自动打包，约 10 分钟后安装包和绿色版会出现在这个 Release 的附件里。版本号取自标签（`v0.1.0` → `0.1.0`）。

## 三、安装和使用

1. 双击 `MallAISearch-Setup-<版本>.exe`。默认安装到当前用户，不需要管理员权限。
   - 安装包没有代码签名，Windows 可能弹出“Windows 已保护你的电脑”，点 **更多信息 → 仍要运行**。
2. 安装完成后，从桌面或开始菜单打开 **商城AI搜索**：会弹出一个黑色窗口显示访问地址，并自动打开浏览器。**关闭黑色窗口即退出程序。**
3. 默认端口 8000，被占用时会自动换一个，以窗口里显示的地址为准。

开始菜单里还有：

| 快捷方式 | 作用 |
|---|---|
| 配置大模型 | 用记事本打开配置文件，填写 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` 后保存，**重启程序生效** |
| 重建商品库 | 修改了知识词表或补贴规则后，重新从内置 Excel 入库 |

### 文件位置

| 内容 | 位置 |
|---|---|
| 程序 | `%LOCALAPPDATA%\Programs\MallAISearch\`（为所有用户安装时在 `C:\Program Files\MallAISearch\`） |
| 配置文件 `.env` | `%LOCALAPPDATA%\MallAISearch\.env` |
| 商品库 | `%LOCALAPPDATA%\MallAISearch\data\mall.db` |
| 知识词表、补贴规则 | `%LOCALAPPDATA%\MallAISearch\knowledge\` |

首次启动时，程序会把默认配置、词表和预建的商品库复制到用户目录。卸载时会**保留**这个目录，重装后配置不丢；要彻底清除，手动删除 `%LOCALAPPDATA%\MallAISearch`。

### 命令行参数

```
MallAISearch.exe                启动并打开浏览器
MallAISearch.exe --port 9000    指定端口
MallAISearch.exe --no-browser   不自动打开浏览器
MallAISearch.exe --config       打开配置文件
MallAISearch.exe --ingest       重建商品库
```

## 四、安装后验证

1. 打开程序，浏览器显示首页，右上角显示“未配置大模型 · 规则模式”。
2. 按 [TESTING.md](TESTING.md) 第 5 节的手工场景测试。
3. 用“配置大模型”填好模型，重启程序，首页右上角变为“大模型：模型名”。

## 五、常见问题

| 现象 | 处理 |
|---|---|
| `npm ci` 报 `EPERM: operation not permitted, unlink ...node_modules...` | node_modules 里的文件被占用。脚本会自动结束本项目的 node 进程（如开着的 `npm run dev`）并重试删除；仍失败时按提示关闭编辑器、结束 node.exe、让杀毒软件放行后重试。依赖没变时脚本会跳过 `npm ci` |
| 项目放在中文路径下 | 已支持（GitHub 上的打包就是在 `app-搜索` 目录下跑的）；遇到路径相关的奇怪错误时可移到纯英文路径再试 |
| 双击 bat 后提示找不到 python / npm | 安装后重新打开窗口；安装 Python 时没勾选 PATH 的话需要重装并勾选 |
| 打包时 pip 或 npm 下载很慢 | 设置国内镜像，如 `pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple`、`npm config set registry https://registry.npmmirror.com` |
| 杀毒软件拦截 `MallAISearch.exe` | PyInstaller 打包的程序偶尔被误报，把安装目录加入信任 |
| 浏览器没有自动打开 | 手动访问黑色窗口里显示的地址 |
