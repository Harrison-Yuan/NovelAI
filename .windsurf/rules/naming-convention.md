---
trigger: model_decision
description: 
globs: 
---
# 文件和目录命名规范：小驼峰命名法

本项目中，前端和后端的所有文件和目录均**统一使用小驼峰命名法(camelCase)**命名，以保持一致性和可读性。

## 什么是小驼峰命名法

小驼峰命名法是指：
- 第一个单词首字母小写
- 后续单词首字母大写
- 单词之间不使用分隔符（如下划线或连字符）

例如：`userService.ts`, `authMiddleware.py`, `dataModels`

## 前端命名规范

### 目录命名
- 功能模块目录：`userAuth`, `workSpace`, `dataModels`
- 组件目录：`commonComponents`, `formElements`, `layoutComponents`

### 文件命名
- 组件文件：`loginForm.tsx`, `userProfile.tsx`, `workCard.tsx`
- 工具文件：`apiClient.ts`, `formatUtils.ts`, `dateHelpers.ts`
- 样式文件：`mainStyles.css`, `themeColors.css`
- 配置文件：`viteConfig.ts`, `routeConfig.ts`

## 后端命名规范

### 目录命名
- API端点目录：`apiEndpoints`, `authRoutes`
- 服务目录：`userServices`, `workServices`, `fileServices`
- 工具目录：`dbUtils`, `securityUtils`

### 文件命名
- 控制器文件：`userController.py`, `workController.py`
- 模型文件：`userModel.py`, `workModel.py`
- 服务文件：`authService.py`, `emailService.py`
- 中间件文件：`authMiddleware.py`, `loggingMiddleware.py`

## 例外情况

以下情况可以例外：
1. 特定框架要求的文件名（如`vite.config.js`, `package.json`）
2. 常见的配置文件（如`.gitignore`, `.env`）
3. 标准化的文件名（如`README.md`, `LICENSE`）
4. 第三方库或工具强制要求的命名格式

## 建议的重命名工具

如需将现有文件重命名为符合规范的形式，可使用：
- VS Code 的重命名功能（F2）
- 批量重命名工具如 [rename](mdc:https:/github.com/ap/rename)
- Git 命令 `git mv oldName.ext newName.ext`

## 注意事项

- 重命名文件时需同步修改所有相关导入语句
- 提交前确保所有引用路径已更新
- 使用 ESLint/Prettier 等工具帮助保持一致的命名风格

遵循统一的命名规范可以提高代码可读性，减少团队协作中的混淆，并使项目结构更加清晰。
