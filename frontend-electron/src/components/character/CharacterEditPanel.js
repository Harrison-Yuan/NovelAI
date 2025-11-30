import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
/**
 * 角色编辑面板
 * 显示在角色列表左侧，用于编辑角色详细信息
 */
import { useState, useEffect, useCallback, useRef } from 'react';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Network } from 'lucide-react';
import { getCharacterChapters } from '@/api/character.api';
import { CharacterRelationshipDialog } from './CharacterRelationshipDialog';
export function CharacterEditPanel({ character, characters, workId, onClose, onSave, onFieldChange }) {
    const [editedCharacter, setEditedCharacter] = useState(character);
    const [activeTab, setActiveTab] = useState('info');
    const [mentionedChapters, setMentionedChapters] = useState([]);
    const [loadingChapters, setLoadingChapters] = useState(false);
    const [savingStatus, setSavingStatus] = useState('idle');
    const [showRelationshipDialog, setShowRelationshipDialog] = useState(false);
    const debounceTimers = useRef({});
    // 当传入的character变化时，更新本地状态
    useEffect(() => {
        setEditedCharacter(character);
    }, [character]);
    // 当切换到提及章节tab时，加载章节列表
    useEffect(() => {
        if (activeTab === 'chapters' && character.id) {
            loadMentionedChapters();
        }
    }, [activeTab, character.id]);
    const loadMentionedChapters = async () => {
        console.log('开始加载提及章节, character.id:', character.id);
        setLoadingChapters(true);
        try {
            const result = await getCharacterChapters(character.id);
            console.log('API响应数据:', result);
            setMentionedChapters(result.items || []);
        }
        catch (error) {
            console.error('加载提及章节失败:', error);
            setMentionedChapters([]);
        }
        finally {
            setLoadingChapters(false);
            console.log('加载完成');
        }
    };
    // 清理定时器
    useEffect(() => {
        return () => {
            Object.values(debounceTimers.current).forEach(timer => clearTimeout(timer));
        };
    }, []);
    // 实际保存函数
    const saveField = useCallback(async (field, value) => {
        if (!onFieldChange || !character.id)
            return;
        try {
            setSavingStatus('saving');
            await onFieldChange(character.id, field, value);
            setSavingStatus('saved');
            // 2秒后恢复idle状态
            setTimeout(() => setSavingStatus('idle'), 2000);
        }
        catch (error) {
            console.error('保存失败:', error);
            setSavingStatus('idle');
        }
    }, [character.id, onFieldChange]);
    // 防抖保存函数（输入时触发）
    const handleFieldChange = useCallback((field, value) => {
        setEditedCharacter(prev => ({ ...prev, [field]: value }));
        // 清除该字段的旧定时器
        if (debounceTimers.current[field]) {
            clearTimeout(debounceTimers.current[field]);
        }
        // 设置新的防抖定时器（1.5秒后保存）
        debounceTimers.current[field] = setTimeout(() => {
            saveField(field, value);
        }, 1500);
    }, [saveField]);
    // 失焦保存函数（立即保存）
    const handleFieldBlur = useCallback((field, value) => {
        // 清除防抖定时器
        if (debounceTimers.current[field]) {
            clearTimeout(debounceTimers.current[field]);
            delete debounceTimers.current[field];
        }
        // 立即保存
        saveField(field, value);
    }, [saveField]);
    return (_jsxs("div", { className: "w-[300px] bg-white border-r border-gray-200 flex flex-col h-full", children: [_jsxs("div", { className: "flex-none border-b border-gray-200", children: [_jsxs("div", { className: "p-3", children: [_jsxs("div", { className: "flex items-center justify-between mb-2", children: [_jsx("h2", { className: "text-sm font-semibold text-gray-900", children: "\u7F16\u8F91\u89D2\u8272" }), savingStatus === 'saving' && (_jsxs("span", { className: "text-xs text-blue-600 flex items-center gap-1", children: [_jsx("span", { className: "inline-block w-3 h-3 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" }), "\u4FDD\u5B58\u4E2D..."] })), savingStatus === 'saved' && (_jsxs("span", { className: "text-xs text-green-600 flex items-center gap-1", children: [_jsx("span", { children: "\u2713" }), "\u5DF2\u4FDD\u5B58"] }))] }), _jsxs(Button, { size: "sm", variant: "outline", className: "w-full h-8 text-xs", onClick: () => setShowRelationshipDialog(true), children: [_jsx(Network, { className: "w-4 h-4 mr-1.5" }), "\u67E5\u770B\u5173\u7CFB\u7F51"] })] }), _jsxs("div", { className: "flex border-t border-gray-200", children: [_jsx("button", { className: `flex-1 px-4 py-2 text-xs font-medium transition-colors ${activeTab === 'info'
                                    ? 'text-blue-600 border-b-2 border-blue-600 bg-blue-50'
                                    : 'text-gray-600 hover:text-gray-900 hover:bg-gray-50'}`, onClick: () => setActiveTab('info'), children: "\u89D2\u8272\u4FE1\u606F" }), _jsx("button", { className: `flex-1 px-4 py-2 text-xs font-medium transition-colors ${activeTab === 'chapters'
                                    ? 'text-blue-600 border-b-2 border-blue-600 bg-blue-50'
                                    : 'text-gray-600 hover:text-gray-900 hover:bg-gray-50'}`, onClick: () => setActiveTab('chapters'), children: "\u63D0\u53CA\u7AE0\u8282" })] })] }), _jsx("div", { className: "flex-1 overflow-auto p-4 space-y-4", children: activeTab === 'info' ? (_jsxs(_Fragment, { children: [_jsxs("div", { children: [_jsx("label", { className: "block text-xs font-medium text-gray-700 mb-1.5", children: "\u89D2\u8272\u540D\u79F0" }), _jsx(Input, { value: editedCharacter.name, onChange: (e) => handleFieldChange('name', e.target.value), onBlur: (e) => handleFieldBlur('name', e.target.value), placeholder: "\u8F93\u5165\u89D2\u8272\u540D\u79F0", className: "text-sm" }), _jsx("p", { className: "text-xs text-gray-500 mt-1", children: "\uD83D\uDCA1 \u4FEE\u6539\u540D\u79F0\u4F1A\u81EA\u52A8\u66F4\u65B0\u63D0\u53CA\u5173\u7CFB\uFF0C\u4F46\u4E0D\u4F1A\u4FEE\u6539\u7AE0\u8282\u5185\u5BB9" })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-xs font-medium text-gray-700 mb-1.5", children: "\u4E0E\u4E3B\u89D2\u7684\u5173\u7CFB" }), _jsxs("select", { value: editedCharacter.relationship || '', onChange: (e) => handleFieldChange('relationship', e.target.value), className: "w-full px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500", children: [_jsx("option", { value: "", children: "\u8BF7\u9009\u62E9" }), _jsx("option", { value: "Mentor", children: "\u5BFC\u5E08" }), _jsx("option", { value: "Enemy", children: "\u654C\u4EBA" }), _jsx("option", { value: "Family", children: "\u5BB6\u4EBA" }), _jsx("option", { value: "Lover", children: "\u604B\u4EBA" }), _jsx("option", { value: "Friend", children: "\u670B\u53CB" }), _jsx("option", { value: "Rival", children: "\u5BF9\u624B" })] })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-xs font-medium text-gray-700 mb-1.5", children: "\u5F53\u524D\u72B6\u6001" }), _jsxs("select", { value: editedCharacter.status || '', onChange: (e) => handleFieldChange('status', e.target.value), className: "w-full px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500", children: [_jsx("option", { value: "", children: "\u8BF7\u9009\u62E9" }), _jsx("option", { value: "Alive", children: "\u5B58\u6D3B" }), _jsx("option", { value: "Deceased", children: "\u5DF2\u6545" }), _jsx("option", { value: "Missing", children: "\u5931\u8E2A" })] })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-xs font-medium text-gray-700 mb-1.5", children: "\u80CC\u666F" }), _jsx("textarea", { value: editedCharacter.background || '', onChange: (e) => handleFieldChange('background', e.target.value), placeholder: "\u89D2\u8272\u7684\u80CC\u666F\u6545\u4E8B\u3001\u7ECF\u5386\u7B49", className: "w-full min-h-[80px] px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none" })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-xs font-medium text-gray-700 mb-1.5", children: "\u6027\u683C" }), _jsx("textarea", { value: editedCharacter.personality || '', onChange: (e) => handleFieldChange('personality', e.target.value), placeholder: "\u89D2\u8272\u7684\u6027\u683C\u7279\u70B9\u3001\u884C\u4E3A\u4E60\u60EF\u7B49", className: "w-full min-h-[80px] px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none" })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-xs font-medium text-gray-700 mb-1.5", children: "\u5916\u8C8C" }), _jsx("textarea", { value: editedCharacter.appearance || '', onChange: (e) => handleFieldChange('appearance', e.target.value), placeholder: "\u89D2\u8272\u7684\u5916\u8C8C\u7279\u5F81\u3001\u7A7F\u7740\u6253\u626E\u7B49", className: "w-full min-h-[80px] px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none" })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-xs font-medium text-gray-700 mb-1.5", children: "\u5176\u4ED6" }), _jsx("textarea", { value: editedCharacter.other || '', onChange: (e) => handleFieldChange('other', e.target.value), placeholder: "\u5176\u4ED6\u8865\u5145\u4FE1\u606F", className: "w-full min-h-[80px] px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none" })] })] })) : (_jsxs("div", { className: "space-y-2", children: [_jsx("p", { className: "text-xs text-gray-500 mb-3", children: "\u8BE5\u89D2\u8272\u51FA\u73B0\u7684\u7AE0\u8282\u5217\u8868\uFF08\u81EA\u52A8\u68C0\u6D4B\uFF09" }), loadingChapters ? (_jsx("div", { className: "text-xs text-gray-400 text-center py-8", children: "\u52A0\u8F7D\u4E2D..." })) : mentionedChapters.length === 0 ? (_jsx("div", { className: "text-xs text-gray-400 text-center py-8", children: "\u6682\u65E0\u63D0\u53CA\u7AE0\u8282" })) : (_jsx("div", { className: "space-y-1", children: mentionedChapters.map((chapter) => (_jsxs("div", { className: "px-3 py-2 text-xs bg-gray-50 hover:bg-gray-100 rounded cursor-pointer transition-colors", children: [_jsx("div", { className: "font-medium text-gray-900", children: chapter.title }), chapter.volume_title && (_jsx("div", { className: "text-gray-500 mt-0.5", children: chapter.volume_title }))] }, chapter.id))) }))] })) }), showRelationshipDialog && (_jsx(CharacterRelationshipDialog, { workId: workId, characters: characters, currentCharacterId: character.id, onClose: () => setShowRelationshipDialog(false) }))] }));
}
