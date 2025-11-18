# 作品封面上传功能 - 安装和使用指南

## 功能概述

实现了作品封面的上传、显示和删除功能，使用 MinIO 作为对象存储服务。

### 核心特性

- ✅ 支持右键菜单和按钮两种方式编辑封面
- ✅ 支持 JPG、PNG、WebP 格式
- ✅ 文件大小限制 5MB
- ✅ 实时预览
- ✅ 自动删除旧封面
- ✅ 完整的用户隔离和权限验证
- ✅ MinIO 对象存储

## 安装步骤

### 1. 后端设置

#### 1.1 运行数据库迁移

```bash
cd backend
uv run alembic upgrade head
```

这会在 `works` 表中添加 `cover_image` 字段。

#### 1.2 确认 MinIO 配置

检查 `/backend/.env` 文件，确保 MinIO 配置正确：

```env
# MinIO 配置
AINOVEL_MINIO_ENDPOINT=img.cosvast.cn
AINOVEL_MINIO_PORT=9000
AINOVEL_MINIO_ACCESS_KEY=harrison
AINOVEL_MINIO_SECRET_KEY=your_secret_key
AINOVEL_MINIO_SECURE=True
AINOVEL_MINIO_PUBLIC_BUCKET=ainovel-public
AINOVEL_MINIO_PRIVATE_BUCKET=ainovel-private
```

#### 1.3 重启后端服务

```bash
cd backend
./start-dev.sh
```

### 2. 前端设置

#### 2.1 安装依赖（如果缺少）

```bash
cd frontend-electron

# 安装 Radix UI Context Menu（用于右键菜单）
npm install @radix-ui/react-context-menu

# 如果缺少 Dialog 组件
npm install @radix-ui/react-dialog
```

#### 2.2 重启前端服务

```bash
npm run dev
```

## 使用方法

### 方式一：右键菜单（推荐）

1. 在作品列表页面，右键点击任意作品卡片
2. 自动打开封面上传对话框
3. 点击"选择图片"按钮选择封面文件
4. 预览无误后点击"上传封面"

### 方式二：编辑按钮

1. 鼠标悬停在作品卡片上
2. 点击右上角的蓝色"编辑封面"按钮（图片图标）
3. 在对话框中选择并上传封面

### 删除封面

1. 打开封面上传对话框
2. 如果作品已有封面，会显示"删除封面"按钮
3. 点击即可删除当前封面

## API 端点

### 上传封面

```http
POST /api/works/{work_id}/cover
Content-Type: multipart/form-data
Authorization: Bearer {token}

Body:
- file: 图片文件
```

**响应示例：**
```json
{
  "success": true,
  "message": "封面上传成功",
  "data": {
    "cover_url": "https://img.cosvast.cn/ainovel-public/user_1/covers/GnFTBq_cover.jpg",
    "work_id": "GnFTBq"
  }
}
```

### 删除封面

```http
DELETE /api/works/{work_id}/cover
Authorization: Bearer {token}
```

**响应示例：**
```json
{
  "success": true,
  "message": "封面删除成功",
  "data": {
    "work_id": "GnFTBq"
  }
}
```

## 文件结构

### 后端文件

```
backend/
├── app/
│   ├── models/__init__.py                    # Work 模型（添加 cover_image 字段）
│   ├── services/minio_service.py             # MinIO 服务（已存在）
│   └── api/endpoints/works.py                # 封面上传/删除 API
└── alembic/versions/
    └── add_work_cover_image.py               # 数据库迁移文件
```

### 前端文件

```
frontend-electron/
└── src/
    ├── components/
    │   ├── dialogs/
    │   │   └── UploadCoverDialog.tsx         # 封面上传对话框
    │   ├── pages/
    │   │   └── HomePage.tsx                  # 作品列表页（集成封面功能）
    │   └── ui/
    │       └── context-menu.tsx              # 右键菜单组件（可选）
```

## 存储路径规则

封面图片存储在 MinIO 的公共存储桶中，路径格式：

```
{bucket}/user_{user_id}/covers/{work_id}_{filename}
```

示例：
```
ainovel-public/user_1/covers/GnFTBq_my-cover.jpg
```

## 安全特性

### 用户隔离

- ✅ 每个用户的文件存储在独立路径 `user_{user_id}/`
- ✅ API 验证作品所有权，防止越权访问
- ✅ 上传时自动关联用户 ID

### 文件验证

- ✅ 文件类型白名单：`image/jpeg`, `image/jpg`, `image/png`, `image/webp`
- ✅ 文件大小限制：最大 5MB
- ✅ 自动删除旧封面，防止存储浪费

### 权限控制

- ✅ 需要 JWT 认证
- ✅ 只能上传/删除自己的作品封面
- ✅ 公共存储桶允许匿名读取（用于显示封面）

## 故障排查

### 1. 上传失败："文件上传失败"

**可能原因：**
- MinIO 服务未启动或配置错误
- 网络连接问题
- 文件大小超过限制

**解决方法：**
```bash
# 检查 MinIO 配置
cat backend/.env | grep MINIO

# 测试 MinIO 连接
curl https://img.cosvast.cn/minio/health/live
```

### 2. 封面不显示

**可能原因：**
- MinIO 公共存储桶策略未设置
- CORS 配置问题
- URL 格式错误

**解决方法：**
```bash
# 检查存储桶策略
mc policy get myminio/ainovel-public

# 应该返回 "download" 或包含 GetObject 权限
```

### 3. 数据库迁移失败

**可能原因：**
- 数据库连接问题
- 迁移文件冲突

**解决方法：**
```bash
# 查看当前迁移状态
cd backend
uv run alembic current

# 如果有问题，回滚后重新迁移
uv run alembic downgrade -1
uv run alembic upgrade head
```

## 性能优化建议

### 1. CDN 加速

如果封面访问量大，建议在 MinIO 前面配置 CDN：

```
用户浏览器 → CDN → MinIO
```

### 2. 图片压缩

前端上传前可以添加图片压缩：

```typescript
// 使用 browser-image-compression
import imageCompression from 'browser-image-compression';

const compressedFile = await imageCompression(file, {
  maxSizeMB: 1,
  maxWidthOrHeight: 1920
});
```

### 3. 缩略图生成

可以在后端生成多种尺寸的缩略图：

```python
# 使用 Pillow
from PIL import Image

def create_thumbnail(image_path, sizes=[200, 400, 800]):
    img = Image.open(image_path)
    for size in sizes:
        img.thumbnail((size, size))
        img.save(f"{image_path}_{size}.jpg")
```

## 后续扩展

### 可能的功能增强

1. **图片裁剪**：上传前允许用户裁剪图片
2. **AI 生成封面**：集成 DALL-E 或 Stable Diffusion
3. **封面模板**：提供预设的封面模板
4. **批量上传**：支持一次上传多个作品的封面
5. **封面历史**：保留封面的历史版本

## 相关文档

- [MinIO 服务配置](./backend/app/services/minio_service.py)
- [用户数据隔离规范](./.windsurf/rules/ainovel-data-isolation-rules.md)
- [API 接口规范](./.windsurf/rules/backend-api-structure.md)

## 支持

如有问题，请查看：
- 后端日志：`backend/logs/`
- 前端控制台：浏览器开发者工具
- MinIO 日志：MinIO 服务器日志
