# NovelAI 项目文档

本目录包含 NovelAI 项目的所有文档，按模块分类组织。

## 📁 文档结构

### 产品文档 (`product/`)
- [产品文档](product/产品文档.md) - 产品功能和需求说明
- [Prompt 文档](product/prompt.md) - 英文提示词文档
- [Prompt 中文文档](product/prompt_zh.md) - 中文提示词文档

### 后端文档 (`backend/`)

#### 架构设计 (`backend/architecture/`)
- [游标架构分析](backend/architecture/CURSOR_ARCHITECTURE_ANALYSIS.md)
- [文件存储设计](backend/architecture/FILE_BASED_STORAGE_DESIGN.md)
- [无限循环分析](backend/architecture/INFINITE_LOOP_ANALYSIS.md)
- [智能任务分解](backend/architecture/INTELLIGENT_TASK_DECOMPOSITION.md)
- [NST 和索引架构](backend/architecture/NST_AND_INDEX_ARCHITECTURE.md)
- [作品创建与索引流程](backend/architecture/作品创建与索引流程.md)
- [索引时机和策略](backend/architecture/索引时机和策略.md)
- [索引设计](backend/architecture/索引设计.md)
- [使用图产生脏数据处理方案](backend/architecture/使用图产生脏数据处理方案.md)
- [地点实体的处理逻辑](backend/architecture/地点实体的处logic.md)
- [提取逻辑](backend/architecture/提取逻辑.md)

#### 迁移文档 (`backend/migration/`)
- [认证迁移清理](backend/migration/AUTH_MIGRATION_CLEANUP.md)
- [认证迁移摘要](backend/migration/AUTH_MIGRATION_SUMMARY.md)
- [认证服务集成](backend/migration/AUTH_SERVICE_INTEGRATION.md)
- [认证服务集成完成](backend/migration/AUTH_SERVICE_INTEGRATION_COMPLETE.md)
- [迁移完成](backend/migration/MIGRATION_COMPLETE.md)
- [Token 用户迁移](backend/migration/TOKEN_USER_MIGRATION.md)
- [用户 ID 迁移到 UUID](backend/migration/USER_ID_MIGRATION_TO_UUID.md)
- [桌面应用迁移计划](backend/migration/DESKTOP_MIGRATION_PLAN.md)

#### 部署文档 (`backend/deployment/`)
- [微信登录生产环境部署指南](backend/deployment/微信登录生产环境部署指南.md)
- [微信登录验证检查报告](backend/deployment/微信登录验证检查报告.md)
- [Token 401 调试](backend/deployment/DEBUG_TOKEN_401.md)

#### 使用指南 (`backend/guides/`)
- [三阶段提取快速开始](backend/guides/QUICK_START_三阶段提取.md)

### 前端文档 (`frontend/`)
- [开发文档](frontend/DEVELOPMENT.md)
- [TabBar 测试](frontend/TABBAR_TEST.md)
- [Token 问题检查](frontend/check-token-issue.md)

### 认证服务文档 (`auth-service/`)
- [快速开始](auth-service/QUICK_START.md)
- [部署说明](auth-service/部署说明.md)

## 📝 各模块 README

各子项目的 README.md 保留在原位置：
- [后端 README](../backend/README.md)
- [前端 README](../frontend-electron/README.md)
- [认证服务 README](../auth-service/README.md)

## 🔄 文档更新

如需添加或更新文档，请遵循以下规则：
1. 技术文档放在对应模块的子目录中
2. 产品相关文档放在 `product/` 目录
3. 保持文档命名清晰，使用有意义的文件名
4. 更新本 README 文件以包含新文档的链接
