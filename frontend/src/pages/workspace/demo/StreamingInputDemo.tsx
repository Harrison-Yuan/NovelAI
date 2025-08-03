import React, { useState } from 'react';
import { StreamingInput } from '@/components/common';
import { Card } from '@/components/ui/card';

const StreamingInputDemo: React.FC = () => {
  const [inputValue, setInputValue] = useState('');
  const [textareaValue, setTextareaValue] = useState('');
  const [markdownValue, setMarkdownValue] = useState('# 示例标题\n\n这是一个**粗体**文本和*斜体*文本的示例。\n\n## 列表示例\n\n- 项目 1\n- 项目 2\n- 项目 3\n\n```javascript\nconsole.log("Hello World!");\n```');

  // 模拟生成函数
  const mockGenerateFunction = async (callbacks: { onChunk?: (chunk: string) => void; onComplete?: (content: string, tokensUsed?: number) => void; onError?: (error: string) => void }) => {
    try {
      const sampleText = '这是一个模拟的AI生成内容示例。我们可以看到文本是如何逐步生成的。支持中文和英文混合内容。This is a sample AI generated content.';
      
      // 模拟流式生成
      for (let i = 0; i < sampleText.length; i++) {
        await new Promise(resolve => setTimeout(resolve, 50)); // 50ms延迟
        callbacks.onChunk?.(sampleText[i]);
      }
      
      callbacks.onComplete?.(sampleText, 120);
    } catch (error) {
      callbacks.onError?.('生成失败');
    }
  };

  const mockMarkdownGenerateFunction = async (callbacks: { onChunk?: (chunk: string) => void; onComplete?: (content: string, tokensUsed?: number) => void; onError?: (error: string) => void }) => {
    try {
      const markdownText = `# AI生成的Markdown内容\n\n## 简介\n\n这是一个**AI生成**的Markdown文档示例。\n\n### 特性\n\n- 支持**粗体**和*斜体*\n- 支持代码块\n- 支持列表\n- 支持表格\n\n### 代码示例\n\n\`\`\`typescript\nconst greeting = "Hello, World!";\nconsole.log(greeting);\n\`\`\`\n\n### 表格示例\n\n| 功能 | 状态 | 描述 |\n|------|------|------|\n| 编辑模式 | ✅ | 支持文本编辑 |\n| 预览模式 | ✅ | 支持Markdown渲染 |\n| 分屏模式 | ✅ | 同时编辑和预览 |\n\n> 这是一个引用块示例\n\n---\n\n**总结**: 这个组件提供了完整的Markdown编辑和预览功能。`;
      
      // 模拟流式生成
      for (let i = 0; i < markdownText.length; i++) {
        await new Promise(resolve => setTimeout(resolve, 30)); // 30ms延迟
        callbacks.onChunk?.(markdownText[i]);
      }
      
      callbacks.onComplete?.(markdownText, 200);
    } catch (error) {
      callbacks.onError?.('生成失败');
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 p-6">
      <div className="max-w-4xl mx-auto space-y-8">
        <div className="text-center">
          <h1 className="text-3xl font-bold text-gray-900 mb-2">StreamingInput 组件演示</h1>
          <p className="text-gray-600">展示动态Markdown模式切换功能</p>
        </div>

        <div className="grid gap-8">
          {/* 普通输入框 */}
          <Card className="p-6">
            <h2 className="text-xl font-semibold mb-4 text-gray-800">普通输入框（带Markdown切换）</h2>
            <StreamingInput
              label="标题"
              placeholder="请输入标题或点击生成"
              value={inputValue}
              onChange={setInputValue}
              inputType="input"
              generateFunction={mockGenerateFunction}
              description="点击右侧的文档图标可以切换到Markdown模式"
            />
          </Card>

          {/* 文本域 */}
          <Card className="p-6">
            <h2 className="text-xl font-semibold mb-4 text-gray-800">文本域（带Markdown切换）</h2>
            <StreamingInput
              label="内容描述"
              placeholder="请输入详细内容或点击生成"
              value={textareaValue}
              onChange={setTextareaValue}
              inputType="textarea"
              rows={6}
              showMarkdownToggle={true}
              generateFunction={mockGenerateFunction}
              description="支持多行文本输入，点击右侧文档图标可切换到Markdown预览模式"
            />
          </Card>

          {/* 默认Markdown模式 */}
          <Card className="p-6">
            <h2 className="text-xl font-semibold mb-4 text-gray-800">默认Markdown模式</h2>
            <StreamingInput
              label="Markdown文档"
              placeholder="请输入Markdown内容或点击生成"
              value={markdownValue}
              onChange={setMarkdownValue}
              inputType="textarea"
              rows={10}
              supportMarkdown={true}
              defaultViewMode="split"
              showModeToggle={true}
              markdownPreviewHeight={400}
              generateFunction={mockMarkdownGenerateFunction}
              description="默认启用Markdown模式，支持编辑、预览、分屏三种模式"
            />
          </Card>
        </div>

        <div className="bg-white rounded-lg p-6 shadow-sm">
          <h3 className="text-lg font-semibold mb-3 text-gray-800">使用说明</h3>
          <ul className="space-y-2 text-gray-600">
            <li>• <strong>文档图标按钮</strong>：点击可以在普通文本模式和Markdown模式之间切换</li>
            <li>• <strong>普通模式</strong>：显示为标准的输入框或文本域</li>
            <li>• <strong>Markdown模式</strong>：提供编辑、预览、分屏三种视图模式</li>
            <li>• <strong>流式生成</strong>：点击闪电图标可以模拟AI内容生成</li>
            <li>• <strong>模式切换</strong>：在Markdown模式下可以使用内置的模式切换按钮</li>
          </ul>
        </div>
      </div>
    </div>
  );
};

export default StreamingInputDemo;