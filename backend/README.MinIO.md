# MinIO 集成指南

本文档说明如何在AINovel项目中配置MinIO对象存储服务。MinIO是一个高性能的对象存储服务，用于存储和管理小说相关的图片、附件等文件。

## 前提条件

- 已配置好MinIO服务器
- 有MinIO访问凭证（Access Key和Secret Key）
- 已安装相关依赖：`minio==7.2.15` 和 `python-dotenv==1.1.0`

## 配置步骤

1. 在`backend`目录下，复制`.env.example`文件为`.env`文件：

```bash
cd /Users/harrison/myDocument/novelai/backend
cp .env.example .env
```

2. 在`.env`文件中，编辑MinIO配置部分，填入您的密码：

```
# MinIO配置
AINOVEL_MINIO_ENDPOINT=img.cosvast.cn
AINOVEL_MINIO_PORT=9000
AINOVEL_MINIO_ACCESS_KEY=harrison
AINOVEL_MINIO_SECRET_KEY=您的密码  # 修改这里
AINOVEL_MINIO_SECURE=True
AINOVEL_MINIO_PUBLIC_BUCKET=ainovel-public
AINOVEL_MINIO_PRIVATE_BUCKET=ainovel-private
```

3. 确保`backend/requirements.txt`中包含MinIO依赖：

```
minio==7.2.15
python-dotenv==1.1.0
```

如果没有，可以手动安装：

```bash
pip install minio==7.2.15 python-dotenv==1.1.0
```

## 存储策略

AINovel使用两个不同的存储桶来管理文件：

1. **公共存储桶** (`ainovel-public`):
   - 用于存储可公开访问的文件
   - 如小说封面、公开的参考图片等
   - 文件可以直接通过URL访问，无需认证

2. **私有存储桶** (`ainovel-private`):
   - 用于存储私有文件
   - 如用户未公开的笔记、草稿相关文件等
   - 文件通过预签名URL访问，有时间限制

## 使用方法

### 后端

MinIO服务已通过`MinioService`类封装，提供以下主要功能：

- 文件上传：`minio_service.upload_file()`
- 获取预签名URL：`minio_service.get_presigned_url()`
- 文件删除：`minio_service.delete_file()`
- 文件列表：`minio_service.list_files()`

通过API访问这些功能：

- `POST /api/v1/storage/upload` - 上传文件
- `GET /api/v1/storage/files` - 获取文件列表
- `DELETE /api/v1/storage/files/{file_path}` - 删除文件
- `GET /api/v1/storage/files/{file_path}/url` - 获取文件访问URL

### 前端

前端已集成文件上传和管理组件：

- `FileUploader` - 文件上传组件
- `FileBrowser` - 文件浏览器组件

访问`/workspace-new/MaterialsPage/StorageManager`页面使用存储管理功能。

## 故障排除

如果遇到MinIO连接问题：

1. 检查`.env`文件中的配置是否正确
2. 确认MinIO服务器是否在运行
3. 检查网络连接，确保服务器允许来自应用的请求
4. 查看应用日志中的MinIO相关错误信息

## 注意事项

- 默认文件大小限制为5MB
- 公共文件可直接通过URL访问，注意敏感信息安全
- 私有文件的预签名URL默认有效期为1小时，使用后应及时销毁
- 文件目录结构：`{用户ID}/{文件夹}/{文件名}`