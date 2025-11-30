import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 大纲模板列表页
 */
import { useState, useEffect } from 'react';
import { useNovelStore } from '@/stores/novel.store';
import { novelApi } from '@/api/novel.api';
// 大纲分类（移到这里）
const outlineCategories = [
    { id: 'all', name: '全部' },
    { id: 'general', name: '总纲模板' },
    { id: 'detailed', name: '细纲模板' },
    { id: 'opening', name: '开头模板' },
];
import { Button } from '@/components/ui/button';
import { ImportTemplateDialog } from '@/components/dialogs/ImportTemplateDialog';
import { Search, TrendingUp, FileText, ChevronRight, Sparkles, Download, Trash2 } from 'lucide-react';
import { cn } from '@/lib/utils';
export function OutlineTemplates() {
    const { setCurrentView } = useNovelStore();
    const [selectedCategory, setSelectedCategory] = useState('all');
    const [searchQuery, setSearchQuery] = useState('');
    const [importDialogOpen, setImportDialogOpen] = useState(false);
    const [deleteConfirmId, setDeleteConfirmId] = useState(null);
    const [templates, setTemplates] = useState([]);
    const [loading, setLoading] = useState(true);
    // 从数据库加载模板
    useEffect(() => {
        loadTemplates();
    }, []);
    const loadTemplates = async () => {
        try {
            setLoading(true);
            const data = await novelApi.getOutlineTemplates();
            setTemplates(data);
        }
        catch (error) {
            console.error('加载模板失败:', error);
        }
        finally {
            setLoading(false);
        }
    };
    // 使用从数据库加载的模板
    const allTemplates = templates;
    // 动态计算分类数量
    const categoryCounts = allTemplates.reduce((acc, template) => {
        acc[template.category] = (acc[template.category] || 0) + 1;
        return acc;
    }, {});
    // 更新分类列表的数量
    const categoriesWithCount = outlineCategories.map(cat => ({
        ...cat,
        count: cat.id === 'all' ? allTemplates.length : (categoryCounts[cat.id] || 0)
    }));
    // 过滤模板
    const filteredTemplates = allTemplates.filter(template => {
        const matchCategory = selectedCategory === 'all' || template.category === selectedCategory;
        const matchSearch = template.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
            template.description.toLowerCase().includes(searchQuery.toLowerCase());
        return matchCategory && matchSearch;
    });
    // 处理模板点击
    const handleTemplateClick = (template) => {
        // ID 现在是 6 位字符串，直接使用
        setCurrentView('outline-detail', template.id);
    };
    // 处理导入成功
    const handleImportSuccess = () => {
        // 导入成功后重新加载模板列表
        loadTemplates();
    };
    // 处理删除模板
    const handleDeleteTemplate = (templateId, e) => {
        e.stopPropagation(); // 阻止事件冒泡
        // ID 现在是 6 位字符串
        setDeleteConfirmId(String(templateId));
    };
    // 确认删除
    const confirmDelete = async () => {
        if (deleteConfirmId) {
            try {
                // 使用统一的 API 调用
                await novelApi.deleteOutline(deleteConfirmId);
                // 重新加载模板列表
                await loadTemplates();
                setDeleteConfirmId(null);
            }
            catch (error) {
                console.error('删除模板失败:', error);
                // TODO: 显示错误提示给用户
            }
        }
    };
    return (_jsxs("div", { className: "h-full flex flex-col bg-background", children: [_jsx("div", { className: "flex-none border-b bg-card", children: _jsxs("div", { className: "max-w-7xl mx-auto px-6 py-6", children: [_jsxs("div", { className: "flex items-center justify-between mb-6", children: [_jsxs("div", { children: [_jsxs("h1", { className: "text-2xl font-bold flex items-center gap-2", children: [_jsx(Sparkles, { className: "w-6 h-6 text-primary" }), "\u5927\u7EB2\u6A21\u677F\u5E93"] }), _jsx("p", { className: "text-sm text-muted-foreground mt-1", children: "\u7CBE\u9009\u4F18\u8D28\u5927\u7EB2\u6A21\u677F\uFF0C\u52A9\u4F60\u5FEB\u901F\u6784\u5EFA\u6545\u4E8B\u6846\u67B6" })] }), _jsxs(Button, { onClick: () => setImportDialogOpen(true), className: "flex items-center gap-2", children: [_jsx(Download, { className: "w-4 h-4" }), "\u5BFC\u5165\u6A21\u677F"] })] }), _jsxs("div", { className: "relative", children: [_jsx(Search, { className: "absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" }), _jsx("input", { type: "text", placeholder: "\u641C\u7D22\u6A21\u677F\u540D\u79F0\u6216\u63CF\u8FF0...", value: searchQuery, onChange: (e) => setSearchQuery(e.target.value), className: "w-full pl-10 pr-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary" })] })] }) }), _jsx("div", { className: "flex-1 overflow-auto", children: _jsxs("div", { className: "max-w-7xl mx-auto px-6 py-6", children: [_jsx("div", { className: "flex gap-2 mb-6 flex-wrap", children: categoriesWithCount.map(category => (_jsxs(Button, { variant: selectedCategory === category.id ? 'default' : 'outline', size: "sm", onClick: () => setSelectedCategory(category.id), className: "rounded-full", children: [category.name, category.count !== undefined && (_jsxs("span", { className: "ml-1 text-xs opacity-70", children: ["(", category.count, ")"] }))] }, category.id))) }), loading ? (_jsxs("div", { className: "text-center py-20", children: [_jsx("div", { className: "inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-primary" }), _jsx("p", { className: "text-muted-foreground mt-4", children: "\u52A0\u8F7D\u6A21\u677F\u4E2D..." })] })) : filteredTemplates.length > 0 ? (_jsx("div", { className: "grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4", children: filteredTemplates.map(template => (_jsxs("div", { onClick: () => handleTemplateClick(template), className: cn("group relative bg-card border rounded-lg p-5 cursor-pointer", "transition-all duration-200", "hover:shadow-lg hover:border-primary/50 hover:-translate-y-1"), children: [_jsxs("div", { className: "flex flex-col h-full", children: [_jsxs("div", { className: "flex items-start justify-between mb-3", children: [_jsxs("div", { className: "flex-1", children: [_jsx("h3", { className: "font-semibold text-lg mb-1 group-hover:text-primary transition-colors", children: template.name }), _jsx("p", { className: "text-sm text-muted-foreground line-clamp-2", children: template.description })] }), _jsx(ChevronRight, { className: "w-5 h-5 text-muted-foreground group-hover:text-primary group-hover:translate-x-1 transition-all flex-none ml-2" })] }), _jsxs("div", { className: "mt-auto pt-4 border-t flex items-center justify-between text-xs text-muted-foreground", children: [_jsxs("div", { className: "flex items-center gap-4", children: [_jsxs("div", { className: "flex items-center gap-1", children: [_jsx(TrendingUp, { className: "w-3.5 h-3.5" }), _jsxs("span", { children: [template.usageCount?.toLocaleString(), " \u6B21\u4F7F\u7528"] })] }), _jsxs("div", { className: "flex items-center gap-1", children: [_jsx(FileText, { className: "w-3.5 h-3.5" }), _jsx("span", { children: template.author })] })] }), _jsx(Button, { variant: "ghost", size: "sm", onClick: (e) => handleDeleteTemplate(template.id, e), className: "h-7 w-7 p-0 hover:bg-destructive/10 hover:text-destructive", children: _jsx(Trash2, { className: "w-3.5 h-3.5" }) })] })] }), _jsx("div", { className: "absolute inset-0 rounded-lg bg-primary/5 opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none" })] }, template.id))) })) : (_jsxs("div", { className: "text-center py-20", children: [_jsx(FileText, { className: "w-16 h-16 mx-auto text-muted-foreground/30 mb-4" }), _jsx("p", { className: "text-muted-foreground", children: "\u672A\u627E\u5230\u76F8\u5173\u6A21\u677F" }), _jsx("p", { className: "text-sm text-muted-foreground/70 mt-1", children: "\u8BD5\u8BD5\u5176\u4ED6\u641C\u7D22\u8BCD\u6216\u5206\u7C7B" })] }))] }) }), _jsx(ImportTemplateDialog, { open: importDialogOpen, onOpenChange: setImportDialogOpen, onImportSuccess: handleImportSuccess }), deleteConfirmId && (_jsx("div", { className: "fixed inset-0 bg-black/50 flex items-center justify-center z-50", children: _jsxs("div", { className: "bg-card border rounded-lg p-6 max-w-md w-full mx-4", children: [_jsx("h3", { className: "text-lg font-semibold mb-2", children: "\u786E\u8BA4\u5220\u9664" }), _jsx("p", { className: "text-sm text-muted-foreground mb-6", children: "\u786E\u5B9A\u8981\u5220\u9664\u8FD9\u4E2A\u6A21\u677F\u5417\uFF1F\u6B64\u64CD\u4F5C\u65E0\u6CD5\u64A4\u9500\u3002" }), _jsxs("div", { className: "flex justify-end gap-3", children: [_jsx(Button, { variant: "outline", onClick: () => setDeleteConfirmId(null), children: "\u53D6\u6D88" }), _jsx(Button, { variant: "destructive", onClick: confirmDelete, children: "\u5220\u9664" })] })] }) }))] }));
}
