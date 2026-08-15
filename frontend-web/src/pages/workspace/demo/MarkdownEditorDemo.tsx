import React, { useState, useRef } from 'react';
import MarkdownEditor, { type MarkdownEditorRef } from '@/components/ui/MarkdownEditor';
import { Button, Space, Card, Divider, Select, Switch, InputNumber } from 'antd';

const { Option } = Select;

const MarkdownEditorDemo: React.FC = () => {
  const [value, setValue] = useState(`# Markdown Editor 演示

这是一个基于 **Ant Design** 标准设计的 Markdown 编辑器组件。

## 主要特性

- ✅ 支持编辑、预览、分屏三种模式
- ✅ 完全遵循 Ant Design 的 API 设计规范
- ✅ 支持受控和非受控模式
- ✅ 丰富的配置选项和回调函数
- ✅ 内置工具栏和操作按钮
- ✅ 响应式设计和无障碍支持

## 代码示例

\`\`\`javascript
const [content, setContent] = useState('');

<MarkdownEditor
  value={content}
  onChange={setContent}
  mode="split"
  size="middle"
  placeholder="请输入 Markdown 内容..."
/>
\`\`\`

## 表格示例

| 属性 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| value | string | - | 输入框内容 |
| onChange | function | - | 内容变化回调 |
| mode | string | 'edit' | 显示模式 |
| size | string | 'middle' | 组件尺寸 |

> **提示**: 这个组件完全兼容 Ant Design 的设计理念和使用习惯。`);
  
  const [mode, setMode] = useState<'edit' | 'preview' | 'split'>('split');
  const [size, setSize] = useState<'small' | 'middle' | 'large'>('middle');
  const [variant, setVariant] = useState<'outlined' | 'borderless' | 'filled'>('outlined');
  const [status, setStatus] = useState<'error' | 'warning' | undefined>(undefined);
  const [disabled, setDisabled] = useState(false);
  const [readOnly, setReadOnly] = useState(false);
  const [showModeToggle, setShowModeToggle] = useState(true);
  const [showToolbar, setShowToolbar] = useState(true);
  const [allowCopy, setAllowCopy] = useState(true);
  const [allowClear, setAllowClear] = useState(true);
  const [rows, setRows] = useState(8);
  
  const editorRef = useRef<MarkdownEditorRef>(null);
  
  const handleModeChange = (newMode: 'edit' | 'preview' | 'split') => {
    setMode(newMode);
    console.log('模式切换:', newMode);
  };
  
  const handleChange = (newValue: string) => {
    setValue(newValue);
    console.log('内容变化:', newValue.length, '字符');
  };
  
  const handleCopy = () => {
    console.log('内容已复制');
  };
  
  const handleClear = () => {
    console.log('内容已清空');
  };
  
  const handleFocus = () => {
    editorRef.current?.focus();
  };
  
  const handleGetValue = () => {
    const currentValue = editorRef.current?.getValue();
    console.log('当前内容:', currentValue);
    alert(`当前内容长度: ${currentValue?.length || 0} 字符`);
  };
  
  const handleSetValue = () => {
    const newValue = `# 新内容\n\n这是通过 ref 设置的新内容，时间: ${new Date().toLocaleTimeString()}`;
    editorRef.current?.setValue(newValue);
  };
  
  return (
    <div className="p-6 max-w-6xl mx-auto">
      <h1 className="text-3xl font-bold mb-6">MarkdownEditor 组件演示</h1>
      
      {/* 配置面板 */}
      <Card title="配置选项" className="mb-6">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <label className="block text-sm font-medium mb-2">模式 (mode)</label>
            <Select value={mode} onChange={setMode} className="w-full">
              <Option value="edit">编辑模式</Option>
              <Option value="preview">预览模式</Option>
              <Option value="split">分屏模式</Option>
            </Select>
          </div>
          
          <div>
            <label className="block text-sm font-medium mb-2">尺寸 (size)</label>
            <Select value={size} onChange={setSize} className="w-full">
              <Option value="small">小号</Option>
              <Option value="middle">中号</Option>
              <Option value="large">大号</Option>
            </Select>
          </div>
          
          <div>
            <label className="block text-sm font-medium mb-2">变体 (variant)</label>
            <Select value={variant} onChange={setVariant} className="w-full">
              <Option value="outlined">边框</Option>
              <Option value="borderless">无边框</Option>
              <Option value="filled">填充</Option>
            </Select>
          </div>
          
          <div>
            <label className="block text-sm font-medium mb-2">状态 (status)</label>
            <Select value={status} onChange={setStatus} className="w-full" allowClear>
              <Option value="error">错误</Option>
              <Option value="warning">警告</Option>
            </Select>
          </div>
          
          <div>
            <label className="block text-sm font-medium mb-2">行数 (rows)</label>
            <InputNumber
              value={rows}
              onChange={(value) => setRows(value || 8)}
              min={3}
              max={20}
              className="w-full"
            />
          </div>
          
          <div className="space-y-2">
            <div className="flex items-center space-x-2">
              <Switch checked={disabled} onChange={setDisabled} size="small" />
              <span className="text-sm">禁用 (disabled)</span>
            </div>
            <div className="flex items-center space-x-2">
              <Switch checked={readOnly} onChange={setReadOnly} size="small" />
              <span className="text-sm">只读 (readOnly)</span>
            </div>
            <div className="flex items-center space-x-2">
              <Switch checked={showModeToggle} onChange={setShowModeToggle} size="small" />
              <span className="text-sm">显示模式切换</span>
            </div>
            <div className="flex items-center space-x-2">
              <Switch checked={showToolbar} onChange={setShowToolbar} size="small" />
              <span className="text-sm">显示工具栏</span>
            </div>
            <div className="flex items-center space-x-2">
              <Switch checked={allowCopy} onChange={setAllowCopy} size="small" />
              <span className="text-sm">允许复制</span>
            </div>
            <div className="flex items-center space-x-2">
              <Switch checked={allowClear} onChange={setAllowClear} size="small" />
              <span className="text-sm">允许清空</span>
            </div>
          </div>
        </div>
        
        <Divider />
        
        <Space wrap>
          <Button onClick={handleFocus}>聚焦编辑器</Button>
          <Button onClick={handleGetValue}>获取当前值</Button>
          <Button onClick={handleSetValue}>设置新值</Button>
          <Button onClick={() => editorRef.current?.setMode('edit')}>切换到编辑模式</Button>
          <Button onClick={() => editorRef.current?.setMode('preview')}>切换到预览模式</Button>
        </Space>
      </Card>
      
      {/* 主要演示区域 */}
      <Card title="MarkdownEditor 组件">
        <MarkdownEditor
          ref={editorRef}
          value={value}
          onChange={handleChange}
          mode={mode}
          size={size}
          variant={variant}
          status={status}
          disabled={disabled}
          readOnly={readOnly}
          rows={rows}
          showModeToggle={showModeToggle}
          showToolbar={showToolbar}
          allowCopy={allowCopy}
          allowClear={allowClear}
          placeholder="请输入 Markdown 内容..."
          onModeChange={handleModeChange}
          onCopy={handleCopy}
          onClear={handleClear}
          onFocus={() => console.log('编辑器获得焦点')}
          onBlur={() => console.log('编辑器失去焦点')}
          onPressEnter={() => console.log('按下 Ctrl/Cmd + Enter')}
        />
      </Card>
      
      {/* API 说明 */}
      <Card title="API 说明" className="mt-6">
        <div className="prose max-w-none">
          <h3>主要特性</h3>
          <ul>
            <li><strong>完全兼容 Ant Design</strong>: 遵循 Ant Design 的 API 设计规范和命名约定</li>
            <li><strong>受控/非受控模式</strong>: 支持 value/defaultValue 模式，与 Input 组件保持一致</li>
            <li><strong>丰富的配置选项</strong>: 支持 size、variant、status 等标准属性</li>
            <li><strong>完整的回调函数</strong>: 提供 onChange、onFocus、onBlur 等标准事件</li>
            <li><strong>Ref 方法支持</strong>: 提供 focus、blur、getValue、setValue 等实例方法</li>
            <li><strong>Markdown 特有功能</strong>: 支持编辑/预览/分屏模式切换</li>
          </ul>
          
          <h3>与 Ant Design Input 的对比</h3>
          <p>本组件的 API 设计完全参考了 Ant Design Input 组件:</p>
          <ul>
            <li>基础属性: value, defaultValue, onChange, onBlur, onFocus</li>
            <li>状态属性: disabled, readOnly</li>
            <li>样式属性: size, variant, status</li>
            <li>布局属性: rows, autoSize (参考 TextArea)</li>
            <li>实例方法: focus, blur, select 等</li>
          </ul>
        </div>
      </Card>
    </div>
  );
};

export default MarkdownEditorDemo;