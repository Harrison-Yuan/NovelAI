# 配置管理方案

本文档说明如何统一管理多个服务的鉴权配置。

## 配置原则

1. **统一密钥**：所有服务必须使用相同的 `AINOVEL_SECRET_KEY`
2. **环境隔离**：不同环境（开发/测试/生产）使用不同的密钥
3. **安全优先**：密钥不提交到代码仓库
4. **易于管理**：提供多种配置管理方式

## 配置方式

### 方式一：环境变量（推荐）

#### 开发环境

```bash
# .env 文件（每个服务目录）
AINOVEL_SECRET_KEY=dev-secret-key-123
AINOVEL_ALGORITHM=HS256
ENV=development
```

#### 生产环境

使用 Docker/Kubernetes 环境变量：

```yaml
# docker-compose.yml
services:
  auth-service:
    environment:
      - AINOVEL_SECRET_KEY=${AINOVEL_SECRET_KEY}
  
  backend-service:
    environment:
      - AINOVEL_SECRET_KEY=${AINOVEL_SECRET_KEY}  # 共享密钥
```

### 方式二：Docker Secrets（生产环境推荐）

```yaml
# docker-compose.yml
services:
  auth-service:
    secrets:
      - auth_secret_key
    environment:
      - AINOVEL_SECRET_KEY_FILE=/run/secrets/auth_secret_key

secrets:
  auth_secret_key:
    file: ./secrets/secret_key.txt
```

### 方式三：Kubernetes Secrets

```yaml
# k8s/secret.yaml
apiVersion: v1
kind: Secret
metadata:
  name: auth-config
type: Opaque
stringData:
  AINOVEL_SECRET_KEY: your-secret-key
  AINOVEL_ALGORITHM: HS256

---
# k8s/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: my-service
spec:
  template:
    spec:
      containers:
      - name: my-service
        envFrom:
        - secretRef:
            name: auth-config  # 引用共享密钥
```

### 方式四：配置中心（大规模部署）

#### Consul

```python
import consul

client = consul.Consul()

# 获取配置
_, config = client.kv.get('ainovel/auth/secret_key')
secret_key = config['Value'].decode('utf-8')
```

#### AWS Secrets Manager

```python
import boto3

secrets_client = boto3.client('secretsmanager')
response = secrets_client.get_secret_value(SecretId='ainovel/auth/secret_key')
secret_key = response['SecretString']
```

## 配置同步方案

### 方案一：共享配置文件

```bash
# shared-config/.env
AINOVEL_SECRET_KEY=shared-secret-key
AINOVEL_ALGORITHM=HS256

# 各服务通过符号链接引用
ln -s ../shared-config/.env .env
```

### 方案二：配置脚本

```bash
#!/bin/bash
# sync-config.sh

SECRET_KEY="your-secret-key"

# 同步到所有服务
for service in auth-service backend-service service-a service-b; do
  echo "AINOVEL_SECRET_KEY=$SECRET_KEY" > "$service/.env"
done
```

### 方案三：CI/CD 注入

```yaml
# .gitlab-ci.yml
variables:
  AINOVEL_SECRET_KEY: $CI_AUTH_SECRET_KEY  # 从 CI 变量获取

deploy:
  script:
    - echo "AINOVEL_SECRET_KEY=$AINOVEL_SECRET_KEY" > .env
    - docker-compose up -d
```

## 密钥轮换

### 步骤

1. **生成新密钥**
   ```bash
   openssl rand -hex 32
   ```

2. **更新配置**（所有服务）
   ```bash
   # 更新 .env 或配置中心
   AINOVEL_SECRET_KEY=new-secret-key
   ```

3. **滚动重启服务**
   ```bash
   # 先重启 auth-service
   docker-compose restart auth-service
   
   # 等待新 token 生成后，再重启其他服务
   docker-compose restart backend-service service-a
   ```

4. **验证**
   - 新 token 可以正常验证
   - 旧 token 在过期前仍可使用（或立即失效，取决于实现）

## 配置验证

### 验证脚本

```python
# verify_config.py
import os
import jwt
from dotenv import load_dotenv

load_dotenv()

secret_key = os.getenv("AINOVEL_SECRET_KEY")
algorithm = os.getenv("AINOVEL_ALGORITHM", "HS256")

if not secret_key:
    print("❌ AINOVEL_SECRET_KEY 未设置")
    exit(1)

# 测试 token 生成和验证
test_payload = {"sub": "test01", "exp": 9999999999}
token = jwt.encode(test_payload, secret_key, algorithm=algorithm)
decoded = jwt.decode(token, secret_key, algorithms=[algorithm])

if decoded["sub"] == "test01":
    print("✅ 配置验证成功")
else:
    print("❌ 配置验证失败")
```

## 最佳实践

1. **密钥管理**
   - 使用密钥管理服务（AWS Secrets Manager、HashiCorp Vault）
   - 定期轮换密钥（建议每 90 天）
   - 不同环境使用不同密钥

2. **配置同步**
   - 使用配置中心统一管理
   - 避免手动复制配置
   - 使用 CI/CD 自动注入

3. **安全措施**
   - 密钥不提交到代码仓库
   - 使用 `.gitignore` 排除 `.env` 文件
   - 限制密钥访问权限

4. **监控和审计**
   - 记录配置变更
   - 监控认证失败率
   - 定期审查配置

## 故障排查

### 问题：Token 验证失败

**检查清单**：
1. ✅ `AINOVEL_SECRET_KEY` 是否在所有服务中一致
2. ✅ `AINOVEL_ALGORITHM` 是否一致
3. ✅ 环境变量是否正确加载
4. ✅ Token 是否过期

### 问题：配置未生效

**检查清单**：
1. ✅ `.env` 文件是否存在且格式正确
2. ✅ 环境变量是否在应用启动前加载
3. ✅ Docker/Kubernetes 环境变量是否正确注入
4. ✅ 应用是否重启以加载新配置

