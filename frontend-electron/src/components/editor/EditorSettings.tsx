import { useState } from 'react'
import { useEditorSettingsStore } from '@/stores/editorSettings.store'

export function EditorSettings() {
  const [activeTab, setActiveTab] = useState<'content' | 'assist'>('content')
  const {
    fontFamily,
    fontSize,
    lineHeight,
    maxWidth,
    autoIndent,
    setFontFamily,
    setFontSize,
    setLineHeight,
    setMaxWidth,
    setAutoIndent,
  } = useEditorSettingsStore()

  return (
    <div className="w-80 bg-white border-l border-gray-200 flex flex-col">
      {/* 标签页 */}
      <div className="flex border-b border-gray-200">
        <button
          onClick={() => setActiveTab('content')}
          className={`flex-1 px-4 py-3 text-sm font-medium ${
            activeTab === 'content'
              ? 'text-blue-600 border-b-2 border-blue-600'
              : 'text-gray-600 hover:text-gray-900'
          }`}
        >
          章节内容
        </button>
        <button
          onClick={() => setActiveTab('assist')}
          className={`flex-1 px-4 py-3 text-sm font-medium ${
            activeTab === 'assist'
              ? 'text-blue-600 border-b-2 border-blue-600'
              : 'text-gray-600 hover:text-gray-900'
          }`}
        >
          辅助窗口
        </button>
      </div>

      {/* 内容区域 */}
      {activeTab === 'content' && (
        <div className="flex-1 overflow-auto p-6 space-y-6">
          {/* 字体选择 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              字体
            </label>
            <select
              value={fontFamily}
              onChange={(e) => setFontFamily(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="system-ui">汉仪旗黑（默认）</option>
              <option value="serif">宋体</option>
              <option value="sans-serif">黑体</option>
              <option value="monospace">等宽字体</option>
            </select>
          </div>

          {/* 字号滑块 */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-sm font-medium text-gray-700">字号</label>
              <span className="text-sm text-gray-500">{fontSize}px</span>
            </div>
            <input
              type="range"
              min="12"
              max="24"
              value={fontSize}
              onChange={(e) => setFontSize(Number(e.target.value))}
              className="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
            />
          </div>

          {/* 行高滑块 */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-sm font-medium text-gray-700">行高</label>
              <span className="text-sm text-gray-500">{lineHeight.toFixed(1)}</span>
            </div>
            <input
              type="range"
              min="1.2"
              max="2.5"
              step="0.1"
              value={lineHeight}
              onChange={(e) => setLineHeight(Number(e.target.value))}
              className="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
            />
          </div>

          {/* 行宽滑块 */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-sm font-medium text-gray-700">行宽</label>
              <span className="text-sm text-gray-500">{maxWidth}%</span>
            </div>
            <input
              type="range"
              min="60"
              max="100"
              value={maxWidth}
              onChange={(e) => setMaxWidth(Number(e.target.value))}
              className="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
            />
          </div>

          {/* 段间自动空1行 */}
          <div className="flex items-center">
            <input
              type="checkbox"
              id="autoIndent"
              checked={autoIndent}
              onChange={(e) => setAutoIndent(e.target.checked)}
              className="w-5 h-5 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
            />
            <label htmlFor="autoIndent" className="ml-3 text-sm font-medium text-gray-700">
              段间自动空1行
            </label>
          </div>
        </div>
      )}

      {activeTab === 'assist' && (
        <div className="flex-1 overflow-auto p-6">
          <p className="text-sm text-gray-500">辅助窗口功能开发中...</p>
        </div>
      )}
    </div>
  )
}
