# 后端启动指南

## 🚀 推荐启动方式

**请始终使用启动脚本来启动后端服务，这样可以确保使用虚拟环境：**

```bash
cd backend
./start_backend.sh
```

## 📋 启动脚本功能

`start_backend.sh` 脚本会自动：

1. ✅ 检查虚拟环境是否存在，不存在则自动创建
2. ✅ 激活虚拟环境
3. ✅ 验证虚拟环境是否正确激活
4. ✅ 安装/更新项目依赖
5. ✅ 启动后端服务在端口 8000

## ⚠️ 重要提醒

- **不要直接运行 `python run.py` 或 `uvicorn` 命令**
- **始终使用 `./start_backend.sh` 启动脚本**
- 这样可以确保：
  - 使用虚拟环境隔离依赖
  - 避免系统包冲突
  - 保持开发环境一致性

## 🔧 手动启动（不推荐）

如果必须手动启动，请确保按以下步骤：

```bash
cd backend
source venv/bin/activate  # 必须先激活虚拟环境
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## 🐛 故障排除

如果启动脚本失败：

1. 检查是否有执行权限：`chmod +x start_backend.sh`
2. 检查Python版本：`python3 --version`
3. 删除虚拟环境重新创建：`rm -rf venv && ./start_backend.sh`

## 📝 开发规范

- 所有后端开发都应在虚拟环境中进行
- 新增依赖请更新 `requirements.txt`
- 使用启动脚本可以自动安装新依赖