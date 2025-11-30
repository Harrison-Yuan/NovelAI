# .env 文件语法修复说明

## 问题

启动脚本在 `source .env` 时自动中断，原因是 `.env` 文件中包含特殊字符，导致 bash 解析错误。

## 修复的问题

### 1. JSON 数组格式

**问题**:
```bash
AINOVEL_CORS_ORIGINS=["http://localhost:5173", "http://127.0.0.1:5173"]
```

bash 会尝试执行方括号内的内容，导致错误。

**修复**:
```bash
AINOVEL_CORS_ORIGINS='["http://localhost:5173", "http://127.0.0.1:5173"]'
```

### 2. 日志格式中的 % 符号

**问题**:
```bash
AINOVEL_LOG_FORMAT=%(asctime)s - %(name)s - %(levelname)s - %(message)s
```

`%` 符号在 bash 中有特殊含义，需要用引号包裹。

**修复**:
```bash
AINOVEL_LOG_FORMAT='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
```

## .env 文件编写规范

### 需要引号包裹的情况

1. **包含空格的值**
   ```bash
   PROJECT_NAME="My Project"
   ```

2. **包含特殊字符的值**
   ```bash
   LOG_FORMAT='%(asctime)s - %(name)s - %(levelname)s'
   ```

3. **JSON 数组或对象**
   ```bash
   CORS_ORIGINS='["http://localhost:5173"]'
   ```

4. **包含 URL 的值（如果包含特殊字符）**
   ```bash
   REDIRECT_URI='https://example.com/callback'
   ```

### 不需要引号的情况

1. **简单的字符串值**
   ```bash
   ENV=development
   PORT=8887
   DEBUG=true
   ```

2. **数字值**
   ```bash
   MAX_CONNECTIONS=100
   ```

## 验证 .env 文件

使用以下命令验证 `.env` 文件语法：

```bash
bash -c 'set -e; source .env; echo "OK"'
```

如果输出 `OK`，说明语法正确。

## 相关文件

- `start.sh` - 启动脚本，已更新错误处理
- `env.example` - 环境变量示例文件

