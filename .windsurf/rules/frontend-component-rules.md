---
trigger: model_decision
description: 前端代码组织和组件复用规范
globs: frontend/src/**/*.tsx,frontend/src/**/*.ts,frontend/src/**/*.jsx,frontend/src/**/*.js
---

# 前端代码组织和组件复用规范

## 📏 代码长度限制

### 页面组件限制
- **每个页面组件代码不得超过300行**
- 超过300行时必须进行组件拆分
- 优先按功能模块拆分，而非简单的代码行数拆分

### 拆分策略
```typescript
// ❌ 错误：单个文件过长
export const LongPage = () => {
  // 超过300行的代码...
  return (
    <div>
      {/* 大量JSX内容 */}
    </div>
  );
};

// ✅ 正确：拆分为多个组件
export const MainPage = () => {
  return (
    <div>
      <PageHeader />
      <PageContent />
      <PageFooter />
    </div>
  );
};

// 拆分的子组件
const PageHeader = () => { /* ... */ };
const PageContent = () => { /* ... */ };
const PageFooter = () => { /* ... */ };
```

## 🔄 组件复用原则

### 识别可复用设计
- **相同UI模式**：按钮、卡片、表单、列表等
- **相同交互逻辑**：弹窗、下拉菜单、分页等
- **相同业务逻辑**：表单验证、数据处理等

### 抽离共用组件
```typescript
// ❌ 错误：重复的按钮设计
// 在多个页面中重复写相同的按钮样式
const Page1 = () => (
  <button className="px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700">
    确认
  </button>
);

const Page2 = () => (
  <button className="px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700">
    提交
  </button>
);

// ✅ 正确：抽离为通用组件
const Button = ({ children, variant = 'primary', ...props }) => (
  <button 
    className={`px-4 py-2 rounded-md ${
      variant === 'primary' 
        ? 'bg-blue-600 text-white hover:bg-blue-700'
        : 'bg-gray-200 text-gray-800 hover:bg-gray-300'
    }`}
    {...props}
  >
    {children}
  </button>
);
```

## 🏗️ 组件目录结构

### 推荐的组件组织方式
```
frontend/src/components/
├── common/           # 通用组件
│   ├── Button/
│   ├── Modal/
│   ├── Form/
│   └── Card/
├── ui/              # UI基础组件
│   ├── alert.tsx
│   ├── dialog.tsx
│   └── input.tsx
├── business/        # 业务组件
│   ├── UserProfile/
│   ├── WorkCard/
│   └── CharacterForm/
└── layout/          # 布局组件
    ├── Header/
    ├── Sidebar/
    └── Footer/
```

## 📋 组件拆分检查清单

### 何时必须拆分
- [ ] 文件超过300行
- [ ] 组件承担多个职责
- [ ] 相同代码在3个以上地方使用
- [ ] JSX嵌套层级超过6层
- [ ] 状态管理逻辑复杂

### 拆分优先级
1. **功能模块拆分**：按业务逻辑分组
2. **UI组件拆分**：按视觉模块分组
3. **逻辑组件拆分**：按数据处理分组

## 🔧 实施指南

### 重构步骤
1. **识别**：找出重复的代码模式
2. **抽象**：设计通用的组件接口
3. **实现**：创建可复用组件
4. **替换**：在原位置使用新组件
5. **测试**：确保功能正常

### 组件设计原则
- **单一职责**：每个组件只做一件事
- **高内聚低耦合**：组件内部紧密相关，组件间松散耦合
- **可复用性**：通过props实现灵活配置
- **可测试性**：便于编写单元测试

### 常见可抽离模式
```typescript
// 1. 表单字段组件
const FormField = ({ label, error, children }) => (
  <div className="mb-4">
    <label className="block text-sm font-medium mb-2">{label}</label>
    {children}
    {error && <p className="text-red-500 text-sm mt-1">{error}</p>}
  </div>
);

// 2. 加载状态组件
const LoadingSpinner = ({ size = 'md' }) => (
  <div className={`animate-spin rounded-full border-2 border-blue-500 border-t-transparent ${
    size === 'sm' ? 'w-4 h-4' : size === 'lg' ? 'w-8 h-8' : 'w-6 h-6'
  }`} />
);

// 3. 空状态组件
const EmptyState = ({ title, description, action }) => (
  <div className="text-center py-12">
    <h3 className="text-lg font-medium text-gray-900">{title}</h3>
    <p className="text-gray-500 mt-2">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);
```

## 🎯 质量标准

### 代码质量要求
- **可读性**：组件名称清晰，功能明确
- **可维护性**：易于修改和扩展
- **一致性**：遵循统一的设计模式
- **性能**：避免不必要的重渲染

### 避免的反模式
- ❌ 复制粘贴相同的代码
- ❌ 在页面组件中写大量的UI逻辑
- ❌ 硬编码样式和行为
- ❌ 忽略组件的可配置性

遵循这些规范可以显著提高代码的可维护性、复用性和开发效率。
