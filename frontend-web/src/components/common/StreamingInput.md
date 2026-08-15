# StreamingInput 组件使用文档

## 概述

`StreamingInput` 是一个支持 AI 流式生成的输入框组件，集成了以下功能：
- 实时流式内容生成和显示
- 自动光标滚动到最新内容
- 提示词模板编辑
- 生成状态管理
- 错误处理

## 特性

✅ **流式生成**: 支持实时显示 AI 生成的内容  
✅ **光标自动滚动**: 生成过程中光标始终在最后，用户能看到最新内容  
✅ **Markdown支持**: 集成标准化的 MarkdownEditor 组件，支持编辑、预览、分屏三种模式  
✅ **提示词编辑**: 内置提示词模板编辑器  
✅ **状态管理**: 自动处理生成中、完成、错误等状态  
✅ **条件检查**: 支持自定义生成前置条件  
✅ **完全封装**: 包含所有必要的 UI 和逻辑，开箱即用  

## 基础用法

```tsx
import { StreamingInput } from '@/components/common';

function MyComponent() {
  const [value, setValue] = useState('');
  
  return (
    <StreamingInput
      label="内容标题"
      placeholder="请输入或点击生成"
      value={value}
      onChange={setValue}
      generateFunction={async (onChunk, onComplete, onError) => {
        // 你的生成逻辑
        try {
          const { generateContent } = await import('@/api/your-api');
          await generateContent(workId, onChunk, onComplete, onError);
        } catch (error) {
          onError('生成失败');
        }
      }}
    />
  );
}
```

## Markdown支持用法

```tsx
import { StreamingInput } from '@/components/common';

function MarkdownComponent() {
  const [content, setContent] = useState('');
  
  return (
    <StreamingInput
      label="文档内容"
      placeholder="请输入Markdown格式的内容或点击生成"
      value={content}
      onChange={setContent}
      inputType="textarea"
      rows={8}
      supportMarkdown={true}
      defaultViewMode="split"
      showModeToggle={true}
      markdownPreviewHeight={500}
      generateFunction={async (onChunk, onComplete, onError) => {
        // 生成Markdown格式的内容
        try {
          const { generateMarkdownContent } = await import('@/api/content');
          await generateMarkdownContent(workId, onChunk, onComplete, onError);
        } catch (error) {
          onError('生成失败');
        }
      }}
    />
  );
}
```

## 完整配置示例

```tsx
<StreamingInput
  // 基础属性
  label="主角原型"
  placeholder="一句话描述主角的身份或特点"
  value={characterData.protagonist}
  onChange={(value) => setCharacterData(prev => ({ ...prev, protagonist: value }))}
  required={true}
  disabled={false}
  description="描述主角的身份、性格特点或独特之处，例如：失忆的古代剑客、天才黑客少女"
  
  // 流式生成配置
  generateFunction={async (onChunk, onComplete, onError) => {
    if (!workId) {
      onError('请先保存作品后再生成');
      return;
    }
    
    const { generateProtagonist } = await import('@/api/works');
    await generateProtagonist(workId, onChunk, onComplete, onError);
  }}
  
  // 生成条件
  canGenerate={!!workId && !!selectedGenre}
  generateDisabledMessage="请先选择类型并保存作品"
  
  // 提示词模板
  promptTemplateCallType="protagonist_archetype"
  promptTemplateTitle="主角原型"
  
  // 样式定制
  className="mb-6"
  inputClassName="text-xl"
/>
```

## API 参数

### 基础属性

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `label` | `string` | ✅ | - | 输入框标签 |
| `placeholder` | `string` | ✅ | - | 占位符文本 |
| `value` | `string` | ✅ | - | 输入框值 |
| `onChange` | `(value: string) => void` | ✅ | - | 值变化回调 |
| `disabled` | `boolean` | ❌ | `false` | 是否禁用 |
| `required` | `boolean` | ❌ | `false` | 是否必填 |
| `description` | `string` | ❌ | - | 描述文本 |
| `inputType` | `'input' \| 'textarea'` | ❌ | `'input'` | 输入框类型 |
| `rows` | `number` | ❌ | `4` | textarea的行数 |
| `supportMarkdown` | `boolean` | ❌ | `false` | 是否支持Markdown |
| `defaultViewMode` | `'edit' \| 'preview' \| 'split'` | ❌ | `'edit'` | 默认视图模式 |
| `showModeToggle` | `boolean` | ❌ | `true` | 是否显示模式切换按钮 |
| `markdownPreviewHeight` | `string \| number` | ❌ | `400` | Markdown预览区域高度 |

### 流式生成

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `generateFunction` | `GenerateFunction` | ✅ | 生成函数 |
| `canGenerate` | `boolean` | ❌ | 是否可以生成 |
| `generateDisabledMessage` | `string` | ❌ | 禁用时的提示 |

### 提示词模板

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `promptTemplateCallType` | `string` | ❌ | 模板调用类型 |
| `promptTemplateTitle` | `string` | ❌ | 模板编辑器标题 |

### 样式定制

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `className` | `string` | ❌ | 容器样式类 |
| `inputClassName` | `string` | ❌ | 输入框样式类 |

## GenerateFunction 类型

```tsx
type GenerateFunction = (
  onChunk: (chunk: string) => void,
  onComplete: (finalContent: string, tokensUsed?: number) => void,
  onError: (error: string) => void
) => Promise<void>;
```

### 回调说明

- **onChunk**: 接收流式生成的每个文本片段
- **onComplete**: 生成完成时调用，传入最终内容和可选的 token 使用量
- **onError**: 生成出错时调用，传入错误信息

## Markdown功能详解

### 功能特性

- **三种模式**: 支持编辑、预览、分屏三种模式的无缝切换
- **标准化组件**: 集成了遵循 Ant Design 标准的 MarkdownEditor 组件
- **实时预览**: 在预览和分屏模式下可以看到Markdown渲染后的效果
- **流式生成支持**: 在所有模式下都支持AI流式生成内容
- **完整的Markdown语法**: 支持标题、列表、代码块、表格、引用等所有常用语法
- **丰富的配置**: 支持尺寸、变体、状态等多种配置选项
- **操作便捷**: 内置复制、清空等常用操作

### 视图模式说明

1. **编辑模式 (Edit)**: 
   - 显示原始的Markdown文本
   - 支持直接编辑内容
   - 流式生成时实时显示生成的文本

2. **预览模式 (Preview)**:
   - 显示渲染后的Markdown效果
   - 支持复制和清空操作
   - 流式生成时实时渲染新内容

3. **分屏模式 (Split)**:
   - 左侧编辑，右侧预览
   - 同时显示原始文本和渲染效果
   - 实时同步编辑和预览内容

### 适用场景

- 文档编写和预览
- 长文本内容生成
- 结构化内容创作
- 技术文档编辑
- 小说章节内容编写

## 使用场景

### 1. 作品创建页面
```tsx
// 主角原型生成
<StreamingInput
  label="主角原型"
  placeholder="一句话主角的身份或特点"
  value={genreData.protagonistArchetype}
  onChange={handleProtagonistChange}
  generateFunction={generateProtagonistFunction}
  promptTemplateCallType="protagonist_archetype"
/>
```

### 2. 角色设定页面
```tsx
// 角色背景生成
<StreamingInput
  label="角色背景"
  placeholder="角色的成长经历和背景故事"
  value={character.background}
  onChange={handleBackgroundChange}
  generateFunction={generateBackgroundFunction}
  canGenerate={!!character.name}
  generateDisabledMessage="请先填写角色姓名"
/>
```

### 3. 世界观设定页面
```tsx
// 世界观描述生成
<StreamingInput
  label="世界观设定"
  placeholder="描述故事发生的世界"
  value={worldData.description}
  onChange={handleWorldDescriptionChange}
  generateFunction={generateWorldDescriptionFunction}
  promptTemplateCallType="world_description"
/>
```

### 4. Markdown文档编辑
```tsx
// 支持Markdown的长文本编辑
<StreamingInput
  label="章节内容"
  placeholder="请输入章节内容，支持Markdown格式"
  value={chapterContent}
  onChange={setChapterContent}
  inputType="textarea"
  rows={12}
  supportMarkdown={true}
      defaultViewMode="split"
      markdownPreviewHeight={600}
  generateFunction={generateChapterContentFunction}
  promptTemplateCallType="chapter_content"
  description="支持Markdown语法，可使用 # 标题、**粗体**、*斜体*、- 列表等格式"
/>
```

## 注意事项

1. **生成函数**: 确保 `generateFunction` 正确处理所有回调
2. **错误处理**: 在生成函数中妥善处理异常情况
3. **条件检查**: 使用 `canGenerate` 和 `generateDisabledMessage` 提供良好的用户体验
4. **性能优化**: 组件内部已优化了状态更新和光标滚动性能
5. **样式定制**: 可通过 `className` 和 `inputClassName` 自定义样式
6. **Markdown模式**: 
   - 集成了标准化的 MarkdownEditor 组件，提供完整的编辑体验
   - 支持三种视图模式：编辑、预览、分屏
   - 生成按钮浮动显示，确保不会被内容遮挡
   - 流式生成时在所有模式下都会实时更新内容
7. **组件集成**: MarkdownEditor 组件完全遵循 Ant Design 的设计标准和 API 规范

## 技术实现

- **光标自动滚动**: 使用 `useRef` 和 `useEffect` 实现自动滚动到最新内容
- **状态管理**: 内部管理生成状态，避免外部组件复杂性
- **模板集成**: 内置 `PromptTemplateEditor` 组件
- **Markdown编辑**: 集成标准化的 `MarkdownEditor` 组件，支持完整的编辑功能
- **视图模式**: 支持编辑、预览、分屏三种模式，由 MarkdownEditor 内部管理
- **标准化设计**: 完全遵循 Ant Design 的设计规范和 API 标准
- **类型安全**: 完整的 TypeScript 类型定义