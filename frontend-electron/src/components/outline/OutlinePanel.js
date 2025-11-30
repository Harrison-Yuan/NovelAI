import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect, useState } from 'react';
import { novelApi } from '@/api/novel.api';
import { X, ChevronDown, ChevronRight, FolderOpen, Folder } from 'lucide-react';
import { cn } from '@/lib/utils';
import { mindmapToMarkdown } from '@/utils/mindmapToMarkdown';
import { useEditor, EditorContent } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import { Markdown } from 'tiptap-markdown';
// 分类映射
const CATEGORY_NAMES = {
    general: '总纲模板',
    detail: '细纲模板',
    detailed: '细纲模板', // 兼容 detailed
    opening: '开头模板',
};
export function OutlinePanel({ onClose }) {
    const [templates, setTemplates] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [selectedTemplate, setSelectedTemplate] = useState(null);
    const [loadingDetail, setLoadingDetail] = useState(false);
    const [expandedCategories, setExpandedCategories] = useState(new Set(['general', 'detail', 'detailed', 'opening']));
    // 使用 TipTap 编辑器（只读模式）展示 Markdown
    const editor = useEditor({
        extensions: [
            StarterKit,
            Markdown.configure({
                html: false,
                transformPastedText: false,
                transformCopiedText: false,
            }),
        ],
        content: '# 大纲预览\n\n请从右侧选择一个大纲模板查看详情。',
        editable: false, // 只读模式
        editorProps: {
            attributes: {
                class: 'prose prose-sm max-w-none focus:outline-none',
            },
        },
    });
    useEffect(() => {
        loadTemplates();
    }, []);
    const loadTemplates = async () => {
        try {
            setLoading(true);
            const data = await novelApi.getOutlineTemplates();
            setTemplates(data);
        }
        catch (err) {
            setError(err instanceof Error ? err.message : '加载失败');
            console.error('加载大纲模板失败:', err);
        }
        finally {
            setLoading(false);
        }
    };
    // 切换分类展开/收起
    const toggleCategory = (category) => {
        setExpandedCategories(prev => {
            const newSet = new Set(prev);
            if (newSet.has(category)) {
                newSet.delete(category);
            }
            else {
                newSet.add(category);
            }
            return newSet;
        });
    };
    // 按分类分组模板
    const groupedTemplates = templates.reduce((acc, template) => {
        const category = template.category || 'general';
        if (!acc[category]) {
            acc[category] = [];
        }
        acc[category].push(template);
        return acc;
    }, {});
    const handleTemplateClick = async (template) => {
        try {
            setSelectedTemplate(template);
            setLoadingDetail(true);
            // 获取模板详情
            const detail = await novelApi.getOutlineTemplateDetail(template.id);
            console.log('大纲模板详情:', detail);
            console.log('mindMap 数据:', detail?.mindMap);
            // 将思维导图数据转换为 Markdown
            const markdown = mindmapToMarkdown(detail);
            console.log('转换后的 Markdown:', markdown);
            // 更新编辑器内容
            if (editor) {
                editor.commands.setContent(markdown);
            }
        }
        catch (err) {
            console.error('获取模板详情失败:', err);
            if (editor) {
                editor.commands.setContent('# 加载失败\n\n无法加载该大纲模板的详情。');
            }
        }
        finally {
            setLoadingDetail(false);
        }
    };
    return (_jsxs("div", { className: "flex h-full border-l border-gray-200", children: [_jsxs("div", { className: "w-[300px] bg-white flex flex-col border-r border-gray-200", children: [_jsxs("div", { className: "flex items-center justify-between px-4 py-3 border-b border-gray-200", children: [_jsx("h2", { className: "text-sm font-semibold text-gray-900", children: "\u5927\u7EB2\u9884\u89C8" }), _jsx("button", { onClick: onClose, className: "p-1 hover:bg-gray-100 rounded transition-colors", title: "\u5173\u95ED", children: _jsx(X, { className: "w-4 h-4 text-gray-500" }) })] }), _jsx("div", { className: "flex-1 overflow-y-auto px-4 py-4", children: loadingDetail ? (_jsx("div", { className: "flex items-center justify-center h-32", children: _jsx("div", { className: "text-sm text-gray-500", children: "\u52A0\u8F7D\u4E2D..." }) })) : (_jsx(EditorContent, { editor: editor })) })] }), _jsxs("div", { className: "w-[162px] bg-white flex flex-col", children: [_jsx("div", { className: "px-3 py-3 border-b border-gray-200", children: _jsx("h2", { className: "text-sm font-semibold text-gray-900", children: "\u5927\u7EB2\u6A21\u677F" }) }), _jsx("div", { className: "flex-1 overflow-y-auto", children: loading ? (_jsx("div", { className: "flex items-center justify-center h-32", children: _jsx("div", { className: "text-xs text-gray-500", children: "\u52A0\u8F7D\u4E2D..." }) })) : error ? (_jsx("div", { className: "flex items-center justify-center h-32 px-2", children: _jsx("div", { className: "text-xs text-red-500 text-center", children: error }) })) : templates.length === 0 ? (_jsx("div", { className: "flex flex-col items-center justify-center h-32 px-2 text-center", children: _jsx("p", { className: "text-xs text-gray-500", children: "\u6682\u65E0\u6A21\u677F" }) })) : (_jsx("div", { children: Object.entries(groupedTemplates).map(([category, categoryTemplates]) => {
                                const isExpanded = expandedCategories.has(category);
                                const categoryName = CATEGORY_NAMES[category] || category;
                                return (_jsxs("div", { children: [_jsxs("button", { onClick: () => toggleCategory(category), className: "w-full flex items-center gap-1.5 px-3 py-2 text-left hover:bg-gray-50 transition-colors border-b border-gray-100", children: [isExpanded ? (_jsx(FolderOpen, { className: "w-4 h-4 text-gray-600 flex-shrink-0" })) : (_jsx(Folder, { className: "w-4 h-4 text-gray-600 flex-shrink-0" })), _jsx("span", { className: "text-xs font-medium text-gray-900 flex-1", children: categoryName }), isExpanded ? (_jsx(ChevronDown, { className: "w-3.5 h-3.5 text-gray-400 flex-shrink-0" })) : (_jsx(ChevronRight, { className: "w-3.5 h-3.5 text-gray-400 flex-shrink-0" }))] }), isExpanded && (_jsx("div", { children: categoryTemplates.map((template) => (_jsx("button", { onClick: () => handleTemplateClick(template), className: cn('w-full pl-8 pr-3 py-2 text-left transition-colors', 'border-b border-gray-50 last:border-b-0', selectedTemplate?.id === template.id
                                                    ? 'bg-blue-50 text-blue-700'
                                                    : 'hover:bg-gray-50 text-gray-700'), children: _jsx("h3", { className: "text-xs truncate", children: template.title }) }, template.id))) }))] }, category));
                            }) })) }), _jsx("div", { className: "px-2 py-2 border-t border-gray-200", children: _jsx("button", { onClick: loadTemplates, className: "w-full px-2 py-1.5 text-xs text-gray-700 bg-gray-50 hover:bg-gray-100 rounded transition-colors", children: "\u5237\u65B0" }) })] })] }));
}
