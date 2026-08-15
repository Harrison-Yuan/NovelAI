# Apple Human Interface Guidelines 设计规范

本文档基于Apple Human Interface Guidelines制定，确保NovelAI项目中所有页面设计的一致性和用户体验的优秀性。

## 🎨 设计原则

### 1. 清晰性 (Clarity)
- 文本清晰易读，图标精确且有意义
- 装饰元素适度，不干扰内容
- 功能通过设计显而易见

### 2. 遵从性 (Deference)
- 界面帮助用户理解内容并与之交互
- 内容优先，界面元素退居其次
- 正确使用颜色、字体、动画引导注意力

### 3. 深度感 (Depth)
- 通过层次和动画创建深度感
- 帮助用户理解界面层级关系
- 增强导航的直观性

## 🎯 核心设计系统

### 颜色系统

#### 主色调
```css
--color-primary: #007AFF;        /* Apple蓝 */
--color-primary-light: #5AC8FA;  /* 浅蓝 */
--color-primary-dark: #0051D5;   /* 深蓝 */
```

#### 语义色彩
```css
--color-success: #34C759;        /* 绿色 - 成功状态 */
--color-warning: #FF9500;        /* 橙色 - 警告状态 */
--color-error: #FF3B30;          /* 红色 - 错误状态 */
--color-info: #5AC8FA;           /* 蓝色 - 信息状态 */
```

#### 中性色彩
```css
--color-gray-50: #F9FAFB;        /* 最浅灰 */
--color-gray-100: #F3F4F6;       /* 浅灰 */
--color-gray-500: #6B7280;       /* 中灰 */
--color-gray-900: #111827;       /* 深灰 */
```

### 间距系统

基于4px网格系统：
```css
--spacing-1: 0.25rem;  /* 4px */
--spacing-2: 0.5rem;   /* 8px */
--spacing-3: 0.75rem;  /* 12px */
--spacing-4: 1rem;     /* 16px */
--spacing-6: 1.5rem;   /* 24px */
--spacing-8: 2rem;     /* 32px */
```

### 圆角系统

```css
--radius-sm: 0.25rem;   /* 4px - 小元素 */
--radius-md: 0.375rem;  /* 6px - 按钮 */
--radius-lg: 0.5rem;    /* 8px - 卡片 */
--radius-xl: 0.75rem;   /* 12px - 大卡片 */
--radius-2xl: 1rem;     /* 16px - 容器 */
```

### 阴影系统

```css
--shadow-sm: 0 1px 2px 0 rgba(0, 0, 0, 0.05);     /* 轻微阴影 */
--shadow-md: 0 4px 6px -1px rgba(0, 0, 0, 0.1);    /* 中等阴影 */
--shadow-lg: 0 10px 15px -3px rgba(0, 0, 0, 0.1);  /* 较强阴影 */
--shadow-xl: 0 20px 25px -5px rgba(0, 0, 0, 0.1);  /* 强阴影 */
```

### 字体系统

#### 字体族
```css
--font-sans: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
```

#### 字体大小
```css
--text-xs: 0.75rem;     /* 12px - 辅助文本 */
--text-sm: 0.875rem;    /* 14px - 次要文本 */
--text-base: 1rem;      /* 16px - 正文 */
--text-lg: 1.125rem;    /* 18px - 小标题 */
--text-xl: 1.25rem;     /* 20px - 标题 */
--text-2xl: 1.5rem;     /* 24px - 大标题 */
```

#### 字重
```css
--font-normal: 400;     /* 正文 */
--font-medium: 500;     /* 强调 */
--font-semibold: 600;   /* 小标题 */
--font-bold: 700;       /* 标题 */
```

### 动画系统

#### 动画时长
```css
--duration-fast: 150ms;    /* 快速反馈 */
--duration-normal: 300ms;  /* 标准过渡 */
--duration-slow: 500ms;    /* 复杂动画 */
--duration-slower: 700ms;  /* 布局变化 */
```

#### 缓动函数
```css
--ease-out: cubic-bezier(0.25, 0.46, 0.45, 0.94);  /* 标准缓出 */
--ease-in: cubic-bezier(0.55, 0.055, 0.675, 0.19); /* 标准缓入 */
--ease-in-out: cubic-bezier(0.4, 0, 0.2, 1);        /* 标准缓入缓出 */
--ease-bounce: cubic-bezier(0.34, 1.56, 0.64, 1);   /* 弹性效果 */
```

## 🧩 组件规范

### 按钮 (Button)

#### 基础样式
```css
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-lg);
  font-weight: var(--font-medium);
  transition: all var(--duration-normal) var(--ease-out);
  transform: translateZ(0); /* GPU加速 */
}
```

#### 尺寸变体
- **小按钮**: `btn-sm` - 高度32px，用于次要操作
- **中按钮**: `btn-md` - 高度40px，用于主要操作
- **大按钮**: `btn-lg` - 高度48px，用于重要操作

#### 样式变体
- **主要按钮**: `btn-primary` - 蓝色背景，白色文字
- **次要按钮**: `btn-secondary` - 白色背景，灰色边框
- **幽灵按钮**: `btn-ghost` - 透明背景，悬停时显示

#### 交互状态
- **悬停**: 轻微上移，阴影加深
- **激活**: 缩放至95%
- **聚焦**: 蓝色外边框

### 卡片 (Card)

#### 基础样式
```css
.card {
  background: var(--color-background-elevated);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-sm);
  border: 1px solid var(--color-border-secondary);
  transition: all var(--duration-normal) var(--ease-out);
}
```

#### 交互卡片
```css
.card-interactive {
  cursor: pointer;
}

.card-interactive:hover {
  box-shadow: var(--shadow-lg);
  transform: translateY(-2px);
}
```

### 输入框 (Input)

#### 基础样式
```css
.input {
  padding: var(--spacing-3) var(--spacing-4);
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg);
  font-size: var(--text-base);
  transition: all var(--duration-normal) var(--ease-out);
}

.input:focus {
  border-color: var(--color-border-focus);
  box-shadow: 0 0 0 3px var(--color-primary-subtle);
}
```

### 导航 (Navigation)

#### 导航项
```css
.nav-item {
  display: flex;
  align-items: center;
  padding: var(--spacing-3) var(--spacing-4);
  border-radius: var(--radius-lg);
  transition: all var(--duration-normal) var(--ease-out);
}

.nav-item:hover {
  background: var(--color-background-secondary);
  transform: translateX(2px);
}

.nav-item.active {
  background: var(--color-primary-subtle);
  color: var(--color-primary);
  font-weight: var(--font-medium);
}
```

### 徽章 (Badge)

#### 基础样式
```css
.badge {
  display: inline-flex;
  align-items: center;
  padding: var(--spacing-1) var(--spacing-2);
  border-radius: var(--radius-full);
  font-size: var(--text-xs);
  font-weight: var(--font-medium);
}
```

#### 语义变体
- `badge-primary` - 主要徽章
- `badge-success` - 成功状态
- `badge-warning` - 警告状态
- `badge-error` - 错误状态
- `badge-secondary` - 次要徽章

## 📱 响应式设计

### 断点系统
```css
/* 移动设备 */
@media (max-width: 768px) {
  .mobile-hidden { display: none; }
  .mobile-full { width: 100%; }
}

/* 桌面设备 */
@media (min-width: 769px) {
  .desktop-hidden { display: none; }
}
```

### 移动端适配原则
1. **触摸目标**: 最小44px×44px
2. **间距调整**: 移动端增加间距
3. **字体缩放**: 支持系统字体缩放
4. **手势支持**: 滑动、捏合等手势

## ♿ 可访问性

### 颜色对比度
- **正文文字**: 至少4.5:1对比度
- **大文字**: 至少3:1对比度
- **非文字元素**: 至少3:1对比度

### 键盘导航
```css
.btn:focus-visible {
  outline: 2px solid var(--color-border-focus);
  outline-offset: 2px;
}
```

### 屏幕阅读器支持
```css
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
```

### 动画偏好
```css
@media (prefers-reduced-motion: reduce) {
  * {
    animation-duration: 0.01ms !important;
    transition-duration: 0.01ms !important;
  }
}
```

## 🌙 深色模式

### 颜色适配
```css
@media (prefers-color-scheme: dark) {
  :root {
    --color-background-primary: #1F2937;
    --color-background-secondary: #111827;
    --color-text-primary: #F9FAFB;
    --color-text-secondary: #D1D5DB;
    --color-border-primary: #374151;
  }
}
```

## 📋 使用指南

### 1. 引入设计系统
```css
@import './styles/apple-design-system.css';
```

### 2. 使用组件类
```html
<!-- 主要按钮 -->
<button class="btn btn-primary btn-md">确认</button>

<!-- 交互卡片 -->
<div class="card card-interactive">
  <!-- 卡片内容 -->
</div>

<!-- 导航项 -->
<a href="#" class="nav-item active">
  <span>首页</span>
</a>
```

### 3. 自定义组件
```css
.custom-component {
  /* 使用设计系统变量 */
  padding: var(--spacing-4);
  border-radius: var(--radius-lg);
  color: var(--color-text-primary);
  transition: all var(--duration-normal) var(--ease-out);
}
```

## 🔧 开发工具

### CSS变量检查
```javascript
// 检查CSS变量是否正确定义
const checkCSSVariables = () => {
  const root = document.documentElement;
  const primaryColor = getComputedStyle(root).getPropertyValue('--color-primary');
  console.log('Primary color:', primaryColor);
};
```

### 组件测试
```javascript
// 测试组件是否符合设计规范
const testComponent = (element) => {
  const styles = getComputedStyle(element);
  const borderRadius = styles.borderRadius;
  const transition = styles.transition;
  
  console.log('Border radius:', borderRadius);
  console.log('Transition:', transition);
};
```

## 📚 参考资源

- [Apple Human Interface Guidelines](https://developer.apple.com/design/human-interface-guidelines/)
- [Apple Design Resources](https://developer.apple.com/design/resources/)
- [SF Symbols](https://developer.apple.com/sf-symbols/)
- [Accessibility Guidelines](https://developer.apple.com/accessibility/)

---

**注意**: 本设计系统应在所有新开发的页面和组件中使用，确保整个应用的设计一致性和用户体验的优秀性。