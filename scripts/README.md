# 打包脚本说明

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

- **后端可执行文件**：`backend/dist/novelai-backend/novelai-backend`
- **Electron 安装包**：`frontend-electron/dist-electron/`
  - macOS: `AINovel Editor-1.0.0-arm64.dmg` 和 `.zip`
  - Windows: `.exe` 和 `.portable.exe`
  - Linux: `.AppImage` 和 `.deb`

### 依赖要求

- Node.js (v20+)
- pnpm (v10+)
- uv (Python 包管理器)
- PyInstaller (会自动安装)

### 注意事项

1. 首次运行会自动安装 PyInstaller（如果未安装）
2. 打包过程可能需要几分钟时间
3. macOS 打包需要开发者证书才能签名（可选）
4. 后端打包需要 Python 环境和所有依赖

## 📦 build-all.sh

**已废弃**：此脚本现在会调用 `build-electron.sh`。

保留此文件是为了向后兼容，建议直接使用 `build-electron.sh`。

