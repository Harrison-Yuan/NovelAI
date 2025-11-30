import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
/**
 * 导入大纲模板对话框
 * 支持从阅文创作导入思维导图模板
 */
import { useState, useEffect } from 'react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Download, Loader2, AlertCircle, CheckCircle } from 'lucide-react';
import { cn } from '@/lib/utils';
import { novelApi } from '@/api/novel.api';
export function ImportTemplateDialog({ open, onOpenChange, onImportSuccess }) {
    const [url, setUrl] = useState('');
    const [cookies, setCookies] = useState('');
    const [xCheckToken, setXCheckToken] = useState('');
    const [timestamp, setTimestamp] = useState('');
    const [importing, setImporting] = useState(false);
    const [error, setError] = useState('');
    const [success, setSuccess] = useState(false);
    const [rawInput, setRawInput] = useState('');
    const [showAdvanced, setShowAdvanced] = useState(false);
    const [category, setCategory] = useState('general');
    // 监听对话框打开状态，打开时清空所有数据
    useEffect(() => {
        if (open) {
            setUrl('');
            setCookies('');
            setXCheckToken('');
            setTimestamp('');
            setRawInput('');
            setError('');
            setSuccess(false);
            setCategory('general');
            setShowAdvanced(false);
        }
    }, [open]);
    // 智能解析开发者工具内容
    const parseDevToolsContent = (content) => {
        try {
            // 提取 URL (支持多种格式)
            const urlMatch = content.match(/(?:Request URL|URL)[:\s]*\n?\s*(https?:\/\/[^\s\n]+)/i) ||
                content.match(/(https?:\/\/pcwrite\.yuewen\.com[^\s\n]+)/i);
            if (urlMatch) {
                const extractedUrl = urlMatch[1].trim();
                // 转换 API URL 为模板页面 URL
                if (extractedUrl.includes('/getInviteTemplateInfo')) {
                    const shareIdMatch = extractedUrl.match(/shareId=([A-Za-z0-9]+)/);
                    if (shareIdMatch) {
                        setUrl(`https://pcwrite.yuewen.com/authorh5/templateshare/${shareIdMatch[1]}`);
                    }
                }
                else {
                    setUrl(extractedUrl);
                }
            }
            // 提取 Cookie
            const cookieMatch = content.match(/(?:cookie|Cookie)[:\s]*\n?\s*([^\n]+)/i);
            if (cookieMatch) {
                setCookies(cookieMatch[1].trim());
            }
            // 提取 x-check-token
            const tokenMatch = content.match(/(?:x-check-token)[:\s]*\n?\s*([^\n]+)/i);
            if (tokenMatch) {
                setXCheckToken(tokenMatch[1].trim());
            }
            // 提取 timestamp
            const timestampMatch = content.match(/(?:timestamp)[:\s]*\n?\s*([^\n]+)/i);
            if (timestampMatch) {
                setTimestamp(timestampMatch[1].trim());
            }
            setError('');
        }
        catch (err) {
            setError('解析失败，请检查输入内容');
        }
    };
    // 处理原始输入变化
    const handleRawInputChange = (value) => {
        setRawInput(value);
        if (value.trim()) {
            parseDevToolsContent(value);
        }
    };
    const handleImport = async () => {
        if (!url.trim()) {
            setError('请输入阅文创作模板链接');
            return;
        }
        // 验证 URL 格式
        const urlPattern = /^https?:\/\/pcwrite\.yuewen\.com\/authorh5\/templateshare\/[A-Za-z0-9]+$/;
        if (!urlPattern.test(url.trim())) {
            setError('请输入有效的阅文创作模板链接，格式如：https://pcwrite.yuewen.com/authorh5/templateshare/B7ZKTCd7');
            return;
        }
        setImporting(true);
        setError('');
        setSuccess(false);
        try {
            // 提取模板 ID
            const templateId = url.trim().split('/').pop();
            // 使用统一的 API 调用
            const data = await novelApi.importYuewenTemplate({
                template_id: templateId,
                cookies: cookies.trim() || undefined,
                x_check_token: xCheckToken.trim() || undefined,
                timestamp: timestamp.trim() || undefined
            });
            if (data.success) {
                setSuccess(true);
                setTimeout(() => {
                    onImportSuccess();
                    onOpenChange(false);
                    // 重置状态
                    setUrl('');
                    setCookies('');
                    setXCheckToken('');
                    setError('');
                    setSuccess(false);
                    setTimestamp(''); // 成功后清空 timestamp
                    setCategory('general'); // 重置分类
                }, 1500);
            }
            else {
                throw new Error(data.message || '导入失败');
            }
        }
        catch (err) {
            console.error('导入失败:', err);
            setError(err.message || '导入失败，请重试');
        }
        finally {
            setImporting(false);
        }
    };
    const handleClose = () => {
        if (!importing) {
            onOpenChange(false);
            setUrl('');
            setCookies('');
            setXCheckToken('');
            setTimestamp('');
            setError('');
            setSuccess(false);
        }
    };
    return (_jsx(Dialog, { open: open, onOpenChange: handleClose, children: _jsxs(DialogContent, { className: "sm:max-w-[500px]", children: [_jsxs(DialogHeader, { children: [_jsx(DialogTitle, { children: "\u5BFC\u5165\u9605\u6587\u521B\u4F5C\u6A21\u677F" }), _jsx(DialogDescription, { children: "\u4ECE\u9605\u6587\u521B\u4F5C\u5E73\u53F0\u5BFC\u5165\u601D\u7EF4\u5BFC\u56FE\u6A21\u677F" })] }), _jsxs("div", { className: "space-y-4", children: [_jsxs("div", { className: "space-y-2", children: [_jsxs("label", { className: "text-sm font-medium flex items-center justify-between", children: [_jsx("span", { children: "\u667A\u80FD\u5BFC\u5165\uFF08\u63A8\u8350\uFF09" }), _jsxs(Button, { variant: "ghost", size: "sm", onClick: () => setShowAdvanced(!showAdvanced), className: "h-6 text-xs", children: [showAdvanced ? '隐藏' : '显示', "\u9AD8\u7EA7\u9009\u9879"] })] }), _jsx("textarea", { placeholder: "\u7C98\u8D34\u6D4F\u89C8\u5668\u5F00\u53D1\u8005\u5DE5\u5177\u4E2D\u7684\u5B8C\u6574\u8BF7\u6C42\u4FE1\u606F\uFF08\u5305\u542B URL\u3001Cookie\u3001Headers \u7B49\uFF09...", value: rawInput, onChange: (e) => handleRawInputChange(e.target.value), disabled: importing, rows: 6, className: "w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed font-mono text-xs" }), _jsxs("div", { className: "p-3 bg-blue-50 border border-blue-200 rounded text-xs text-blue-700", children: [_jsx("p", { className: "font-medium mb-1", children: "\uD83D\uDCA1 \u4F7F\u7528\u8BF4\u660E" }), _jsxs("ol", { className: "list-decimal list-inside space-y-1", children: [_jsx("li", { children: "\u5728\u6D4F\u89C8\u5668\u4E2D\u6253\u5F00\u9605\u6587\u521B\u4F5C\u6A21\u677F\u9875\u9762\u5E76\u767B\u5F55" }), _jsx("li", { children: "\u6309 F12 \u6253\u5F00\u5F00\u53D1\u8005\u5DE5\u5177\uFF0C\u5207\u6362\u5230 Network \u6807\u7B7E" }), _jsxs("li", { children: ["\u5237\u65B0\u9875\u9762\uFF0C\u627E\u5230 ", _jsx("code", { className: "bg-blue-100 px-1 rounded", children: "getInviteTemplateInfo" }), " \u8BF7\u6C42"] }), _jsx("li", { children: "\u53F3\u952E\u70B9\u51FB\u8BE5\u8BF7\u6C42\uFF0C\u9009\u62E9\"Copy\" \u2192 \"Copy all as text\"" }), _jsx("li", { children: "\u7C98\u8D34\u5230\u4E0A\u65B9\u8F93\u5165\u6846\uFF0C\u7CFB\u7EDF\u4F1A\u81EA\u52A8\u89E3\u6790\u6240\u9700\u53C2\u6570" })] })] })] }), _jsxs("div", { className: "space-y-2", children: [_jsx("label", { className: "text-sm font-medium", children: "\u6A21\u677F\u5206\u7C7B" }), _jsxs("div", { className: "grid grid-cols-3 gap-2", children: [_jsx("button", { type: "button", onClick: () => setCategory('general'), disabled: importing, className: cn("px-4 py-2 rounded-lg border text-sm font-medium transition-colors", category === 'general'
                                                ? "bg-primary text-primary-foreground border-primary"
                                                : "bg-background hover:bg-accent hover:text-accent-foreground", importing && "opacity-50 cursor-not-allowed"), children: "\u603B\u7EB2\u6A21\u677F" }), _jsx("button", { type: "button", onClick: () => setCategory('detailed'), disabled: importing, className: cn("px-4 py-2 rounded-lg border text-sm font-medium transition-colors", category === 'detailed'
                                                ? "bg-primary text-primary-foreground border-primary"
                                                : "bg-background hover:bg-accent hover:text-accent-foreground", importing && "opacity-50 cursor-not-allowed"), children: "\u7EC6\u7EB2\u6A21\u677F" }), _jsx("button", { type: "button", onClick: () => setCategory('opening'), disabled: importing, className: cn("px-4 py-2 rounded-lg border text-sm font-medium transition-colors", category === 'opening'
                                                ? "bg-primary text-primary-foreground border-primary"
                                                : "bg-background hover:bg-accent hover:text-accent-foreground", importing && "opacity-50 cursor-not-allowed"), children: "\u5F00\u5934\u6A21\u677F" })] }), _jsx("p", { className: "text-xs text-muted-foreground", children: "\u9009\u62E9\u5BFC\u5165\u6A21\u677F\u7684\u5206\u7C7B\uFF0C\u4FBF\u4E8E\u540E\u7EED\u67E5\u627E\u548C\u7BA1\u7406" })] }), showAdvanced && (_jsxs(_Fragment, { children: [_jsxs("div", { className: "space-y-2", children: [_jsx("label", { className: "text-sm font-medium", children: "\u6A21\u677F\u94FE\u63A5" }), _jsx("input", { type: "url", placeholder: "https://pcwrite.yuewen.com/authorh5/templateshare/B7ZKTCd7", value: url, onChange: (e) => {
                                                setUrl(e.target.value);
                                                setError('');
                                            }, disabled: importing, className: "w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed" })] }), _jsxs("div", { className: "space-y-2", children: [_jsx("label", { className: "text-sm font-medium", children: "Cookie\uFF08\u5FC5\u9700\uFF09" }), _jsx("textarea", { placeholder: "\u7C98\u8D34\u4ECE\u6D4F\u89C8\u5668\u5F00\u53D1\u8005\u5DE5\u5177\u4E2D\u590D\u5236\u7684 Cookie...", value: cookies, onChange: (e) => {
                                                setCookies(e.target.value);
                                                setError('');
                                            }, disabled: importing, rows: 3, className: "w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed font-mono text-xs" })] }), _jsxs("div", { className: "grid grid-cols-2 gap-4", children: [_jsxs("div", { className: "space-y-2", children: [_jsx("label", { className: "text-sm font-medium", children: "x-check-token\uFF08\u5FC5\u9700\uFF09" }), _jsx("input", { type: "text", placeholder: "x-check-token...", value: xCheckToken, onChange: (e) => {
                                                        setXCheckToken(e.target.value);
                                                        setError('');
                                                    }, disabled: importing, className: "w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed font-mono text-xs" })] }), _jsxs("div", { className: "space-y-2", children: [_jsx("label", { className: "text-sm font-medium", children: "timestamp\uFF08\u5FC5\u9700\uFF09" }), _jsx("input", { type: "text", placeholder: "timestamp...", value: timestamp, onChange: (e) => {
                                                        setTimestamp(e.target.value);
                                                        setError('');
                                                    }, disabled: importing, className: "w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed font-mono text-xs" })] })] })] })), error && (_jsxs("div", { className: "flex items-start gap-2 p-3 bg-red-50 border border-red-200 rounded-lg", children: [_jsx(AlertCircle, { className: "w-4 h-4 text-red-600 flex-none mt-0.5" }), _jsx("p", { className: "text-sm text-red-600", children: error })] })), success && (_jsxs("div", { className: "flex items-start gap-2 p-3 bg-green-50 border border-green-200 rounded-lg", children: [_jsx(CheckCircle, { className: "w-4 h-4 text-green-600 flex-none mt-0.5" }), _jsxs("div", { className: "text-sm text-green-600", children: [_jsx("p", { className: "font-medium", children: "\u5BFC\u5165\u6210\u529F\uFF01" }), _jsx("p", { className: "text-xs mt-1 text-green-600/80", children: "\u5DF2\u521B\u5EFA\u57FA\u7840\u6A21\u677F\u7ED3\u6784\uFF0C\u4F60\u53EF\u4EE5\u5728\u8BE6\u60C5\u9875\u4E2D\u7F16\u8F91\u548C\u5B8C\u5584\u601D\u7EF4\u5BFC\u56FE" })] })] })), _jsxs("div", { className: "flex justify-end gap-2 pt-4 border-t", children: [_jsx(Button, { type: "button", variant: "outline", onClick: handleClose, disabled: importing, children: "\u53D6\u6D88" }), _jsx(Button, { type: "button", onClick: handleImport, disabled: !url.trim() || importing, className: cn("min-w-[100px]", importing && "cursor-not-allowed"), children: importing ? (_jsxs(_Fragment, { children: [_jsx(Loader2, { className: "w-4 h-4 mr-2 animate-spin" }), "\u5BFC\u5165\u4E2D..."] })) : (_jsxs(_Fragment, { children: [_jsx(Download, { className: "w-4 h-4 mr-2" }), "\u5BFC\u5165\u6A21\u677F"] })) })] })] })] }) }));
}
