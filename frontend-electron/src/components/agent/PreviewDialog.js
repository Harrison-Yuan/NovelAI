import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Badge } from '@/components/ui/badge';
import { useOperationHistoryStore } from '@/stores/operation-history.store';
import { BookOpen, FileText, Plus, Minus, Edit } from 'lucide-react';
export function PreviewDialog() {
    const { previewDialog, confirmPreview, rejectPreview } = useOperationHistoryStore();
    const { isOpen, operation } = previewDialog;
    if (!operation)
        return null;
    const renderPreviewContent = () => {
        switch (operation.type) {
            case 'create_volumes_and_chapters':
                return _jsx(VolumeChapterPreviewContent, { data: operation.previewData });
            case 'create_volume':
                return _jsx(SingleVolumePreviewContent, { data: operation.previewData });
            case 'create_chapter':
                return _jsx(SingleChapterPreviewContent, { data: operation.previewData });
            case 'update_chapter_content':
                return _jsx(ContentUpdatePreviewContent, { data: operation.previewData });
            default:
                return _jsx(DefaultPreviewContent, { data: operation.previewData });
        }
    };
    return (_jsx(Dialog, { open: isOpen, onOpenChange: (open) => !open && rejectPreview(), children: _jsxs(DialogContent, { className: "max-w-3xl max-h-[80vh]", children: [_jsx(DialogHeader, { children: _jsxs(DialogTitle, { className: "flex items-center gap-2", children: [_jsx("span", { className: "text-2xl", children: "\uD83E\uDD16" }), _jsx("span", { children: "Agent \u5EFA\u8BAE\u7684\u64CD\u4F5C" }), _jsx(Badge, { variant: "outline", children: getOperationLabel(operation.type) })] }) }), _jsx(ScrollArea, { className: "max-h-[60vh] pr-4", children: _jsxs("div", { className: "space-y-4", children: [_jsx("div", { className: "bg-blue-50 dark:bg-blue-950 p-4 rounded-lg", children: _jsx("p", { className: "text-sm text-blue-900 dark:text-blue-100", children: operation.description }) }), renderPreviewContent()] }) }), _jsxs(DialogFooter, { className: "gap-2", children: [_jsx(Button, { variant: "outline", onClick: rejectPreview, children: "\u62D2\u7EDD" }), _jsx(Button, { onClick: confirmPreview, children: "\u786E\u8BA4\u5E76\u5E94\u7528" })] })] }) }));
}
// 批量创建卷和章节预览
function VolumeChapterPreviewContent({ data }) {
    const totalChapters = data.volumes.reduce((sum, vol) => sum + vol.chapters.length, 0);
    return (_jsxs("div", { className: "space-y-4", children: [_jsxs("div", { className: "flex items-center gap-4 text-sm text-gray-600 dark:text-gray-400", children: [_jsxs("span", { children: ["\uD83D\uDCDA ", data.volumes.length, " \u4E2A\u5377"] }), _jsxs("span", { children: ["\uD83D\uDCC4 ", totalChapters, " \u4E2A\u7AE0\u8282"] })] }), _jsx("div", { className: "space-y-4", children: data.volumes.map((volume, volIdx) => (_jsxs("div", { className: "border rounded-lg p-4 space-y-3", children: [_jsxs("div", { className: "flex items-center gap-2", children: [_jsx(BookOpen, { className: "w-5 h-5 text-blue-600" }), _jsx("h3", { className: "font-semibold text-lg", children: volume.title }), _jsxs(Badge, { variant: "secondary", children: [volume.chapters.length, " \u7AE0"] })] }), _jsx("div", { className: "pl-7 space-y-2", children: volume.chapters.map((chapter, chIdx) => (_jsxs("div", { className: "flex items-start gap-2 text-sm", children: [_jsx(FileText, { className: "w-4 h-4 text-gray-400 mt-0.5" }), _jsxs("div", { className: "flex-1", children: [_jsx("div", { className: "font-medium", children: chapter.title }), chapter.content && (_jsx("div", { className: "text-gray-500 text-xs mt-1 line-clamp-2", children: chapter.content }))] })] }, chIdx))) })] }, volIdx))) })] }));
}
// 单个卷预览
function SingleVolumePreviewContent({ data }) {
    return (_jsx("div", { className: "border rounded-lg p-4", children: _jsxs("div", { className: "flex items-center gap-2", children: [_jsx(Plus, { className: "w-5 h-5 text-green-600" }), _jsx(BookOpen, { className: "w-5 h-5 text-blue-600" }), _jsx("span", { className: "font-semibold text-lg", children: data.title })] }) }));
}
// 单个章节预览
function SingleChapterPreviewContent({ data }) {
    return (_jsxs("div", { className: "border rounded-lg p-4 space-y-3", children: [_jsxs("div", { className: "flex items-center gap-2", children: [_jsx(Plus, { className: "w-5 h-5 text-green-600" }), _jsx(FileText, { className: "w-5 h-5 text-gray-600" }), _jsx("span", { className: "font-semibold", children: data.title })] }), data.volume_title && (_jsxs("div", { className: "text-sm text-gray-500", children: ["\u6240\u5C5E\u5377\uFF1A", data.volume_title] })), data.content && (_jsxs("div", { className: "bg-gray-50 dark:bg-gray-900 p-3 rounded text-sm", children: [_jsx("div", { className: "text-gray-500 mb-1", children: "\u521D\u59CB\u5185\u5BB9\uFF1A" }), _jsx("div", { className: "line-clamp-3", children: data.content })] }))] }));
}
// 内容更新预览
function ContentUpdatePreviewContent({ data }) {
    return (_jsxs("div", { className: "space-y-4", children: [_jsxs("div", { className: "flex items-center gap-2", children: [_jsx(Edit, { className: "w-5 h-5 text-orange-600" }), _jsx("span", { className: "font-semibold", children: data.chapter_title }), _jsx(Badge, { variant: data.mode === 'replace' ? 'destructive' : 'default', children: data.mode === 'replace' ? '替换' : '追加' })] }), _jsxs("div", { className: "grid grid-cols-2 gap-4", children: [data.mode === 'replace' && data.old_content && (_jsxs("div", { className: "space-y-2", children: [_jsxs("div", { className: "flex items-center gap-2 text-sm text-red-600", children: [_jsx(Minus, { className: "w-4 h-4" }), _jsx("span", { children: "\u539F\u5185\u5BB9" })] }), _jsx("div", { className: "bg-red-50 dark:bg-red-950 p-3 rounded text-sm max-h-60 overflow-y-auto", children: _jsx("pre", { className: "whitespace-pre-wrap font-mono text-xs", children: data.old_content }) })] })), _jsxs("div", { className: `space-y-2 ${data.mode === 'replace' ? '' : 'col-span-2'}`, children: [_jsxs("div", { className: "flex items-center gap-2 text-sm text-green-600", children: [_jsx(Plus, { className: "w-4 h-4" }), _jsx("span", { children: data.mode === 'replace' ? '新内容' : '追加内容' })] }), _jsx("div", { className: "bg-green-50 dark:bg-green-950 p-3 rounded text-sm max-h-60 overflow-y-auto", children: _jsx("pre", { className: "whitespace-pre-wrap font-mono text-xs", children: data.new_content }) })] })] }), _jsxs("div", { className: "flex items-center gap-4 text-sm text-gray-600", children: [data.mode === 'replace' && (_jsxs(_Fragment, { children: [_jsxs("span", { children: ["\u539F\u5B57\u6570: ", data.old_content?.length || 0] }), _jsx("span", { children: "\u2192" })] })), _jsxs("span", { children: ["\u65B0\u5B57\u6570: ", data.new_content?.length || 0] })] })] }));
}
// 默认预览
function DefaultPreviewContent({ data }) {
    return (_jsx("div", { className: "bg-gray-50 dark:bg-gray-900 p-4 rounded", children: _jsx("pre", { className: "text-sm whitespace-pre-wrap", children: JSON.stringify(data, null, 2) }) }));
}
// 获取操作标签
function getOperationLabel(type) {
    const labels = {
        create_volume: '创建卷',
        create_chapter: '创建章节',
        create_volumes_and_chapters: '批量创建',
        update_chapter_content: '更新内容',
        delete_volume: '删除卷',
        delete_chapter: '删除章节',
        rename_volume: '重命名卷',
        rename_chapter: '重命名章节'
    };
    return labels[type] || type;
}
