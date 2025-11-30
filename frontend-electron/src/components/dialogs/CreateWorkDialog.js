import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useState } from 'react';
import { useNovelStore } from '@/stores/novel.store';
import { novelApi } from '@/api/novel.api';
import { Button } from '@/components/ui/button';
import { X, Upload } from 'lucide-react';
import { GenreSelector } from '@/components/selectors/GenreSelector';
import { StyleSelector } from '@/components/selectors/StyleSelector';
export function CreateWorkDialog({ open, onOpenChange }) {
    const { setCurrentNovel } = useNovelStore();
    const [title, setTitle] = useState('');
    const [description, setDescription] = useState('');
    const [genre, setGenre] = useState('');
    const [writingStyle, setWritingStyle] = useState('');
    const [coreSellingPoint, setCoreSellingPoint] = useState('');
    const [targetAudience, setTargetAudience] = useState('');
    const [protagonistArchetype, setProtagonistArchetype] = useState('');
    const [coreTheme, setCoreTheme] = useState('');
    const [platform, setPlatform] = useState('');
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');
    const handleCreate = async () => {
        if (!title.trim()) {
            setError('请输入作品名称');
            return;
        }
        if (!genre) {
            setError('请选择小说类型');
            return;
        }
        if (!writingStyle) {
            setError('请选择写作风格');
            return;
        }
        setLoading(true);
        setError('');
        try {
            // 获取选择器的显示名称
            const genreOptions = {
                'xuanhuan': '玄幻修仙',
                'urban': '都市言情',
                'scifi': '科幻未来',
                'wuxia': '武侠仙侠',
                'history': '历史军事',
                'game': '游戏竞技',
                'mystery': '悬疑推理',
                'other': '其他'
            };
            const styleOptions = {
                'shuangwen': '爽文',
                'nuewen': '虐文',
                'humor': '轻松幽默',
                'serious': '严肃正剧',
                'suspense': '悬疑烧脑',
                'healing': '温馨治愈'
            };
            // 使用统一的 API 调用（使用后端字段名）
            const newWork = await novelApi.createWork({
                work_name: title.trim(),
                novel_genre: genreOptions[genre] || genre,
                writing_style: styleOptions[writingStyle] || writingStyle,
                core_selling_point: coreSellingPoint,
                target_audience: targetAudience,
                protagonist_archetype: protagonistArchetype,
                core_theme: coreTheme,
                status: 'draft',
            });
            // 设置为当前作品
            setCurrentNovel({
                id: newWork.id,
                work_name: newWork.work_name,
                novel_genre: newWork.novel_genre,
                writing_style: newWork.writing_style,
                status: newWork.status,
                total_words: 0,
                chapters: [],
                volumes: [],
            });
            // 重置表单
            setTitle('');
            setDescription('');
            setGenre('');
            setWritingStyle('');
            setCoreSellingPoint('');
            setTargetAudience('');
            setProtagonistArchetype('');
            setCoreTheme('');
            setPlatform('');
            onOpenChange(false);
        }
        catch (err) {
            setError(err instanceof Error ? err.message : '创建失败，请重试');
        }
        finally {
            setLoading(false);
        }
    };
    if (!open)
        return null;
    return (_jsx("div", { className: "fixed inset-0 bg-black/50 flex items-center justify-center z-50", children: _jsxs("div", { className: "bg-white rounded-lg shadow-lg w-full max-w-2xl mx-4 max-h-[90vh] overflow-y-auto", children: [_jsxs("div", { className: "flex items-center justify-between p-6 border-b", children: [_jsx("h2", { className: "text-xl font-semibold", children: "\u65B0\u5EFA\u9605\u6587\u4F5C\u54C1" }), _jsx("button", { onClick: () => onOpenChange(false), className: "p-1 hover:bg-gray-100 rounded-md transition-colors", children: _jsx(X, { className: "w-5 h-5" }) })] }), _jsxs("div", { className: "p-6 space-y-6", children: [_jsxs("div", { className: "flex gap-6", children: [_jsxs("div", { className: "flex-shrink-0", children: [_jsxs("div", { className: "w-32 h-40 bg-gray-100 rounded-lg border-2 border-dashed border-gray-300 flex flex-col items-center justify-center cursor-pointer hover:bg-gray-50 transition-colors", children: [_jsx(Upload, { className: "w-8 h-8 text-gray-400 mb-2" }), _jsx("span", { className: "text-xs text-gray-500 text-center px-2", children: "\u4E0A\u4F20\u5C01\u9762" })] }), _jsx("p", { className: "text-xs text-gray-500 mt-3 text-center", children: "\u4F5C\u54C1\u540D\u79F0" }), _jsx("p", { className: "text-xs text-gray-500 mt-1 text-center", children: "\u53EF\u5728\u4F5C\u54C1\u8BBE\u7F6E\u4E2D\u4FEE\u6539" })] }), _jsxs("div", { className: "flex-1 space-y-4", children: [_jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-2", children: "\u4F5C\u54C1\u540D\u79F0" }), _jsx("input", { type: "text", value: title, onChange: (e) => setTitle(e.target.value), placeholder: "\u4F5C\u5BB6Pi1yBG\u7684\u7B2C2\u672C\u4F5C\u54C1", maxLength: 15, className: "w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500" }), _jsxs("div", { className: "text-right text-xs text-gray-500 mt-1", children: [title.length, " / 15"] })] }), _jsxs("div", { children: [_jsxs("label", { className: "block text-sm font-medium text-gray-700 mb-2", children: ["\u9996\u53D1\u5E73\u53F0 ", _jsx("span", { className: "text-red-500", children: "*" })] }), _jsxs("select", { value: platform, onChange: (e) => setPlatform(e.target.value), className: "w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500", children: [_jsx("option", { value: "", children: "\u8BF7\u9009\u62E9" }), _jsx("option", { value: "qidian", children: "\u8D77\u70B9\u4E2D\u6587\u7F51" }), _jsx("option", { value: "jjwxc", children: "\u664B\u6C5F\u6587\u5B66\u57CE" }), _jsx("option", { value: "zongheng", children: "\u7EB5\u6A2A\u4E2D\u6587\u7F51" }), _jsx("option", { value: "other", children: "\u5176\u4ED6" })] })] })] })] }), _jsx("div", { className: "border-t" }), _jsxs("div", { className: "space-y-4", children: [_jsxs("div", { children: [_jsxs("label", { className: "block text-sm font-medium text-gray-700 mb-2", children: ["\u5C0F\u8BF4\u7C7B\u578B ", _jsx("span", { className: "text-red-500", children: "*" })] }), _jsx(GenreSelector, { value: genre, onChange: setGenre })] }), _jsxs("div", { children: [_jsxs("label", { className: "block text-sm font-medium text-gray-700 mb-2", children: ["\u5199\u4F5C\u98CE\u683C ", _jsx("span", { className: "text-red-500", children: "*" })] }), _jsx(StyleSelector, { value: writingStyle, onChange: setWritingStyle })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-2", children: "\u6838\u5FC3\u5356\u70B9" }), _jsx("input", { type: "text", value: coreSellingPoint, onChange: (e) => setCoreSellingPoint(e.target.value), placeholder: "\u4F8B\u5982\uFF1A\u5E9F\u6750\u9006\u88AD\u3001\u7CFB\u7EDF\u8F85\u52A9\u3001\u7A7F\u8D8A\u91CD\u751F", className: "w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500" })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-2", children: "\u76EE\u6807\u8BFB\u8005" }), _jsx("input", { type: "text", value: targetAudience, onChange: (e) => setTargetAudience(e.target.value), placeholder: "\u4F8B\u5982\uFF1A18-35\u5C81\u7537\u6027\u3001\u90FD\u5E02\u767D\u9886\u5973\u6027", className: "w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500" })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-2", children: "\u4E3B\u89D2\u539F\u578B" }), _jsx("input", { type: "text", value: protagonistArchetype, onChange: (e) => setProtagonistArchetype(e.target.value), placeholder: "\u4F8B\u5982\uFF1A\u5E9F\u6750\u9006\u88AD\u578B\u3001\u5929\u624D\u578B\u3001\u590D\u4EC7\u8005", className: "w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500" })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-2", children: "\u6838\u5FC3\u4E3B\u9898" }), _jsx("input", { type: "text", value: coreTheme, onChange: (e) => setCoreTheme(e.target.value), placeholder: "\u4F8B\u5982\uFF1A\u6C38\u4E0D\u653E\u5F03\u3001\u9006\u5929\u6539\u547D\u3001\u5B88\u62A4\u6B63\u4E49", className: "w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500" })] })] }), _jsx("div", { className: "bg-blue-50 border border-blue-200 rounded-md p-3", children: _jsx("p", { className: "text-sm text-blue-800", children: "\uD83D\uDCA1 \u521B\u5EFA\u540E\u5C06\u81EA\u52A8\u6784\u5EFA\u4F5C\u54C1\u7D22\u5F15\uFF0C\u65B9\u4FBFAI\u66F4\u597D\u5730\u7406\u89E3\u60A8\u7684\u4F5C\u54C1" }) }), error && (_jsx("div", { className: "bg-red-50 border border-red-200 rounded-md p-3", children: _jsx("p", { className: "text-sm text-red-800", children: error }) }))] }), _jsxs("div", { className: "flex justify-end gap-3 p-6 border-t bg-gray-50", children: [_jsx(Button, { variant: "outline", onClick: () => onOpenChange(false), disabled: loading, children: "\u53D6\u6D88" }), _jsx(Button, { onClick: handleCreate, disabled: loading, className: "bg-blue-500 hover:bg-blue-600 text-white", children: loading ? '创建中...' : '新建阅文作品' })] })] }) }));
}
