import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect, useState, useRef } from 'react';
import { useNovelStore } from '@/stores/novel.store';
import { novelApi } from '@/api/novel.api';
import { apiClient } from '@/api/client';
import { BookOpen, Trash2, Plus, ImagePlus, Upload, Loader2 } from 'lucide-react';
import { CreateWorkDialog } from '@/components/dialogs/CreateWorkDialog';
import { UploadCoverDialog } from '@/components/dialogs/UploadCoverDialog';
import { ImportNovelDialog } from '@/components/dialogs/ImportNovelDialog';
export function HomePage() {
    const { setCurrentNovel } = useNovelStore();
    const [works, setWorks] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [deletingId, setDeletingId] = useState(null);
    const [createDialogOpen, setCreateDialogOpen] = useState(false);
    const [uploadCoverDialogOpen, setUploadCoverDialogOpen] = useState(false);
    const [importDialogOpen, setImportDialogOpen] = useState(false);
    const [selectedWorkForCover, setSelectedWorkForCover] = useState(null);
    const [importTasks, setImportTasks] = useState(new Map());
    const eventSourcesRef = useRef(new Map());
    // 加载作品列表
    useEffect(() => {
        const loadWorks = async () => {
            try {
                setLoading(true);
                const works = await novelApi.getWorks();
                setWorks(works);
            }
            catch (err) {
                setError(err instanceof Error ? err.message : '加载失败');
                console.error('加载作品列表失败:', err);
            }
            finally {
                setLoading(false);
            }
        };
        loadWorks();
    }, []);
    // 处理作品点击
    const handleWorkClick = async (work) => {
        // 直接在当前窗口打开，通过标签页切换
        setCurrentNovel(work);
        // 加载作品的卷和章节数据
        const { loadVolumesAndChapters } = useNovelStore.getState();
        await loadVolumesAndChapters(work.id);
    };
    // 处理删除作品
    const handleDeleteWork = async (workId, workTitle, e) => {
        e.stopPropagation(); // 阻止触发作品点击
        if (!confirm(`确定要删除作品《${workTitle}》吗？此操作不可恢复。`)) {
            return;
        }
        try {
            setDeletingId(workId);
            await novelApi.deleteWork(workId);
            const works = await novelApi.getWorks();
            setWorks(works);
        }
        catch (error) {
            console.error('删除作品失败:', error);
            alert('删除作品失败，请重试');
        }
        finally {
            setDeletingId(null);
        }
    };
    // 打开封面上传对话框
    const handleEditCover = (work, e) => {
        e.stopPropagation();
        setSelectedWorkForCover(work);
        setUploadCoverDialogOpen(true);
    };
    // 封面上传成功回调
    const handleCoverUploadSuccess = (coverUrl) => {
        // 更新本地作品列表中的封面URL
        setWorks(prevWorks => prevWorks.map(work => work.id === selectedWorkForCover?.id
            ? { ...work, coverImage: coverUrl }
            : work));
    };
    // 导入成功回调（接收 task_id 和 work_name）
    const handleImportSuccess = async (taskId, workName) => {
        setImportDialogOpen(false);
        // 开始监听任务进度
        startTaskProgress(taskId, workName);
    };
    // 开始监听任务进度（SSE）
    const startTaskProgress = (taskId, workName) => {
        const token = localStorage.getItem('token');
        if (!token)
            return;
        // EventSource 不支持自定义头，需要通过 URL 参数传递 token
        const eventSource = new EventSource(`${apiClient.defaults.baseURL}/api/import/import-progress-stream/${taskId}?token=${token}`);
        eventSource.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);
                setImportTasks(prev => {
                    const newMap = new Map(prev);
                    const existing = newMap.get(taskId) || {
                        task_id: taskId,
                        work_name: workName || '导入中...',
                        progress: 0,
                        message: '',
                        status: 'pending'
                    };
                    newMap.set(taskId, {
                        ...existing,
                        progress: data.progress || existing.progress,
                        message: data.message || existing.message,
                        status: data.status || existing.status
                    });
                    return newMap;
                });
                // 任务完成，关闭连接并刷新列表
                if (data.status === 'completed') {
                    eventSource.close();
                    eventSourcesRef.current.delete(taskId);
                    // 延迟移除任务显示
                    setTimeout(() => {
                        setImportTasks(prev => {
                            const newMap = new Map(prev);
                            newMap.delete(taskId);
                            return newMap;
                        });
                        // 刷新作品列表
                        novelApi.getWorks().then(setWorks);
                    }, 2000);
                }
                // 任务失败
                if (data.status === 'failed') {
                    eventSource.close();
                    eventSourcesRef.current.delete(taskId);
                    console.error('导入失败:', data.message);
                    // 显示错误信息，3秒后移除任务卡片
                    setTimeout(() => {
                        setImportTasks(prev => {
                            const newMap = new Map(prev);
                            newMap.delete(taskId);
                            return newMap;
                        });
                    }, 3000);
                }
            }
            catch (err) {
                console.error('解析进度数据失败:', err);
            }
        };
        eventSource.onerror = () => {
            eventSource.close();
            eventSourcesRef.current.delete(taskId);
        };
        eventSourcesRef.current.set(taskId, eventSource);
    };
    // 组件卸载时关闭所有 EventSource
    useEffect(() => {
        return () => {
            eventSourcesRef.current.forEach(es => es.close());
            eventSourcesRef.current.clear();
        };
    }, []);
    // 空状态（仍然显示新增卡片）
    if (!loading && works.length === 0) {
        return (_jsxs("div", { className: "flex-1 flex flex-col bg-white overflow-hidden", children: [_jsx("div", { className: "px-6 py-4 border-b border-gray-200 flex-shrink-0", children: _jsx("h1", { className: "text-2xl font-semibold text-gray-900", children: "\u6211\u7684\u4F5C\u54C1" }) }), _jsx("div", { className: "flex-1 overflow-y-auto", children: _jsxs("div", { className: "grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6 p-6", children: [_jsx("div", { onClick: () => setCreateDialogOpen(true), className: "group cursor-pointer", children: _jsxs("div", { className: "bg-white border-2 border-dashed border-gray-300 rounded-lg hover:border-blue-400 hover:bg-blue-50/50 transition-all duration-200 h-48 flex flex-col items-center justify-center space-y-3", children: [_jsx("div", { className: "w-16 h-16 bg-blue-100 rounded-full flex items-center justify-center group-hover:bg-blue-200 transition-colors", children: _jsx(Plus, { className: "w-8 h-8 text-blue-500" }) }), _jsxs("div", { className: "text-center", children: [_jsx("p", { className: "font-semibold text-gray-700 group-hover:text-blue-600 transition-colors", children: "\u65B0\u589E\u4F5C\u54C1" }), _jsx("p", { className: "text-xs text-gray-500 mt-1", children: "\u521B\u5EFA\u4F60\u7684\u7B2C\u4E00\u90E8\u4F5C\u54C1" })] })] }) }), _jsx("div", { onClick: () => setImportDialogOpen(true), className: "group cursor-pointer", children: _jsxs("div", { className: "bg-white border-2 border-dashed border-gray-300 rounded-lg hover:border-green-400 hover:bg-green-50/50 transition-all duration-200 h-48 flex flex-col items-center justify-center space-y-3", children: [_jsx("div", { className: "w-16 h-16 bg-green-100 rounded-full flex items-center justify-center group-hover:bg-green-200 transition-colors", children: _jsx(Upload, { className: "w-8 h-8 text-green-500" }) }), _jsxs("div", { className: "text-center", children: [_jsx("p", { className: "font-semibold text-gray-700 group-hover:text-green-600 transition-colors", children: "\u5BFC\u5165\u4F5C\u54C1" }), _jsx("p", { className: "text-xs text-gray-500 mt-1", children: "\u4E0A\u4F20 txt \u6587\u4EF6\u5BFC\u5165" })] })] }) })] }) }), _jsx(CreateWorkDialog, { open: createDialogOpen, onOpenChange: setCreateDialogOpen })] }));
    }
    // 加载状态
    if (loading) {
        return (_jsx("div", { className: "flex-1 flex items-center justify-center bg-white", children: _jsxs("div", { className: "text-center space-y-4", children: [_jsx("div", { className: "animate-spin", children: _jsx(BookOpen, { className: "w-12 h-12 text-blue-500" }) }), _jsx("p", { className: "text-gray-500", children: "\u52A0\u8F7D\u4E2D..." })] }) }));
    }
    // 错误状态
    if (error) {
        return (_jsx("div", { className: "flex-1 flex items-center justify-center bg-white", children: _jsxs("div", { className: "text-center space-y-4", children: [_jsx("div", { className: "text-6xl", children: "\u26A0\uFE0F" }), _jsx("p", { className: "text-red-500", children: error })] }) }));
    }
    // 列表状态
    return (_jsxs("div", { className: "flex-1 flex flex-col bg-white overflow-hidden", children: [_jsx("div", { className: "px-6 py-4 border-b border-gray-200 flex-shrink-0", children: _jsx("h1", { className: "text-2xl font-semibold text-gray-900", children: "\u6211\u7684\u4F5C\u54C1" }) }), _jsx("div", { className: "flex-1 overflow-y-auto", children: _jsxs("div", { className: "grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6 p-6", children: [_jsx("div", { onClick: () => setCreateDialogOpen(true), className: "group cursor-pointer", children: _jsxs("div", { className: "bg-white border-2 border-dashed border-gray-300 rounded-lg hover:border-blue-400 hover:bg-blue-50/50 transition-all duration-200 h-48 flex flex-col items-center justify-center space-y-3", children: [_jsx("div", { className: "w-16 h-16 bg-blue-100 rounded-full flex items-center justify-center group-hover:bg-blue-200 transition-colors", children: _jsx(Plus, { className: "w-8 h-8 text-blue-500" }) }), _jsxs("div", { className: "text-center", children: [_jsx("p", { className: "font-semibold text-gray-700 group-hover:text-blue-600 transition-colors", children: "\u65B0\u589E\u4F5C\u54C1" }), _jsx("p", { className: "text-xs text-gray-500 mt-1", children: "\u70B9\u51FB\u521B\u5EFA\u65B0\u4F5C\u54C1" })] })] }) }), _jsx("div", { onClick: () => setImportDialogOpen(true), className: "group cursor-pointer", children: _jsxs("div", { className: "bg-white border-2 border-dashed border-gray-300 rounded-lg hover:border-green-400 hover:bg-green-50/50 transition-all duration-200 h-48 flex flex-col items-center justify-center space-y-3", children: [_jsx("div", { className: "w-16 h-16 bg-green-100 rounded-full flex items-center justify-center group-hover:bg-green-200 transition-colors", children: _jsx(Upload, { className: "w-8 h-8 text-green-500" }) }), _jsxs("div", { className: "text-center", children: [_jsx("p", { className: "font-semibold text-gray-700 group-hover:text-green-600 transition-colors", children: "\u5BFC\u5165\u4F5C\u54C1" }), _jsx("p", { className: "text-xs text-gray-500 mt-1", children: "\u4E0A\u4F20 txt \u6587\u4EF6\u5BFC\u5165" })] })] }) }), Array.from(importTasks.values()).map((task) => {
                            const isError = task.status === 'failed';
                            const bgColor = isError ? 'from-red-100 to-red-50' : 'from-green-100 to-green-50';
                            const bgGradient = isError ? 'from-red-200 to-red-100' : 'from-green-200 to-green-100';
                            const textColor = isError ? 'text-red-800' : 'text-green-800';
                            const iconColor = isError ? 'text-red-600' : 'text-green-600';
                            const progressColor = isError ? 'bg-red-500' : 'bg-green-500';
                            return (_jsx("div", { className: "group", children: _jsxs("div", { className: `relative bg-gradient-to-br ${bgColor} rounded-lg overflow-hidden shadow-sm h-48 flex flex-col`, children: [_jsx("div", { className: `flex-1 flex items-center justify-center bg-gradient-to-br ${bgGradient} relative`, children: _jsxs("div", { className: "flex flex-col items-center space-y-3", children: [isError ? (_jsx("div", { className: "w-12 h-12 bg-red-200 rounded-full flex items-center justify-center", children: _jsx("span", { className: "text-2xl", children: "\u274C" }) })) : (_jsx(Loader2, { className: `w-12 h-12 ${iconColor} animate-spin` })), _jsxs("div", { className: "text-center px-4", children: [_jsx("p", { className: `text-sm font-medium ${textColor}`, children: task.work_name || '导入中...' }), _jsx("p", { className: `text-xs ${iconColor} mt-1`, children: task.message })] })] }) }), _jsxs("div", { className: "bg-white px-3 py-2", children: [_jsxs("div", { className: "flex items-center justify-between mb-1", children: [_jsx("span", { className: "text-xs text-gray-600", children: isError ? '导入失败' : '处理进度' }), _jsx("span", { className: `text-xs font-medium ${iconColor}`, children: isError ? '❌' : `${task.progress}%` })] }), !isError && (_jsx("div", { className: "w-full bg-gray-200 rounded-full h-2", children: _jsx("div", { className: `${progressColor} h-2 rounded-full transition-all duration-300`, style: { width: `${task.progress}%` } }) }))] })] }) }, task.task_id));
                        }), works.map((work) => (_jsx("div", { onClick: () => handleWorkClick(work), onContextMenu: (e) => {
                                e.preventDefault();
                                handleEditCover(work, e);
                            }, className: "group cursor-pointer", children: _jsxs("div", { className: "relative bg-gradient-to-br from-blue-100 to-blue-50 rounded-lg overflow-hidden shadow-sm hover:shadow-md transition-shadow duration-200 h-48 flex flex-col", children: [_jsxs("div", { className: "flex-1 flex items-center justify-center bg-gradient-to-br from-blue-200 to-blue-100 relative overflow-hidden", children: [work.cover_image ? (_jsx("img", { src: work.cover_image, alt: work.work_name, className: "w-full h-full object-cover" })) : (_jsxs("div", { className: "flex flex-col items-center justify-center space-y-2", children: [_jsx(BookOpen, { className: "w-12 h-12 text-blue-400" }), _jsx("span", { className: "text-xs text-blue-500 font-medium", children: "\u65E0\u5C01\u9762" })] })), work.status === 'draft' && (_jsx("div", { className: "absolute top-2 left-2 bg-gray-700 text-white text-xs px-2 py-1 rounded", children: "\u8349\u7A3F" })), work.status === 'published' && (_jsx("div", { className: "absolute top-2 left-2 bg-green-600 text-white text-xs px-2 py-1 rounded", children: "\u5DF2\u53D1\u5E03" })), work.status === 'completed' && (_jsx("div", { className: "absolute top-2 left-2 bg-blue-600 text-white text-xs px-2 py-1 rounded", children: "\u5DF2\u5B8C\u6210" })), _jsxs("div", { className: "absolute top-2 right-2 flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity", children: [_jsx("button", { onClick: (e) => handleEditCover(work, e), className: "p-1.5 bg-blue-500/80 hover:bg-blue-600 rounded-md", title: "\u7F16\u8F91\u5C01\u9762", children: _jsx(ImagePlus, { className: "w-4 h-4 text-white" }) }), _jsx("button", { onClick: (e) => handleDeleteWork(work.id, work.work_name, e), disabled: deletingId === work.id, className: "p-1.5 bg-red-500/80 hover:bg-red-600 rounded-md disabled:opacity-50", title: "\u5220\u9664\u4F5C\u54C1", children: deletingId === work.id ? (_jsx("div", { className: "w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" })) : (_jsx(Trash2, { className: "w-4 h-4 text-white" })) })] })] }), _jsxs("div", { className: "p-3 bg-white border-t border-gray-100", children: [_jsx("h3", { className: "font-semibold text-gray-900 truncate text-sm", children: work.work_name }), _jsxs("p", { className: "text-xs text-gray-500 mt-1", children: [work.total_words || 0, " \u5B57"] })] })] }) }, work.id)))] }) }), _jsx(CreateWorkDialog, { open: createDialogOpen, onOpenChange: setCreateDialogOpen }), _jsx(ImportNovelDialog, { open: importDialogOpen, onOpenChange: setImportDialogOpen, onImportSuccess: handleImportSuccess }), selectedWorkForCover && (_jsx(UploadCoverDialog, { open: uploadCoverDialogOpen, onOpenChange: setUploadCoverDialogOpen, workId: selectedWorkForCover.id, workTitle: selectedWorkForCover.work_name, currentCoverUrl: selectedWorkForCover.cover_image, onUploadSuccess: handleCoverUploadSuccess }))] }));
}
