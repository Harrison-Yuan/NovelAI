import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { useState, useRef } from 'react';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Upload, FileText, AlertCircle, CheckCircle } from 'lucide-react';
import { novelImportApi } from '../../api/novel-import.api';
export function ImportNovelDialog({ open, onOpenChange, onImportSuccess }) {
    const [file, setFile] = useState(null);
    const [workName, setWorkName] = useState('');
    const [importing, setImporting] = useState(false);
    const [importResult, setImportResult] = useState(null);
    const [error, setError] = useState('');
    const fileInputRef = useRef(null);
    const [options, setOptions] = useState({
        target_chapter_length: 3000,
        min_chapter_length: 1000,
        auto_extract_characters: true,
        auto_extract_conflicts: true,
        build_index: true
    });
    // 处理文件选择
    const handleFileSelect = (event) => {
        const selectedFile = event.target.files?.[0];
        if (selectedFile) {
            // 验证文件类型
            const allowedTypes = ['.txt'];
            const fileExtension = selectedFile.name.toLowerCase().substring(selectedFile.name.lastIndexOf('.'));
            if (!allowedTypes.includes(fileExtension)) {
                setError('仅支持 .txt 格式的文件');
                return;
            }
            // 验证文件大小 (最大 50MB)
            if (selectedFile.size > 50 * 1024 * 1024) {
                setError('文件大小不能超过 50MB');
                return;
            }
            setFile(selectedFile);
            setError('');
            // 如果没有设置作品名，使用文件名
            if (!workName) {
                const nameWithoutExt = selectedFile.name.substring(0, selectedFile.name.lastIndexOf('.'));
                setWorkName(nameWithoutExt);
            }
        }
    };
    // 处理导入
    const handleImport = async () => {
        if (!file || !workName.trim()) {
            setError('请选择文件并输入作品名称');
            return;
        }
        try {
            setImporting(true);
            setError('');
            setImportResult(null);
            // 使用 API 模块进行调用
            const result = await novelImportApi.importFile(file, workName.trim(), options);
            if (!result?.task_id) {
                throw new Error('导入接口未返回任务ID，无法跟踪进度');
            }
            // 后台任务模式：立即返回 task_id
            setImportResult({ task_id: result.task_id, work_name: workName.trim() });
            // 通知父组件上传成功（传递 task_id 和 work_name）
            if (onImportSuccess) {
                onImportSuccess(result.task_id, workName.trim());
            }
        }
        catch (err) {
            console.error('导入失败:', err);
            // 提取后端返回的详细错误信息
            const errorMsg = err.backendMessage || err.response?.data?.detail || err.message || '导入失败，请重试';
            setError(errorMsg);
        }
        finally {
            setImporting(false);
        }
    };
    // 重置状态
    const handleClose = () => {
        if (!importing) {
            setFile(null);
            setWorkName('');
            setError('');
            setImportResult(null);
            if (fileInputRef.current) {
                fileInputRef.current.value = '';
            }
            onOpenChange(false);
        }
    };
    // 格式化文件大小
    const formatFileSize = (bytes) => {
        if (bytes === 0)
            return '0 B';
        const k = 1024;
        const sizes = ['B', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    };
    return (_jsx(Dialog, { open: open, onOpenChange: handleClose, children: _jsxs(DialogContent, { className: "max-w-md", children: [_jsx(DialogHeader, { children: _jsxs(DialogTitle, { className: "flex items-center gap-2", children: [_jsx(Upload, { className: "w-5 h-5" }), "\u5BFC\u5165\u5C0F\u8BF4"] }) }), _jsxs("div", { className: "space-y-4", children: [importResult && (_jsxs("div", { className: "space-y-4", children: [_jsxs("div", { className: "flex items-center gap-2 text-green-600", children: [_jsx(CheckCircle, { className: "w-5 h-5" }), _jsx("span", { className: "font-medium", children: importResult.task_id ? '上传成功！' : '导入成功！' })] }), importResult.task_id && (_jsxs("div", { className: "bg-blue-50 border border-blue-200 rounded-lg p-4", children: [_jsx("p", { className: "text-sm text-blue-800", children: "\u6587\u4EF6\u5DF2\u4E0A\u4F20\uFF0C\u6B63\u5728\u540E\u53F0\u5904\u7406\u7AE0\u8282\u62C6\u5206..." }), _jsx("p", { className: "text-sm text-blue-700 mt-2", children: "\u60A8\u53EF\u4EE5\u5728\u4F5C\u54C1\u5217\u8868\u4E2D\u67E5\u770B\u5904\u7406\u8FDB\u5EA6" }), _jsx(Button, { onClick: handleClose, className: "mt-3 w-full", children: "\u5173\u95ED" })] })), !importResult.task_id && (_jsxs(_Fragment, { children: [importResult.encoding_info?.converted_to_utf8 && (_jsx("div", { className: "bg-blue-50 border border-blue-200 rounded-lg p-3", children: _jsxs("div", { className: "flex items-start gap-2", children: [_jsx("div", { className: "w-4 h-4 bg-blue-500 rounded-full flex-shrink-0 mt-0.5" }), _jsxs("div", { className: "text-sm", children: [_jsx("p", { className: "text-blue-800 font-medium", children: "\u7F16\u7801\u81EA\u52A8\u8F6C\u6362" }), _jsxs("p", { className: "text-blue-700", children: ["\u6587\u4EF6\u539F\u59CB\u7F16\u7801\uFF1A", importResult.encoding_info.original_encoding, "\uFF0C\u5DF2\u81EA\u52A8\u8F6C\u6362\u4E3A UTF-8 \u786E\u4FDD\u6B63\u786E\u663E\u793A"] })] })] }) })), _jsxs("div", { className: "bg-green-50 border border-green-200 rounded-lg p-4", children: [_jsx("h4", { className: "font-medium text-green-800 mb-2", children: "\u5BFC\u5165\u7EDF\u8BA1" }), _jsxs("div", { className: "grid grid-cols-2 gap-4 text-sm", children: [_jsxs("div", { children: [_jsx("span", { className: "text-green-700", children: "\u7AE0\u8282\u6570\uFF1A" }), _jsx("span", { className: "font-medium", children: importResult.import_stats?.total_chapters || 0 })] }), _jsxs("div", { children: [_jsx("span", { className: "text-green-700", children: "\u603B\u5B57\u6570\uFF1A" }), _jsx("span", { className: "font-medium", children: importResult.import_stats?.total_words || 0 })] }), _jsxs("div", { children: [_jsx("span", { className: "text-green-700", children: "\u89D2\u8272\u6570\uFF1A" }), _jsx("span", { className: "font-medium", children: importResult.import_stats?.characters_found || 0 })] }), _jsxs("div", { children: [_jsx("span", { className: "text-green-700", children: "\u77DB\u76FE\u6570\uFF1A" }), _jsx("span", { className: "font-medium", children: importResult.import_stats?.conflicts_found || 0 })] })] })] })] }))] })), !importResult && (_jsxs(_Fragment, { children: [_jsxs("div", { className: "space-y-2", children: [_jsx("label", { htmlFor: "file-upload", className: "text-sm font-medium", children: "\u9009\u62E9\u6587\u4EF6" }), _jsxs("div", { className: "border-2 border-dashed border-gray-300 rounded-lg p-6 text-center hover:border-blue-400 transition-colors", children: [_jsx("input", { ref: fileInputRef, id: "file-upload", type: "file", accept: ".txt", onChange: handleFileSelect, className: "hidden" }), file ? (_jsxs("div", { className: "space-y-2", children: [_jsx(FileText, { className: "w-8 h-8 text-blue-500 mx-auto" }), _jsxs("div", { children: [_jsx("p", { className: "font-medium text-gray-900", children: file.name }), _jsx("p", { className: "text-sm text-gray-500", children: formatFileSize(file.size) })] }), _jsx(Button, { variant: "outline", size: "sm", onClick: () => fileInputRef.current?.click(), children: "\u91CD\u65B0\u9009\u62E9" })] })) : (_jsxs("div", { className: "space-y-2", children: [_jsx(Upload, { className: "w-8 h-8 text-gray-400 mx-auto" }), _jsxs("div", { children: [_jsx("p", { className: "font-medium text-gray-700", children: "\u70B9\u51FB\u9009\u62E9\u6587\u4EF6" }), _jsx("p", { className: "text-sm text-gray-500", children: "\u4EC5\u652F\u6301 .txt \u683C\u5F0F\uFF0C\u6700\u5927 50MB" })] }), _jsx(Button, { variant: "outline", onClick: () => fileInputRef.current?.click(), children: "\u9009\u62E9\u6587\u4EF6" })] }))] })] }), _jsxs("div", { className: "space-y-2", children: [_jsx("label", { htmlFor: "work-name", className: "text-sm font-medium", children: "\u4F5C\u54C1\u540D\u79F0" }), _jsx(Input, { id: "work-name", value: workName, onChange: (e) => setWorkName(e.target.value), placeholder: "\u8F93\u5165\u4F5C\u54C1\u540D\u79F0", disabled: importing })] }), _jsxs("div", { className: "space-y-3", children: [_jsx("label", { className: "text-sm font-medium", children: "\u5BFC\u5165\u9009\u9879" }), _jsxs("div", { className: "space-y-2 text-sm", children: [_jsxs("div", { className: "flex items-center justify-between", children: [_jsx("span", { children: "\u76EE\u6807\u7AE0\u8282\u957F\u5EA6" }), _jsx(Input, { type: "number", value: options.target_chapter_length, onChange: (e) => setOptions(prev => ({ ...prev, target_chapter_length: parseInt(e.target.value) || 3000 })), className: "w-20 h-8", min: "1000", max: "10000" })] }), _jsxs("div", { className: "flex items-center justify-between", children: [_jsx("span", { children: "\u6700\u5C0F\u7AE0\u8282\u957F\u5EA6" }), _jsx(Input, { type: "number", value: options.min_chapter_length, onChange: (e) => setOptions(prev => ({ ...prev, min_chapter_length: parseInt(e.target.value) || 1000 })), className: "w-20 h-8", min: "500", max: "5000" })] }), _jsxs("div", { className: "flex items-center justify-between", children: [_jsx("span", { children: "\u81EA\u52A8\u63D0\u53D6\u89D2\u8272" }), _jsx("input", { type: "checkbox", checked: options.auto_extract_characters, onChange: (e) => setOptions(prev => ({ ...prev, auto_extract_characters: e.target.checked })), className: "rounded" })] }), _jsxs("div", { className: "flex items-center justify-between", children: [_jsx("span", { children: "\u81EA\u52A8\u8BC6\u522B\u77DB\u76FE" }), _jsx("input", { type: "checkbox", checked: options.auto_extract_conflicts, onChange: (e) => setOptions(prev => ({ ...prev, auto_extract_conflicts: e.target.checked })), className: "rounded" })] })] })] }), error && (_jsx("div", { className: "bg-red-50 border border-red-200 rounded-lg p-3", children: _jsxs("div", { className: "flex items-start gap-2", children: [_jsx(AlertCircle, { className: "w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" }), _jsx("p", { className: "text-sm text-red-700", children: error })] }) })), _jsxs("div", { className: "flex gap-2 pt-2", children: [_jsx(Button, { variant: "outline", onClick: handleClose, disabled: importing, className: "flex-1", children: "\u53D6\u6D88" }), _jsx(Button, { onClick: handleImport, disabled: !file || !workName.trim() || importing, className: "flex-1", children: importing ? (_jsxs(_Fragment, { children: [_jsx("div", { className: "w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin mr-2" }), "\u5BFC\u5165\u4E2D..."] })) : ('开始导入') })] })] }))] })] }) }));
}
