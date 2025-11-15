---
trigger: model_decision
description: 
globs: 
---
# 环境变量(.env)文件修改规则

## 基本原则

在处理项目中的`.env`、`.env.local`、`.env.development`、`.env.production`等环境变量配置文件时，必须遵守以下规则：

1. **只允许增加新的配置项** - 可以添加新的环境变量
2. **允许修改已有配置项的值** - 可以更改现有环境变量的值
3. **严禁覆盖整个文件内容** - 不得替换或重写整个配置文件
4. **严禁删除已有的配置项** - 已存在的环境变量不得被删除

## 正确的修改方式

### 增加新配置项

```diff
# 现有配置
VITE_API_BASE_URL=http://localhost:8000

# 添加新配置
+VITE_NEW_FEATURE_FLAG=true
```

### 修改已有配置项

```diff
# 原配置
-VITE_API_BASE_URL=http://localhost:8000
# 修改配置值
+VITE_API_BASE_URL=http://localhost:3000
```

## 错误的修改方式

### 删除已有配置（禁止）

```diff
# 原配置
-VITE_API_BASE_URL=http://localhost:8000
# 不添加替代项（禁止这样做）
```

### 完全覆盖文件（禁止）

不要使用类似以下方式完全替换文件内容：
```
# 全新内容，忽略原有内容（禁止这样做）
VITE_NEW_CONFIG1=value1
VITE_NEW_CONFIG2=value2
```

## 注意事项

- 始终先读取当前文件内容，了解已有配置
- 确保理解每个环境变量的用途再进行修改
- 添加新变量时提供适当的注释说明用途
- 对安全敏感的设置（如API密钥），使用占位符值，不要提交真实凭据
