# 智能小说创作平台 - UI设计规范文档

## 1. 设计系统

### 1.1 颜色系统

#### 品牌色
- 主色调：深色背景 (#000000)
- 品牌蓝：
  - 主要：#2196F3
  - 渐变：linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)
- 文字颜色：
  - 主要文字：#FFFFFF
  - 次要文字：grey.400
  - 弱化文字：grey.300
- 边框颜色：grey.800
- 卡片背景：rgba(255, 255, 255, 0.02)
- 悬浮态背景：rgba(255, 255, 255, 0.05)

#### 功能色
- 成功：green.500
- 警告：orange.500
- 错误：red.500
- 信息：blue.500

### 1.2 排版系统

#### 字体
```javascript
fonts: {
  heading: `'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif`,
  body: `'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif`,
  mono: `SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace`,
}
```

#### 字号系统
```javascript
fontSize: {
  // 标题系统
  h1: {
    desktop: '40px',    // 主标题，如页面大标题
    tablet: '36px',
    mobile: '32px',
  },
  h2: {
    desktop: '32px',    // 次级标题，如区块标题
    tablet: '28px',
    mobile: '24px',
  },
  h3: {
    desktop: '24px',    // 小标题，如卡片标题
    tablet: '22px',
    mobile: '20px',
  },
  
  // 正文系统
  xl: '18px',          // 大号文字，如页面副标题
  lg: '16px',          // 较大文字，如卡片重要信息
  base: '15px',        // 基础文字，如按钮文字
  sm: '14px',          // 小号文字，如导航栏
  xs: '13px',          // 更小文字，如辅助信息
  tiny: '12px',        // 最小文字，如注释
  
  // 特殊用途
  price: {
    desktop: '36px',   // 价格数字
    mobile: '32px',
  },
  badge: '12px',       // 标签文字
}
```

#### 行高
```javascript
lineHeight: {
  none: 1,            // 用于单行文字
  tight: 1.2,         // 用于标题
  snug: 1.375,        // 用于短文本
  normal: 1.5,        // 用于正文
  relaxed: 1.625,     // 用于长文本
  loose: 2,           // 用于特殊排版
}
```

#### 字重
```javascript
fontWeight: {
  normal: 400,        // 普通文字
  medium: 500,        // 中等强调
  semibold: 600,      // 次级标题
  bold: 700,          // 主要标题
}
```

#### 应用规范

##### 页面标题
- 主标题：40px/bold/1.2
- 副标题：18px/normal/1.5
- 区块标题：32px/semibold/1.2

##### 导航栏
- 导航链接：14px/medium
- 按钮文字：15px/medium
- Logo 文字：16px/bold

##### 卡片组件
- 卡片标题：24px/semibold
- 卡片描述：14px/normal
- 价格文字：36px/bold
- 功能列表：14px/normal

##### 按钮
- 主要按钮：15px/medium
- 次要按钮：15px/medium
- 小型按钮：14px/medium

##### 表单
- 输入标签：14px/medium
- 输入文字：15px/normal
- 帮助文本：13px/normal
- 错误提示：13px/normal

##### 其他元素
- 面包屑：13px/normal
- 标签文字：12px/medium
- 提示文本：13px/normal
- 页脚文字：14px/normal

### 1.3 间距系统

#### 组件内边距
- 大：24px (3)
- 中：16px (2)
- 小：8px (1)

#### 组件间距
- 大：32px (4)
- 中：24px (3)
- 小：16px (2)

#### 区块间距
- 大：64px (8)
- 中：48px (6)
- 小：32px (4)

### 1.4 阴影系统
```javascript
shadows: {
  sm: "0 1px 2px 0 rgba(0, 0, 0, 0.05)",
  md: "0 4px 6px -1px rgba(0, 0, 0, 0.1)",
  lg: "0 10px 15px -3px rgba(0, 0, 0, 0.1)",
  xl: "0 20px 25px -5px rgba(0, 0, 0, 0.1)",
}
```

### 1.5 响应式断点
- xs: 0px
- sm: 600px
- md: 900px
- lg: 1200px
- xl: 1536px

## 2. 组件规范

### 2.1 按钮

#### 主要按钮
```javascript
Button: {
  baseStyle: {
    fontWeight: "medium",
    borderRadius: "md",
  },
  variants: {
    solid: {
      bg: "brand.500",
      color: "white",
      _hover: {
        bg: "brand.600",
      },
    },
  },
}
```

#### 次要按钮
```javascript
variants: {
  outline: {
    border: "1px solid",
    borderColor: "brand.500",
    color: "brand.500",
  },
}
```

#### 文字按钮
```javascript
variants: {
  ghost: {
    color: "brand.500",
    _hover: {
      bg: "brand.50",
    },
  },
}
```

### 2.2 输入框

#### 基础样式
```javascript
Input: {
  baseStyle: {
    field: {
      borderRadius: "md",
      _focus: {
        borderColor: "brand.500",
        boxShadow: "0 0 0 1px var(--chakra-colors-brand-500)",
      },
    },
  },
}
```

#### 状态样式
- 默认：灰色边框
- 聚焦：品牌色边框
- 错误：红色边框
- 禁用：浅灰色背景

### 2.3 卡片

#### 基础卡片
```javascript
Box: {
  variants: {
    card: {
      bg: "white",
      borderRadius: "lg",
      boxShadow: "md",
      p: 6,
    },
  },
}
```

#### 交互卡片
```javascript
variants: {
  interactive: {
    transition: "all 0.2s",
    _hover: {
      transform: "translateY(-2px)",
      boxShadow: "lg",
    },
  },
}
```

## 3. 布局规范

### 3.1 网格系统

#### 基础网格
```javascript
Grid: {
  baseStyle: {
    gap: 4,
  },
  variants: {
    responsive: {
      templateColumns: {
        base: "1fr",
        md: "repeat(2, 1fr)",
        lg: "repeat(3, 1fr)",
      },
    },
  },
}
```

#### 间距定义
- 列间距：24px
- 行间距：32px
- 边距：24px

### 3.2 响应式断点

#### 断点定义
- base: 0px (默认移动端)
- sm: 480px
- md: 768px
- lg: 992px
- xl: 1280px
- 2xl: 1536px

#### 响应式布局
```javascript
const styles = {
  container: {
    width: { base: "100%", md: "80%", lg: "1200px" },
    padding: { base: 4, md: 6, lg: 8 },
  },
  sidebar: {
    display: { base: "none", lg: "block" },
    width: { lg: "250px" },
  },
}
```

## 4. 页面布局

### 4.1 公共布局

#### 导航栏
- 高度：64px
- 固定顶部
- 包含：Logo、主导航、用户菜单
- 响应式：移动端折叠菜单

#### 侧边栏
- 宽度：250px
- 固定左侧
- 包含：二级导航、快捷操作
- 响应式：移动端可收起

#### 页脚
- 响应式网格布局
- 包含：版权信息、链接组、社交媒体
- 背景色：深色背景

### 4.2 内容布局

#### 列表页面
- 顶部：筛选器和操作栏
- 主体：网格或列表视图
- 分页：底部分页器

#### 详情页面
- 顶部：面包屑导航
- 主体：左侧内容、右侧信息栏
- 底部：相关推荐

#### 表单页面
- 单列布局（窄屏）
- 双列布局（宽屏）
- 分组显示表单项
- 底部：操作按钮组

## 5. 交互规范

### 5.1 状态反馈

#### 加载状态
- 骨架屏加载
- 进度条指示
- 加载动画

#### 操作反馈
- 成功提示：绿色轻提示
- 错误提示：红色轻提示
- 警告提示：黄色轻提示

#### 空状态
- 插画展示
- 引导文案
- 操作建议

### 5.2 表单交互

#### 输入验证
- 实时验证
- 错误提示
- 帮助文本

#### 提交流程
- 禁用重复提交
- 提交中状态
- 结果反馈

### 5.3 列表交互

#### 筛选
- 多条件组合
- 实时筛选
- 条件标签

#### 排序
- 点击表头排序
- 多字段排序
- 排序状态指示

#### 批量操作
- 选择模式
- 操作确认
- 结果反馈

## 6. 动画规范

### 6.1 过渡动画

#### 基础过渡
```javascript
transition: {
  duration: "0.2s",
  easing: "ease-in-out",
}
```

#### 页面切换
```javascript
variants: {
  enter: {
    opacity: 1,
    y: 0,
    transition: { duration: 0.3 },
  },
  exit: {
    opacity: 0,
    y: 20,
    transition: { duration: 0.2 },
  },
}
```

### 6.2 交互动画

#### 悬停效果
```javascript
_hover: {
  transform: "translateY(-2px)",
  boxShadow: "lg",
  transition: "all 0.2s",
}
```

#### 点击效果
```javascript
_active: {
  transform: "scale(0.98)",
  transition: "all 0.1s",
}
```

## 7. 图标规范

### 7.1 图标库
- 使用Chakra UI内置图标
- 统一图标风格
- 保持图标大小一致

### 7.2 图标尺寸
- 小图标：16px
- 常规图标：20px
- 大图标：24px
- 特大图标：32px

### 7.3 图标颜色
- 主要图标：品牌色
- 次要图标：灰色
- 功能图标：对应功能色
- 装饰图标：主题色

## 8. 设计理念

### 8.1 核心原则
- 简约现代：采用简洁的设计语言，突出内容本身
- 沉浸体验：深色主题设计，减少视觉干扰
- 智能交互：通过细腻的动画和反馈提升用户体验
- 一致性：保持整体设计风格的统一，提供连贯的用户体验

### 8.2 设计目标
- 为用户提供专业、现代的创作环境
- 降低功能学习门槛，提升使用效率
- 营造专注的写作氛围
- 确保跨平台的视觉一致性

## 9. 视觉规范

### 9.1 配色方案
- 主色调：深色背景 (#000000)
- 品牌蓝：
  - 主要：#2196F3
  - 渐变：linear-gradient(45deg, #2196F3 30%, #21CBF3 90%)
- 文字颜色：
  - 主要文字：#FFFFFF
  - 次要文字：grey.400
  - 弱化文字：grey.300
- 边框颜色：grey.800
- 卡片背景：rgba(255, 255, 255, 0.02)
- 悬浮态背景：rgba(255, 255, 255, 0.05)

### 9.2 字体规范
- 标题：
  - H1：4.5rem (desktop) / 2.5rem (mobile)
  - H2：3.5rem (desktop) / 2rem (mobile)
  - H3：2.5rem (desktop) / 1.75rem (mobile)
- 正文：
  - 大：1.125rem
  - 中：1rem
  - 小：0.875rem
- 字重：
  - 粗体：700
  - 半粗：600
  - 常规：400

### 9.3 间距规范
- 组件内边距：
  - 大：24px (3)
  - 中：16px (2)
  - 小：8px (1)
- 组件间距：
  - 大：32px (4)
  - 中：24px (3)
  - 小：16px (2)
- 区块间距：
  - 大：64px (8)
  - 中：48px (6)
  - 小：32px (4)

## 10. 组件设计

### 10.1 导航栏
- 样式：
  - 初始状态：完全透明
  - 滚动状态：半透明黑色背景 (rgba(0, 0, 0, 0.8))
  - 毛玻璃效果：backdrop-filter: blur(20px)
  - 底部边框：1px solid grey.800 (仅滚动状态)
- 高度：
  - 桌面端：80px
  - 移动端：64px
- 布局：
  - Logo：左侧
  - 导航链接：中间
  - 用户操作：右侧
- 交互：
  - 链接悬浮效果：背景色变化
  - 当前页面高亮：文字颜色变白
  - 平滑过渡：all 0.3s

### 10.2 按钮
- 主要按钮：
  - 背景：蓝色渐变
  - 文字颜色：白色
  - 圆角：12px
  - 内边距：12px 24px
- 次要按钮：
  - 背景：透明
  - 边框：1px solid grey.800
  - 文字颜色：白色
  - 悬浮效果：背景色变化
- 交互：
  - 悬浮缩放：transform: translateY(-2px)
  - 过渡动画：0.3s

### 10.3 卡片
- 样式：
  - 背景：rgba(255, 255, 255, 0.02)
  - 边框：1px solid grey.800
  - 圆角：16px
  - 毛玻璃效果：backdrop-filter: blur(20px)
- 状态：
  - 默认：透明背景
  - 选中：蓝色边框
  - 悬浮：背景色变化，轻微上浮
- 内容布局：
  - 图标：左侧，带背景色
  - 文字：右侧，标题加描述
- 间距：
  - 内边距：24px
  - 元素间距：16px

### 10.4 功能展示区
- 布局：
  - 左侧：功能列表 (1/3 宽度)
  - 右侧：预览区域 (2/3 宽度)
- 预览区：
  - 固定定位：sticky
  - 高度：calc(100vh - 200px)
  - 背景：rgba(255, 255, 255, 0.02)
  - 边框：1px solid grey.800
  - 圆角：32px
- 响应式：
  - 移动端隐藏预览区
  - 功能列表占满宽度

## 11. 动画效果

### 11.1 过渡动画
- 导航栏背景：0.3s
- 按钮悬浮：0.2s
- 卡片变换：0.3s
- 页面切换：0.4s

### 11.2 特效
- 背景渐变：radial-gradient
- 文字渐变：linear-gradient
- 毛玻璃效果：backdrop-filter
- 悬浮提升：transform

## 12. 响应式设计

### 12.1 断点设定
- xs: 0px
- sm: 600px
- md: 900px
- lg: 1200px
- xl: 1536px

### 12.2 布局调整
- 导航栏：
  - 移动端显示汉堡菜单
  - 隐藏次要导航项
- 功能展示：
  - 移动端单列布局
  - 隐藏预览区域
- 间距调整：
  - 减小页面边距
  - 缩小组件间距

## 13. 可访问性

### 13.1 颜色对比度
- 确保文字与背景的对比度符合 WCAG 2.1 标准
- 使用适当的文字大小和行高提升可读性

### 13.2 交互设计
- 提供清晰的焦点状态
- 确保所有交互元素可通过键盘访问
- 添加适当的悬浮状态反馈

## 14. 图标和插图

### 14.1 图标设计
- 风格：线性图标，统一粗细
- 大小：24px（默认）
- 颜色：继承文字颜色或特定品牌色

### 14.2 Logo 设计
- 简约现代风格
- 使用品牌蓝色渐变
- 确保在不同尺寸下的清晰度

## 15. 加载状态

### 15.1 页面加载
- 使用渐入动画
- 保持背景色一致性
- 显示加载进度指示

### 15.2 内容加载
- 使用骨架屏
- 平滑的淡入效果
- 保持布局稳定性 