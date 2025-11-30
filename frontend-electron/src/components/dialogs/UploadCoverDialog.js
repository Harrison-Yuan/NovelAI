import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
/**
 * 上传作品封面对话框
 */
import { useState, useRef } from 'react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Upload, X, Image as ImageIcon, Loader2 } from 'lucide-react';
import { cn } from '@/lib/utils';
import { storageApi } from '@/api/novel.api';
export function UploadCoverDialog({ open, onOpenChange, workId, workTitle, currentCoverUrl, onUploadSuccess }) {
    const [selectedFile, setSelectedFile] = useState(null);
    const [previewUrl, setPreviewUrl] = useState(currentCoverUrl || null);
    const [uploading, setUploading] = useState(false);
    const [error, setError] = useState('');
    const fileInputRef = useRef(null);
    const handleFileSelect = (e) => {
        const file = e.target.files?.[0];
        if (!file)
            return;
        // 验证文件类型
        const allowedTypes = ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'];
        if (!allowedTypes.includes(file.type)) {
            setError('不支持的文件格式。请上传 JPG、PNG 或 WebP 格式的图片');
            return;
        }
        // 验证文件大小 (5MB)
        const maxSize = 5 * 1024 * 1024;
        if (file.size > maxSize) {
            setError('文件大小超过限制（最大5MB）');
            return;
        }
        setError('');
        setSelectedFile(file);
        // 生成预览
        const reader = new FileReader();
        reader.onloadend = () => {
            setPreviewUrl(reader.result);
        };
        reader.readAsDataURL(file);
    };
    const handleUpload = async () => {
        console.log('=== 开始上传封面 ===');
        if (!selectedFile) {
            console.log('没有选择文件');
            return;
        }
        console.log('选择的文件:', selectedFile.name, selectedFile.type, selectedFile.size);
        setUploading(true);
        setError('');
        try {
            // 步骤1: 获取预签名上传 URL
            console.log('步骤1: 获取上传URL');
            const { upload_url, access_url } = await storageApi.getUploadUrl({
                filename: selectedFile.name,
                folder: 'covers',
                content_type: selectedFile.type,
                is_public: true
            });
            console.log('上传URL:', upload_url);
            console.log('访问URL:', access_url);
            // 步骤2: 直接 PUT 上传文件到 MinIO
            console.log('步骤2: 上传到 MinIO');
            await storageApi.uploadToMinIO(upload_url, selectedFile);
            console.log('MinIO上传成功');
            // 步骤3: 保存封面 URL 到数据库
            console.log('步骤3: 保存URL到数据库:', access_url);
            await storageApi.saveWorkCover(workId, access_url);
            console.log('保存成功');
            // 成功
            console.log('上传成功，调用回调:', access_url);
            onUploadSuccess(access_url);
            onOpenChange(false);
            // 重置状态
            setSelectedFile(null);
            setPreviewUrl(null);
        }
        catch (err) {
            console.error('=== 上传失败 ===');
            console.error('错误对象:', err);
            console.error('错误消息:', err.message);
            console.error('错误堆栈:', err.stack);
            setError(err.message || '上传失败，请重试');
        }
        finally {
            console.log('=== 上传流程结束 ===');
            setUploading(false);
        }
    };
    const handleRemoveCover = async () => {
        if (!currentCoverUrl)
            return;
        setUploading(true);
        setError('');
        try {
            await storageApi.deleteWorkCover(workId);
            onUploadSuccess('');
            onOpenChange(false);
            setPreviewUrl(null);
        }
        catch (err) {
            setError(err.message || '删除失败，请重试');
        }
        finally {
            setUploading(false);
        }
    };
    const handleClear = () => {
        setSelectedFile(null);
        setPreviewUrl(currentCoverUrl || null);
        setError('');
        if (fileInputRef.current) {
            fileInputRef.current.value = '';
        }
    };
    return (_jsx(Dialog, { open: open, onOpenChange: onOpenChange, children: _jsxs(DialogContent, { className: "sm:max-w-[500px]", children: [_jsxs(DialogHeader, { children: [_jsx(DialogTitle, { children: "\u7F16\u8F91\u4F5C\u54C1\u5C01\u9762" }), _jsxs(DialogDescription, { children: ["\u4E3A\u300A", workTitle, "\u300B\u4E0A\u4F20\u5C01\u9762\u56FE\u7247\uFF08\u652F\u6301 JPG\u3001PNG\u3001WebP\uFF0C\u6700\u59275MB\uFF09"] })] }), _jsxs("div", { className: "space-y-4", children: [_jsx("div", { className: "relative w-full h-64 bg-gray-100 rounded-lg overflow-hidden border-2 border-dashed border-gray-300", children: previewUrl ? (_jsxs(_Fragment, { children: [_jsx("img", { src: previewUrl, alt: "\u5C01\u9762\u9884\u89C8", className: "w-full h-full object-cover" }), selectedFile && (_jsx("button", { onClick: handleClear, className: "absolute top-2 right-2 p-1.5 bg-red-500 hover:bg-red-600 rounded-full text-white transition-colors", title: "\u6E05\u9664\u9009\u62E9", children: _jsx(X, { className: "w-4 h-4" }) }))] })) : (_jsxs("div", { className: "flex flex-col items-center justify-center h-full text-gray-400", children: [_jsx(ImageIcon, { className: "w-16 h-16 mb-2" }), _jsx("p", { className: "text-sm", children: "\u6682\u65E0\u5C01\u9762" })] })) }), _jsxs("div", { className: "flex items-center gap-2", children: [_jsx("input", { ref: fileInputRef, type: "file", accept: "image/jpeg,image/jpg,image/png,image/webp", onChange: handleFileSelect, className: "hidden", id: "cover-upload" }), _jsxs(Button, { type: "button", variant: "outline", onClick: () => fileInputRef.current?.click(), disabled: uploading, className: "flex-1", children: [_jsx(Upload, { className: "w-4 h-4 mr-2" }), "\u9009\u62E9\u56FE\u7247"] }), currentCoverUrl && !selectedFile && (_jsx(Button, { type: "button", variant: "destructive", onClick: handleRemoveCover, disabled: uploading, children: "\u5220\u9664\u5C01\u9762" }))] }), error && (_jsx("div", { className: "p-3 bg-red-50 border border-red-200 rounded-lg", children: _jsx("p", { className: "text-sm text-red-600", children: error }) })), selectedFile && (_jsx("div", { className: "p-3 bg-blue-50 border border-blue-200 rounded-lg", children: _jsxs("p", { className: "text-sm text-blue-700", children: [_jsx("span", { className: "font-medium", children: "\u5DF2\u9009\u62E9\uFF1A" }), selectedFile.name, " (", (selectedFile.size / 1024 / 1024).toFixed(2), " MB)"] }) })), _jsxs("div", { className: "flex justify-end gap-2 pt-4 border-t", children: [_jsx(Button, { type: "button", variant: "outline", onClick: () => onOpenChange(false), disabled: uploading, children: "\u53D6\u6D88" }), _jsx(Button, { type: "button", onClick: () => {
                                        console.log('上传按钮被点击');
                                        handleUpload();
                                    }, disabled: !selectedFile || uploading, className: cn("min-w-[100px]", uploading && "cursor-not-allowed"), children: uploading ? (_jsxs(_Fragment, { children: [_jsx(Loader2, { className: "w-4 h-4 mr-2 animate-spin" }), "\u4E0A\u4F20\u4E2D..."] })) : (_jsxs(_Fragment, { children: [_jsx(Upload, { className: "w-4 h-4 mr-2" }), "\u4E0A\u4F20\u5C01\u9762"] })) })] })] })] }) }));
}
