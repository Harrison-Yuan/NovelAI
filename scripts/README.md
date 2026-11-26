# 打包脚本说明

## 仓库根目录的统一入口

在仓库根目录用 `pnpm` 调用；它们只是转发到下面这些同一份脚本。

| 命令 | 作用 |
|---|---|
| `pnpm setup` | 首次：`pnpm install`（frontend-electron）+ `uv sync`（backend） |
| `pnpm dev` | 后端 + Vite + Electron（Electron 负责后端的启动与退出清理） |
| `pnpm dev:nosandbox` | 同上；受限环境（虚拟机/远程桌面/容器）没有窗口时用 |
| `pnpm dev:frontend` | 只起前端，后端自己管 |
| `pnpm dev:backend` | 只起后端（`uvicorn --reload`） |
| `pnpm package` | 打当前平台安装包（调用 `build-electron.sh`） |
| `pnpm package:clean` | 先清旧构建再打 |
| `pnpm release -- --remote <url> [--push] [--release]` | 调用 `mirror_to_github.sh` 推镜像 + 打 tag，触发多平台交付（产物传到下载源，不再发 GitHub Release） |

Windows 上由 `scripts/run-bash.mjs` 自动寻找 Git Bash（`C:\Program Files\Git\bin\bash.exe`），
不需要把 bash 加进 PATH。发布脚本额外需要 `rsync`：装了 MSYS2 后
（`winget install --id MSYS2.MSYS2 -e`，再 `C:\msys64\usr\bin\pacman.exe -S --needed rsync`），
启动器会自动把 MSYS2 的 rsync 挂进 PATH。

## 📦 build-electron.sh

一键打包 Electron 项目安装包的完整脚本。

### 功能

1. **检查依赖**：自动检查 Node.js、pnpm、uv、PyInstaller 等必要工具
2. **打包后端**：使用 PyInstaller 将 Python 后端打包为可执行文件
3. **构建前端**：编译 TypeScript 和构建 Vite 前端
4. **打包 Electron**：使用 electron-builder 生成安装包

### 使用方法

```bash
# 基本用法
./scripts/build-electron.sh

# 清理旧构建后重新打包
./scripts/build-electron.sh --clean
# 或
./scripts/build-electron.sh -c
```

### 输出

- **后端可执行文件**：`backend/dist/novelai-backend/novelai-backend`（Windows 上是 `novelai-backend.exe`）
- **Electron 安装包**：`frontend-electron/dist-electron/`
  - macOS: `NovelAI-<版本>-mac-arm64.zip` / `.dmg`（Apple 芯片）与 `-mac-x64`（Intel）；
    CI 上有两台真机各产一个架构
  - Windows: `NovelAI-Setup-<版本>-win-x64.exe` 与 `NovelAI-Portable-<版本>-win-x64.exe`
  - Linux: `NovelAI-<版本>-linux-x86_64.AppImage` 与 `NovelAI-<版本>-linux-amd64.deb`
    —— CI 在 `ubuntu-latest` 上原生出包（本机是 mac 时打不出来）
    ⚠️ `artifactName` 里那一个 `${arch}` **按 target 各自展开**：AppImage 念 `x86_64`、
    deb 念 `amd64`（两种包管理器各自的架构名）。上一条 096103de6 撤 Linux 后这一格没有靶子，
    所以原先写的 `linux-x64` 两个都对不上；v1.0.9 是真名字的唯一产地
    （Release 上的 `NovelAI-1.0.9-linux-x86_64.AppImage` 与打包日志里的
    `target=deb …/NovelAI-1.0.9-linux-amd64.deb`）
  - 产物的文件名与数量由 `frontend-electron/package.json` 的 `build.<平台>.target` 决定，
    脚本会拿本次产出与它对账（见下面"注意事项"第 3 条之外的 `reconcile_artifacts`）

### 依赖要求

- Node.js (v20+)
- **pnpm 9.7.0**（`frontend-electron/package.json` 的 `packageManager` 钉死了它；
  原先这里写"v10+"是过期的，而 v9/v10 对 `pnpm-workspace.yaml` 的要求不一样——
  v9 遇到缺 `packages:` 的 workspace 文件会让**任何** `pnpm run …` 直接失败）
- uv (Python 包管理器)
- PyInstaller（dev 依赖组里已声明，`uv sync` 会装；**别用 `uv pip install` 手工装**，
  下一次 `uv sync` 会把它剪掉）

### 注意事项

1. **一开头会先跑发布门禁**（`scripts/release_gate.py`：lint 台账对账 + `uv lock --check` +
   后端全套测试 + `tsc --noEmit` + 前端纯函数测试）。**红则不产出任何文件**，且**没有跳过开关**——
   想发包就得先把检查跑绿。只想过 lint 可以对 `release_gate.py` 单独传 `--lint-only`（调试用，
   打包路径不走它）。
2. 首次运行会自动安装 PyInstaller（如果未安装）
3. 打包过程可能需要几分钟时间（门禁本身约 2–3 分钟）
4. **macOS 签名不是"可选"的**（原先这句是错的，实测于 2026-10-15）：没有 Developer ID 证书时
   `electron-builder` **静默跳过签名**、照样出产物，产出的只有 Electron 自带的 adhoc 签名，
   `spctl -a` 直接判死 ⇒ 别人下载后双击打不开。**能打包 ≠ 能交付。**
5. **每个平台/架构都要在对应的真机上打**：后端由 PyInstaller 现场产出、**不能交叉编译**，
   所以在 Intel 机器上打 `--arm64` 会得到"壳是 arm64、后端是 x86_64"的包（用户侧只能靠 Rosetta 跑）。
   CI 的 `release.yml` 就是这个形状：Windows / macOS Intel / macOS Apple 芯片 / Linux 各一台 runner。
6. 后端打包需要 Python 环境和所有依赖（`backend/.venv`，`uv sync` 会读库里的 `uv.lock`）

## 📦 build-all.sh

**已废弃**：此脚本现在会调用 `build-electron.sh`。

保留此文件是为了向后兼容，建议直接使用 `build-electron.sh`。

