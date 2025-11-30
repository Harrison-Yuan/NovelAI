import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect, useState } from 'react';
import { useNovelStore } from './stores/novel.store';
import { useAuthStore } from './stores/auth.store';
import { TabBar } from './components/layout/TabBar';
import { EditorToolbar } from './components/layout/EditorToolbar';
import { Sidebar } from './components/layout/Sidebar';
import { RightToolbar } from './components/layout/RightToolbar';
import { Dashboard } from './pages/Dashboard';
import { HomePage } from './components/pages/HomePage';
import { NovelEditor } from './components/editor/NovelEditor';
import { ChatPanel } from './components/chat/ChatPanel';
import { CharacterPanel } from './components/character/CharacterPanel';
import { SettingPanel } from './components/setting/SettingPanel';
import { OutlinePanel } from './components/outline/OutlinePanel';
import { ConflictPanel } from './components/conflict/ConflictPanel';
import { PlotPanel } from './components/plot/PlotPanel';
import { ForeshadowingPanel } from './components/work/ForeshadowingPanel';
import { OutlineTemplates } from './pages/OutlineTemplates';
import { OutlineDetail } from './pages/OutlineDetail';
import { novelApi } from './api/novel.api';
import { isEmptyContent } from './utils/wordCount';
function App() {
    const { currentNovel, currentChapter, currentView, isEditing, setIsSaving, setIsEditing, setLastSaved, setCurrentNovel, setCurrentChapter, setCurrentView, updateChapterContent } = useNovelStore();
    const { token } = useAuthStore();
    // 右侧工具栏状态
    const [activeTool, setActiveTool] = useState(null);
    // 初始化：清理状态，确保从首页开始
    useEffect(() => {
        setCurrentNovel(null);
        setCurrentChapter(null);
        setCurrentView('dashboard');
    }, []);
    // 处理工具选择
    const handleToolSelect = (toolId) => {
        // 如果点击的是当前激活的工具，则关闭
        setActiveTool(activeTool === toolId ? null : toolId);
    };
    // 调试：输出认证状态
    useEffect(() => {
        console.log('🔐 App 认证状态:', {
            storeToken: token,
            localStorageToken: localStorage.getItem('authToken'),
        });
    }, [token]);
    // 自动保存：isEditing 为 true 时立即保存
    useEffect(() => {
        if (!currentChapter || !currentNovel || !isEditing)
            return;
        // 立即执行保存（防抖已在编辑器内部处理）
        const save = async () => {
            try {
                setIsSaving(true);
                // 处理内容
                let content = currentChapter.content;
                if (isEmptyContent(content)) {
                    content = '';
                    updateChapterContent(currentChapter.id, content);
                }
                // 保存到后端
                const response = await novelApi.saveChapterContent(currentNovel.id, currentChapter.id, content);
                // 刷新章节获取 mentionedCharacters
                const updatedChapterData = await novelApi.getChapter(currentNovel.id, currentChapter.id);
                // 更新本地 store（不更新 content）
                const backendWordCount = response.word_count || response.wordCount || 0;
                const updatedChapter = {
                    ...currentChapter,
                    wordCount: backendWordCount,
                    mentionedCharacters: updatedChapterData.mentionedCharacters,
                    content: currentChapter.content
                };
                const updatedChapters = currentNovel.chapters.map(ch => ch.id === currentChapter.id ? { ...ch, wordCount: backendWordCount } : ch);
                setCurrentNovel({
                    ...currentNovel,
                    chapters: updatedChapters
                });
                setCurrentChapter(updatedChapter);
                setLastSaved(new Date());
                setIsEditing(false);
            }
            catch (error) {
                console.error('自动保存失败:', error);
            }
            finally {
                setIsSaving(false);
            }
        };
        save();
    }, [isEditing]);
    return (_jsxs("div", { className: "h-screen flex flex-col overflow-hidden bg-background", children: [_jsx(TabBar, {}), currentView === 'editor' && _jsx(EditorToolbar, {}), _jsxs("div", { className: "flex-1 flex overflow-hidden", children: [currentView === 'editor' && currentNovel && _jsx(Sidebar, {}), _jsx("main", { className: "flex-1 flex flex-col overflow-hidden", children: currentView === 'dashboard' ? (_jsx(Dashboard, {})) : currentView === 'list' ? (_jsx(HomePage, {})) : currentView === 'outline-templates' ? (_jsx(OutlineTemplates, {})) : currentView === 'outline-detail' ? (_jsx(OutlineDetail, {})) : currentChapter ? (_jsx(NovelEditor, {})) : currentNovel ? (_jsx("div", { className: "flex-1 flex items-center justify-center bg-[#f5f5f5]", children: _jsxs("div", { className: "text-center space-y-4", children: [_jsx("div", { className: "text-6xl", children: "\uD83D\uDCDD" }), _jsx("h2", { className: "text-2xl font-semibold", children: "\u6B22\u8FCE\u4F7F\u7528 AINovel Editor" }), _jsx("p", { className: "text-muted-foreground", children: "\u8BF7\u4ECE\u5DE6\u4FA7\u9009\u62E9\u4E00\u4E2A\u7AE0\u8282\u5F00\u59CB\u7F16\u8F91" })] }) })) : (_jsx(Dashboard, {})) }), currentView === 'editor' && activeTool === 'ai-assistant' && _jsx(ChatPanel, {}), currentView === 'editor' && activeTool === 'characters' && currentNovel && (_jsx(CharacterPanel, { workId: currentNovel.id })), currentView === 'editor' && activeTool === 'conflicts' && currentNovel && (_jsx(ConflictPanel, { workId: currentNovel.id })), currentView === 'editor' && activeTool === 'plots' && currentNovel && (_jsx(PlotPanel, { workId: currentNovel.id })), currentView === 'editor' && activeTool === 'foreshadowing' && currentNovel && (_jsx(ForeshadowingPanel, { workId: currentNovel.id, onChapterClick: (chapterId) => {
                            // 查找并切换到指定章节
                            const chapter = currentNovel.chapters.find(ch => ch.id === chapterId);
                            if (chapter) {
                                setCurrentChapter(chapter);
                            }
                        } })), currentView === 'editor' && activeTool === 'worldbuilding' && currentNovel && (_jsx(SettingPanel, { workId: currentNovel.id })), currentView === 'editor' && activeTool === 'outline' && (_jsx(OutlinePanel, { onClose: () => setActiveTool(null) })), currentView === 'editor' && currentNovel && (_jsx(RightToolbar, { onToolSelect: handleToolSelect, activeTool: activeTool }))] })] }));
}
export default App;
