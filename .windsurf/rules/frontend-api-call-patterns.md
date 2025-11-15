---
trigger: model_decision
description: 前端API调用模式和接口返回值处理规范
globs: frontend/src/api/*.ts,frontend/src/pages/**/*.tsx,frontend/src/components/**/*.tsx,frontend/src/hooks/*.ts
---

# 前端API调用模式规范

## 📋 核心原则

### 1. 接口返回值与调用逻辑必须一致
- 如果API函数返回 `response.data`，调用处不能使用 `response.success && response.data`
- 如果API函数返回完整 `response`，调用处才能使用 `response.success && response.data`

## ✅ 正确模式

### 模式一：API函数返回完整响应对象
```typescript
// ✅ API函数返回完整response
export const getWorkData = async (workId: string): Promise<ApiResponse> => {
  try {
    const response = await request.get(`/works/${workId}`);
    return response; // 返回完整的API响应对象
  } catch (error: any) {
    console.error('获取数据失败:', error);
    throw error;
  }
};

// ✅ 调用处正确判断
const response = await getWorkData(workId);
if (response.success && response.data) {
  // 使用 response.data
}
```


// ✅ 调用处直接使用返回值
try {
  const workData = await getWorkData(workId);
  // 直接使用 workData，不需要额外判断
} catch (error) {
  // 处理错误
}
```

## ❌ 错误模式

### 错误模式：返回值与判断逻辑不匹配
```typescript
// ❌ 错误：API函数返回response.data
export const getWorkData = async (workId: string): Promise<ApiResponse> => {
  try {
    const response = await request.get(`/works/${workId}`);
    return response.data; // 返回的是response.data
  } catch (error: any) {
    throw error;
  }
};

// ❌ 错误：调用处还在使用response.success判断
const response = await getWorkData(workId);
if (response.success && response.data) { // 错误！response已经是data了
  // 这里的逻辑是错误的
}
```

## 🔧 推荐的统一模式

### API层统一返回完整响应
```typescript
// ✅ 推荐：API函数统一返回完整响应
export const getWorkBasicConfig = async (workId: string): Promise<WorkBasicConfigResponse> => {
  try {
    const response = await request.get(`/works/${workId}/basic-config`);
    console.log('获取作品基础配置成功:', response.data);
    return response; // 返回完整的API响应格式 {success, message, data}
  } catch (error: any) {
    console.error('获取作品基础配置失败:', error);
    throw error;
  }
};

// ✅ 推荐：调用处统一判断模式
const response = await getWorkBasicConfig(workId);
if (response.success && response.data) {
  const { stepTheme, stepWorld } = response.data;
  // 使用数据
}
```

## 📝 检查清单

在编写或修改API调用代码时，请检查：

- [ ] API函数的返回值类型是否正确标注
- [ ] API函数实际返回的内容与类型标注是否一致
- [ ] 调用处的判断逻辑是否与API函数返回值匹配
- [ ] 错误处理是否统一和完整
- [ ] TypeScript类型定义是否准确

## 🚨 常见错误及修复


## 🎯 最佳实践

1. **统一性**：项目内所有API函数采用相同的返回模式
2. **类型安全**：确保TypeScript类型定义与实际返回值匹配
3. **错误处理**：在API层或调用层统一处理错误，避免重复判断
4. **文档化**：为每个API函数明确标注返回值格式
5. **测试**：编写单元测试验证API调用逻辑的正确性
