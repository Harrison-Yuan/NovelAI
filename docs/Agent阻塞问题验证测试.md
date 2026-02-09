# Agent 阻塞问题验证测试

## 测试目的

验证当前的 SSE + 后台任务方案是否真的解决了阻塞问题。

## 测试场景

### 场景 1：Agent 执行期间调用其他 API

**步骤**：
1. 发起 Agent 请求（如"生成第 1 章"）
2. 在 Agent 执行期间（不等待完成），立即调用其他 API
3. 观察其他 API 的响应时间

**测试脚本**：

```bash
# 终端 1：启动 Agent 任务
curl -X POST http://localhost:8000/api/agent/chat \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "生成第1章",
    "session_id": "test_session_1",
    "context": {"work_id": "work_123"}
  }'

# 终端 2：立即调用其他 API（不等待 Agent 完成）
time curl -X GET http://localhost:8000/api/chapters/list?work_id=work_123 \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**预期结果**：
- ✅ 其他 API 立即响应（< 100ms）
- ✅ 不受 Agent 执行影响

**失败标准**：
- ❌ 其他 API 响应时间 > 1 秒
- ❌ 其他 API 超时或报错

---

### 场景 2：多个并发 Agent 请求

**步骤**：
1. 同时发起 5 个 Agent 请求
2. 观察服务器资源占用
3. 验证所有请求是否正常完成

**测试脚本**：

```bash
# 并发发起 5 个 Agent 请求
for i in {1..5}; do
  curl -X POST http://localhost:8000/api/agent/chat \
    -H "Authorization: Bearer YOUR_TOKEN" \
    -H "Content-Type: application/json" \
    -d "{
      \"message\": \"生成第${i}章\",
      \"session_id\": \"test_session_${i}\",
      \"context\": {\"work_id\": \"work_123\"}
    }" &
done

# 等待所有请求完成
wait

echo "所有请求已完成"
```

**预期结果**：
- ✅ 所有请求立即返回 SSE 连接
- ✅ 5 个 Agent 任务并发执行
- ✅ 服务器 CPU/内存占用合理
- ✅ 所有任务正常完成

**失败标准**：
- ❌ 请求排队等待
- ❌ 服务器资源耗尽
- ❌ 部分任务失败

---

### 场景 3：Agent 执行期间的其他 API 压力测试

**步骤**：
1. 启动一个长时间的 Agent 任务（如生成 5000 字章节）
2. 在执行期间，持续调用其他 API（每秒 10 次）
3. 观察其他 API 的响应时间分布

**测试脚本**：

```bash
# 终端 1：启动长时间 Agent 任务
curl -X POST http://localhost:8000/api/agent/chat \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "生成第1章，要求5000字",
    "session_id": "test_session_long",
    "context": {"work_id": "work_123"}
  }'

# 终端 2：压力测试其他 API
for i in {1..100}; do
  time curl -X GET http://localhost:8000/api/chapters/list?work_id=work_123 \
    -H "Authorization: Bearer YOUR_TOKEN" \
    2>&1 | grep real
  sleep 0.1
done
```

**预期结果**：
- ✅ 所有 API 请求响应时间稳定（< 200ms）
- ✅ 没有超时或错误
- ✅ 响应时间不随 Agent 执行时间增长

**失败标准**：
- ❌ 响应时间逐渐增加
- ❌ 出现超时或 503 错误
- ❌ 响应时间波动大（> 1 秒）

---

## 监控指标

### 1. 服务器资源

```bash
# 监控 CPU 和内存
top -pid $(pgrep -f "uvicorn")

# 或使用 htop
htop -p $(pgrep -f "uvicorn")
```

**关注指标**：
- CPU 使用率
- 内存使用量
- 协程数量

### 2. 后端日志

```bash
# 查看后端日志
tail -f backend/logs/app.log | grep -E "(Agent|API|阻塞)"
```

**关注日志**：
- Agent 任务提交时间
- 其他 API 响应时间
- 是否有阻塞警告

### 3. 网络连接

```bash
# 查看活跃连接数
netstat -an | grep :8000 | wc -l

# 查看 ESTABLISHED 连接
netstat -an | grep :8000 | grep ESTABLISHED
```

**关注指标**：
- SSE 连接数量
- 连接状态分布

---

## 测试结果记录

### 场景 1 结果

| 测试项 | 结果 | 响应时间 | 备注 |
|--------|------|----------|------|
| Agent 请求 | ✅/❌ | - | - |
| 其他 API | ✅/❌ | XXms | - |

### 场景 2 结果

| 测试项 | 结果 | 备注 |
|--------|------|------|
| 5 个并发请求 | ✅/❌ | - |
| 服务器资源 | ✅/❌ | CPU: XX%, 内存: XXX MB |
| 所有任务完成 | ✅/❌ | - |

### 场景 3 结果

| 测试项 | 结果 | 平均响应时间 | 最大响应时间 |
|--------|------|--------------|--------------|
| 100 次 API 调用 | ✅/❌ | XXms | XXms |

---

## 结论

### 如果测试通过

✅ **当前方案有效**：
- SSE + 后台任务成功解决阻塞问题
- 可以进行代码简化（删除 WebSocket，合并抽象层）

### 如果测试失败

❌ **需要进一步优化**：
- 分析失败原因（协程数量？内存？）
- 考虑其他方案（任务队列？Celery？）

---

## 快速测试命令

```bash
# 1. 启动后端（如果未启动）
cd backend && uvicorn app.main:app --reload

# 2. 获取 token（替换为你的实际 token）
export TOKEN="your_jwt_token_here"

# 3. 测试场景 1
curl -X POST http://localhost:8000/api/agent/chat \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"message": "测试", "session_id": "test_1", "context": {"work_id": "work_123"}}' &

sleep 1

time curl -X GET http://localhost:8000/api/chapters/list?work_id=work_123 \
  -H "Authorization: Bearer $TOKEN"
```

---

**测试时间**：待执行  
**测试人员**：待定  
**测试环境**：本地开发环境

