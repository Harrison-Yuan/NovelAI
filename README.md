# 📚 NovelAI - AI 小说创作助手

一个基于 AI 的智能小说创作辅助系统，帮助作者进行创意构思、内容生成和文本润色。

---

## 🚀 快速开始

```bash
# 启动后端
cd backend
./start-dev.sh

# 启动前端（新终端）
cd frontend-electron
npm run dev
```

详细说明请查看 **[docs/快速开始.md](./docs/快速开始.md)**

---

## 📖 文档

所有项目文档位于 **[docs/](./docs/)** 目录：

- **[快速开始](./docs/快速开始.md)** - 快速上手指南
- **[最终报告](./docs/最终报告.md)** - SSE 事件流修复完整报告
- **[Token统计修复完成](./docs/Token统计修复完成.md)** - Token 统计优化报告
- **[提交清单](./docs/提交清单.md)** - 代码提交检查清单

更多文档请查看 **[docs/README.md](./docs/README.md)**

---

## 🏗️ 项目结构

```
novelai/
├── backend/              # 后端服务（Python + FastAPI）
├── frontend-electron/    # 前端应用（React + Electron）
├── docs/                 # 📚 项目文档（所有文档统一存放）
└── test_fixes.sh        # 自动化测试脚本
```

---

## 🧪 测试

```bash
# 运行自动化测试
./test_fixes.sh
```

---

## 📝 文档规范

- ✅ 所有新文档统一放在 `docs/` 目录
- ✅ 使用中文文件名
- ✅ 更新文档后记得更新 `docs/README.md` 索引

---

## 🔗 相关链接

- [文档索引](./docs/README.md)
- [后端文档](./docs/backend/)
- [前端文档](./docs/frontend/)

---

**最后更新**: 2026-01-25

