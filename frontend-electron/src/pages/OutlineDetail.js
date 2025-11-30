import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 大纲模板详情页
 */
import { useState, useEffect } from 'react';
import { useNovelStore } from '@/stores/novel.store';
import { novelApi } from '@/api/novel.api';
import { MarkmapView } from '@/components/outline/MarkmapView';
import { Button } from '@/components/ui/button';
import { ArrowLeft, Download, Share2, TrendingUp, FileText, Sparkles, Loader2 } from 'lucide-react';
export function OutlineDetail() {
    const { currentTemplateId, setCurrentView } = useNovelStore();
    const [template, setTemplate] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    // 从 API 加载模板详情
    useEffect(() => {
        if (!currentTemplateId) {
            setLoading(false);
            return;
        }
        const loadTemplate = async () => {
            try {
                setLoading(true);
                const data = await novelApi.getOutlineTemplateDetail(currentTemplateId);
                console.log('模板数据:', data);
                console.log('mindMap:', data?.mindMap);
                setTemplate(data);
            }
            catch (err) {
                console.error('加载模板详情失败:', err);
                setError('加载模板详情失败');
            }
            finally {
                setLoading(false);
            }
        };
        loadTemplate();
    }, [currentTemplateId]);
    if (loading) {
        return (_jsx("div", { className: "h-full flex items-center justify-center", children: _jsxs("div", { className: "text-center", children: [_jsx(Loader2, { className: "w-8 h-8 mx-auto text-primary animate-spin mb-4" }), _jsx("p", { className: "text-muted-foreground", children: "\u52A0\u8F7D\u4E2D..." })] }) }));
    }
    if (error || !template) {
        return (_jsx("div", { className: "h-full flex items-center justify-center", children: _jsxs("div", { className: "text-center", children: [_jsx(FileText, { className: "w-16 h-16 mx-auto text-muted-foreground/30 mb-4" }), _jsx("p", { className: "text-muted-foreground", children: error || '模板不存在' }), _jsxs(Button, { variant: "outline", className: "mt-4", onClick: () => setCurrentView('outline-templates'), children: [_jsx(ArrowLeft, { className: "w-4 h-4 mr-2" }), "\u8FD4\u56DE\u5217\u8868"] })] }) }));
    }
    return (_jsxs("div", { className: "h-full flex flex-col bg-background", children: [_jsx("div", { className: "flex-none border-b bg-card", children: _jsx("div", { className: "px-6 py-4", children: _jsxs("div", { className: "flex items-center justify-between", children: [_jsxs("div", { className: "flex items-center gap-4", children: [_jsxs(Button, { variant: "ghost", size: "sm", onClick: () => setCurrentView('outline-templates'), children: [_jsx(ArrowLeft, { className: "w-4 h-4 mr-2" }), "\u8FD4\u56DE"] }), _jsx("div", { className: "border-l h-8" }), _jsxs("div", { children: [_jsxs("h1", { className: "text-xl font-bold flex items-center gap-2", children: [_jsx(Sparkles, { className: "w-5 h-5 text-primary" }), template.title] }), _jsx("p", { className: "text-sm text-muted-foreground mt-1", children: template.description })] })] }), _jsxs("div", { className: "flex items-center gap-2", children: [_jsxs("div", { className: "flex items-center gap-4 text-sm text-muted-foreground mr-4", children: [_jsxs("div", { className: "flex items-center gap-1", children: [_jsx(TrendingUp, { className: "w-4 h-4" }), _jsxs("span", { children: [template.usageCount?.toLocaleString(), " \u6B21\u4F7F\u7528"] })] }), _jsxs("div", { className: "flex items-center gap-1", children: [_jsx(FileText, { className: "w-4 h-4" }), _jsx("span", { children: template.author })] })] }), _jsxs(Button, { variant: "outline", size: "sm", children: [_jsx(Share2, { className: "w-4 h-4 mr-2" }), "\u5206\u4EAB"] }), _jsxs(Button, { size: "sm", children: [_jsx(Download, { className: "w-4 h-4 mr-2" }), "\u4F7F\u7528\u6A21\u677F"] })] })] }) }) }), _jsx("div", { className: "flex-1 overflow-hidden", children: template.mindMap ? (_jsx(MarkmapView, { rootNode: template.mindMap })) : (_jsx("div", { className: "h-full flex items-center justify-center", children: _jsxs("div", { className: "text-center", children: [_jsx(FileText, { className: "w-16 h-16 mx-auto text-muted-foreground/30 mb-4" }), _jsx("p", { className: "text-muted-foreground", children: "\u8BE5\u6A21\u677F\u6682\u65E0\u601D\u7EF4\u5BFC\u56FE\u6570\u636E" })] }) })) })] }));
}
