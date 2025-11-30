import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEditor, EditorContent } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import Placeholder from '@tiptap/extension-placeholder';
import CharacterCount from '@tiptap/extension-character-count';
import { Markdown } from 'tiptap-markdown';
import { useEffect, useState, useRef, useCallback, useMemo } from 'react';
import { useNovelStore } from '@/stores/novel.store';
import { useEditorStore } from '@/stores/editor.store';
import { useEditorSettingsStore } from '@/stores/editorSettings.store';
import { countWords } from '@/utils/wordCount';
import { CharacterHighlight } from '@/extensions/CharacterHighlight';
import { CharacterTooltip } from '@/components/character/CharacterTooltip';
import { updateCharacterHighlights } from '@/utils/characterHighlight';
import '@/styles/characterHighlight.css';
export function NovelEditor() {
    const { currentChapter, updateChapterContent, setIsEditing, renameChapter } = useNovelStore();
    const { setEditor, setSelectedText, setCursorPosition } = useEditorStore();
    const { fontFamily, fontSize, lineHeight, maxWidth } = useEditorSettingsStore();
    const [editingTitle, setEditingTitle] = useState('');
    const debounceTimerRef = useRef(null);
    const lastSavedTitleRef = useRef('');
    const saveTimerRef = useRef(null);
    const isLoadingChapterRef = useRef(false); // 标记是否正在加载章节
    const lastCharacterIdsRef = useRef(''); // 记录上次的角色ID列表
    // Tooltip 状态
    const [tooltip, setTooltip] = useState(null);
    const tooltipCloseTimerRef = useRef(null);
    const editor = useEditor({
        extensions: [
            StarterKit.configure({
                heading: false, // 禁用标题
                blockquote: false, // 禁用引用
                codeBlock: false, // 禁用代码块
                horizontalRule: false, // 禁用分割线
            }),
            Markdown.configure({
                html: true, // 启用 HTML 以支持角色高亮
                transformPastedText: true, // 粘贴时转换为 Markdown
                transformCopiedText: true, // 复制时转换为 Markdown
            }),
            Placeholder.configure({
                placeholder: '　　开始书写你的故事...',
            }),
            CharacterCount.configure({
                limit: 1000000,
            }),
            CharacterHighlight,
        ],
        content: currentChapter?.content || '',
        editorProps: {
            attributes: {
                class: 'prose-custom focus:outline-none',
            },
        },
        onUpdate: ({ editor, transaction }) => {
            // 获取 Markdown 格式内容
            const content = editor.storage.markdown.getMarkdown();
            if (!currentChapter)
                return;
            // 更新本地内容
            updateChapterContent(currentChapter.id, content);
            // 跳过保存的情况：
            // 1. 正在加载章节
            // 2. 程序操作（如角色高亮）
            // 3. 文档未变化
            if (isLoadingChapterRef.current || transaction.getMeta('preventSave') || !transaction.docChanged) {
                return;
            }
            // 清除之前的定时器
            if (saveTimerRef.current) {
                clearTimeout(saveTimerRef.current);
            }
            // 3秒后自动保存
            saveTimerRef.current = setTimeout(() => {
                setIsEditing(true);
            }, 3000);
        },
        onSelectionUpdate: ({ editor }) => {
            const { from, to } = editor.state.selection;
            const selectedText = editor.state.doc.textBetween(from, to, ' ');
            setSelectedText(selectedText);
            setCursorPosition({ offset: from });
        },
    });
    // 设置编辑器实例到全局 Store
    useEffect(() => {
        if (editor) {
            setEditor(editor);
        }
        return () => {
            setEditor(null);
        };
    }, [editor, setEditor]);
    // 旧的高亮逻辑已移除，现在使用动态高亮方案（见下方章节变化时的 useEffect）
    // 添加鼠标事件监听
    useEffect(() => {
        if (!editor)
            return;
        const handleMouseEnter = (e) => {
            const target = e.target;
            if (target.classList.contains('character-highlight')) {
                // 清除关闭定时器
                if (tooltipCloseTimerRef.current) {
                    clearTimeout(tooltipCloseTimerRef.current);
                    tooltipCloseTimerRef.current = null;
                }
                const characterId = target.getAttribute('data-character-id');
                const characterName = target.getAttribute('data-character-name');
                if (characterId && characterName) {
                    const rect = target.getBoundingClientRect();
                    setTooltip({
                        characterId,
                        characterName,
                        position: {
                            x: rect.left,
                            y: rect.bottom
                        }
                    });
                }
            }
        };
        const handleMouseLeave = (e) => {
            const target = e.target;
            if (target.classList.contains('character-highlight')) {
                // 鼠标移出高亮时立即关闭 tooltip
                setTooltip(null);
            }
        };
        const editorElement = editor.view.dom;
        editorElement.addEventListener('mouseenter', handleMouseEnter, true);
        editorElement.addEventListener('mouseleave', handleMouseLeave, true);
        return () => {
            editorElement.removeEventListener('mouseenter', handleMouseEnter, true);
            editorElement.removeEventListener('mouseleave', handleMouseLeave, true);
        };
    }, [editor]);
    // 当章节内容变化时更新编辑器
    useEffect(() => {
        if (editor && currentChapter) {
            const currentMarkdown = editor.storage.markdown.getMarkdown();
            const newMarkdown = currentChapter.content || '';
            // 只有内容真正不同时才更新
            if (currentMarkdown !== newMarkdown) {
                // 标记正在加载章节
                isLoadingChapterRef.current = true;
                // 清除保存定时器
                if (saveTimerRef.current) {
                    clearTimeout(saveTimerRef.current);
                    saveTimerRef.current = null;
                }
                // 更新内容
                const { from, to } = editor.state.selection;
                editor.commands.setContent(newMarkdown);
                // 重新应用角色高亮
                setTimeout(() => {
                    updateCharacterHighlights(editor, currentChapter.mentionedCharacters || []);
                    // 加载完成，重置标志
                    isLoadingChapterRef.current = false;
                }, 100);
                // 恢复光标位置
                if (newMarkdown.length > currentMarkdown.length) {
                    editor.commands.focus('end');
                }
                else {
                    try {
                        editor.commands.setTextSelection({ from, to });
                    }
                    catch {
                        editor.commands.focus('end');
                    }
                }
            }
        }
    }, [editor, currentChapter?.content, currentChapter?.id]);
    // 当角色列表变化时更新高亮（独立于内容变化）
    useEffect(() => {
        if (editor && currentChapter) {
            // 生成当前角色ID列表的字符串表示
            const currentCharacterIds = (currentChapter.mentionedCharacters || [])
                .map(c => c.id)
                .sort()
                .join(',');
            // 只有角色列表真正变化时才更新高亮
            if (currentCharacterIds !== lastCharacterIdsRef.current) {
                lastCharacterIdsRef.current = currentCharacterIds;
                // 应用动态角色高亮（先清除旧的，再应用新的）
                setTimeout(() => {
                    updateCharacterHighlights(editor, currentChapter.mentionedCharacters || []);
                }, 100); // 延迟确保内容已渲染
            }
        }
    }, [editor, currentChapter?.mentionedCharacters]);
    // 当章节切换时，清除所有定时器并重置编辑状态
    useEffect(() => {
        if (currentChapter) {
            setEditingTitle(currentChapter.title);
            lastSavedTitleRef.current = currentChapter.title;
            // 清除所有定时器
            if (debounceTimerRef.current) {
                clearTimeout(debounceTimerRef.current);
                debounceTimerRef.current = null;
            }
            if (saveTimerRef.current) {
                clearTimeout(saveTimerRef.current);
                saveTimerRef.current = null;
            }
            // 重置角色ID记录，确保新章节能正确应用高亮
            lastCharacterIdsRef.current = '';
            // 重置编辑状态，避免切换章节时触发保存
            setIsEditing(false);
        }
    }, [currentChapter?.id]);
    // 防抖函数：延迟同步章节标题
    const debouncedRenameChapter = useCallback((chapterId, newTitle) => {
        // 清除之前的定时器
        if (debounceTimerRef.current) {
            clearTimeout(debounceTimerRef.current);
        }
        // 设置新的定时器
        debounceTimerRef.current = setTimeout(async () => {
            if (newTitle.trim() && newTitle !== lastSavedTitleRef.current) {
                await renameChapter(chapterId, newTitle.trim());
                lastSavedTitleRef.current = newTitle.trim();
            }
        }, 500); // 500ms 防抖延迟
    }, [renameChapter]);
    // 组件卸载时清除定时器
    useEffect(() => {
        return () => {
            if (debounceTimerRef.current) {
                clearTimeout(debounceTimerRef.current);
            }
        };
    }, []);
    // 计算字数（使用统一的字数统计工具）
    const wordCount = useMemo(() => {
        if (!currentChapter?.content)
            return 0;
        return countWords(currentChapter.content);
    }, [currentChapter?.content]);
    if (!editor || !currentChapter) {
        return null;
    }
    return (_jsxs("div", { className: "flex flex-col h-full bg-[#f5f5f5]", children: [_jsx("div", { className: "flex-1 overflow-auto", children: _jsxs("div", { className: "mx-auto px-8 py-12", style: { maxWidth: `${maxWidth}%` }, children: [_jsx("div", { children: _jsx("input", { type: "text", value: editingTitle, onChange: (e) => {
                                    const newTitle = e.target.value;
                                    setEditingTitle(newTitle);
                                    // 使用防抖函数进行同步
                                    debouncedRenameChapter(currentChapter.id, newTitle);
                                }, onKeyDown: (e) => {
                                    if (e.key === 'Enter') {
                                        e.preventDefault();
                                        // 立即保存，清除防抖定时器
                                        if (debounceTimerRef.current) {
                                            clearTimeout(debounceTimerRef.current);
                                            debounceTimerRef.current = null;
                                        }
                                        if (editingTitle.trim() && editingTitle !== lastSavedTitleRef.current) {
                                            renameChapter(currentChapter.id, editingTitle.trim());
                                            lastSavedTitleRef.current = editingTitle.trim();
                                        }
                                        ;
                                        e.target.blur();
                                    }
                                    else if (e.key === 'Escape') {
                                        // 取消编辑，恢复上次保存的标题
                                        if (debounceTimerRef.current) {
                                            clearTimeout(debounceTimerRef.current);
                                            debounceTimerRef.current = null;
                                        }
                                        setEditingTitle(lastSavedTitleRef.current);
                                        e.target.blur();
                                    }
                                }, onBlur: () => {
                                    // 失去焦点时，如果有待处理的防抖任务，立即执行
                                    if (debounceTimerRef.current) {
                                        clearTimeout(debounceTimerRef.current);
                                        debounceTimerRef.current = null;
                                        if (editingTitle.trim() && editingTitle !== lastSavedTitleRef.current) {
                                            renameChapter(currentChapter.id, editingTitle.trim());
                                            lastSavedTitleRef.current = editingTitle.trim();
                                        }
                                    }
                                }, className: "text-2xl font-medium text-gray-900 w-full focus:outline-none bg-transparent border-b-2 border-transparent focus:border-blue-500 transition-colors cursor-text" }) }), currentChapter?.mentionedCharacters && currentChapter.mentionedCharacters.length > 0 && (_jsx("div", { className: "mb-4 px-2 py-2 bg-blue-50 dark:bg-blue-900/20 rounded-lg border border-blue-200 dark:border-blue-800", children: _jsxs("div", { className: "flex items-center gap-2 flex-wrap", children: [_jsx("span", { className: "text-xs text-gray-600 dark:text-gray-400", children: "\u672C\u7AE0\u51FA\u73B0\u89D2\u8272:" }), currentChapter.mentionedCharacters.map(char => (_jsx("span", { className: "character-highlight inline-flex items-center px-2 py-1 text-xs", "data-character-id": char.id, "data-character-name": char.name, children: char.name }, char.id)))] }) })), _jsx("div", { style: {
                                fontFamily,
                                fontSize: `${fontSize}px`,
                                lineHeight: `${lineHeight}`,
                            }, children: _jsx(EditorContent, { editor: editor, className: "novel-editor-content" }) })] }) }), _jsxs("div", { className: "flex items-center justify-between px-6 py-2 border-t bg-white text-xs text-gray-500", children: [_jsx("div", { className: "flex items-center gap-4", children: _jsxs("span", { children: ["\u5B57\u6570: ", wordCount.toLocaleString()] }) }), _jsxs("div", { className: "flex items-center gap-4", children: [_jsx("span", { children: "\u70B9\u51FB\u65F6\u95F4: 11" }), _jsx("span", { children: "\u25B2" })] })] }), tooltip && (_jsx(CharacterTooltip, { characterId: tooltip.characterId, characterName: tooltip.characterName, position: tooltip.position }))] }));
}
