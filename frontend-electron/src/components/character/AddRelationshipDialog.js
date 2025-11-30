import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 添加角色关系对话框
 */
import { useState } from 'react';
import { X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { createCharacterRelationship } from '@/api/character-relationship.api';
const RELATIONSHIP_TYPES = [
    { value: 'family', label: '家人', examples: ['父子', '母女', '兄弟', '姐妹'] },
    { value: 'friend', label: '朋友', examples: ['好友', '挚友', '知己'] },
    { value: 'enemy', label: '敌人', examples: ['仇敌', '对手', '竞争者'] },
    { value: 'mentor', label: '师徒', examples: ['师父', '徒弟', '导师'] },
    { value: 'lover', label: '爱情', examples: ['恋人', '夫妻', '情侣'] },
    { value: 'other', label: '其他', examples: ['同事', '邻居', '陌生人'] }
];
export function AddRelationshipDialog({ workId, characters, defaultSourceCharacterId, onClose, onSuccess }) {
    const [sourceCharacterId, setSourceCharacterId] = useState(defaultSourceCharacterId || '');
    const [targetCharacterId, setTargetCharacterId] = useState('');
    const [relationshipType, setRelationshipType] = useState('friend');
    const [relationshipLabel, setRelationshipLabel] = useState('');
    const [description, setDescription] = useState('');
    const [strength, setStrength] = useState(5);
    const [isBidirectional, setIsBidirectional] = useState(true);
    const [saving, setSaving] = useState(false);
    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!sourceCharacterId || !targetCharacterId) {
            alert('请选择角色');
            return;
        }
        if (sourceCharacterId === targetCharacterId) {
            alert('不能选择相同的角色');
            return;
        }
        if (!relationshipLabel.trim()) {
            alert('请输入关系标签');
            return;
        }
        try {
            setSaving(true);
            await createCharacterRelationship({
                work_id: workId,
                source_character_id: sourceCharacterId,
                target_character_id: targetCharacterId,
                relationship_type: relationshipType,
                relationship_label: relationshipLabel.trim(),
                description: description.trim() || undefined,
                strength,
                is_bidirectional: isBidirectional
            });
            onSuccess();
        }
        catch (error) {
            console.error('创建关系失败:', error);
            alert(error.response?.data?.detail || '创建关系失败');
        }
        finally {
            setSaving(false);
        }
    };
    // 选择关系类型时自动填充示例标签
    const handleTypeChange = (type) => {
        setRelationshipType(type);
        const typeInfo = RELATIONSHIP_TYPES.find(t => t.value === type);
        if (typeInfo && typeInfo.examples.length > 0) {
            setRelationshipLabel(typeInfo.examples[0]);
        }
    };
    return (_jsx("div", { className: "fixed inset-0 bg-black/50 flex items-center justify-center z-50", children: _jsxs("div", { className: "bg-white rounded-lg shadow-xl w-[500px] max-h-[90vh] overflow-y-auto", children: [_jsxs("div", { className: "flex items-center justify-between p-4 border-b", children: [_jsx("h3", { className: "text-lg font-semibold", children: "\u6DFB\u52A0\u89D2\u8272\u5173\u7CFB" }), _jsx("button", { onClick: onClose, className: "text-gray-400 hover:text-gray-600", children: _jsx(X, { className: "w-5 h-5" }) })] }), _jsxs("form", { onSubmit: handleSubmit, className: "p-4 space-y-4", children: [defaultSourceCharacterId && (_jsx("div", { className: "bg-blue-50 border border-blue-200 rounded-md p-3", children: _jsxs("p", { className: "text-xs text-blue-700", children: ["\u5DF2\u9009\u62E9 ", _jsx("span", { className: "font-semibold", children: characters.find(c => c.id === defaultSourceCharacterId)?.name }), " \u4F5C\u4E3A\u6E90\u89D2\u8272"] }) })), _jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-1", children: "\u6E90\u89D2\u8272" }), _jsxs("select", { value: sourceCharacterId, onChange: (e) => setSourceCharacterId(e.target.value), className: "w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500", required: true, children: [_jsx("option", { value: "", children: "\u8BF7\u9009\u62E9\u89D2\u8272" }), characters.map(char => (_jsx("option", { value: char.id, children: char.name }, char.id)))] })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-1", children: "\u76EE\u6807\u89D2\u8272" }), _jsxs("select", { value: targetCharacterId, onChange: (e) => setTargetCharacterId(e.target.value), className: "w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500", required: true, children: [_jsx("option", { value: "", children: "\u8BF7\u9009\u62E9\u89D2\u8272" }), characters.map(char => (_jsx("option", { value: char.id, children: char.name }, char.id)))] })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-1", children: "\u5173\u7CFB\u7C7B\u578B" }), _jsx("select", { value: relationshipType, onChange: (e) => handleTypeChange(e.target.value), className: "w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500", children: RELATIONSHIP_TYPES.map(type => (_jsx("option", { value: type.value, children: type.label }, type.value))) })] }), _jsxs("div", { children: [_jsxs("label", { className: "block text-sm font-medium text-gray-700 mb-1", children: ["\u5173\u7CFB\u6807\u7B7E ", _jsx("span", { className: "text-red-500", children: "*" })] }), _jsx(Input, { value: relationshipLabel, onChange: (e) => setRelationshipLabel(e.target.value), placeholder: "\u5982\uFF1A\u7236\u5B50\u3001\u5E08\u5F92\u3001\u597D\u53CB", required: true }), _jsx("div", { className: "mt-1 flex flex-wrap gap-1", children: RELATIONSHIP_TYPES.find(t => t.value === relationshipType)?.examples.map(example => (_jsx("button", { type: "button", onClick: () => setRelationshipLabel(example), className: "text-xs px-2 py-1 bg-gray-100 hover:bg-gray-200 rounded", children: example }, example))) })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-1", children: "\u5173\u7CFB\u63CF\u8FF0\uFF08\u53EF\u9009\uFF09" }), _jsx(Textarea, { value: description, onChange: (e) => setDescription(e.target.value), placeholder: "\u8BE6\u7EC6\u63CF\u8FF0\u8FD9\u6BB5\u5173\u7CFB...", rows: 3 })] }), _jsxs("div", { children: [_jsxs("label", { className: "block text-sm font-medium text-gray-700 mb-1", children: ["\u5173\u7CFB\u5F3A\u5EA6: ", strength] }), _jsx("input", { type: "range", min: "1", max: "10", value: strength, onChange: (e) => setStrength(Number(e.target.value)), className: "w-full" }), _jsxs("div", { className: "flex justify-between text-xs text-gray-500", children: [_jsx("span", { children: "\u5F31" }), _jsx("span", { children: "\u5F3A" })] })] }), _jsxs("div", { className: "flex items-center gap-2", children: [_jsx("input", { type: "checkbox", id: "bidirectional", checked: isBidirectional, onChange: (e) => setIsBidirectional(e.target.checked), className: "w-4 h-4" }), _jsx("label", { htmlFor: "bidirectional", className: "text-sm text-gray-700", children: "\u53CC\u5411\u5173\u7CFB\uFF08\u4E24\u4E2A\u89D2\u8272\u4E92\u76F8\u6709\u8FD9\u79CD\u5173\u7CFB\uFF09" })] }), _jsxs("div", { className: "flex justify-end gap-2 pt-4", children: [_jsx(Button, { type: "button", variant: "outline", onClick: onClose, disabled: saving, children: "\u53D6\u6D88" }), _jsx(Button, { type: "submit", disabled: saving, children: saving ? '创建中...' : '创建关系' })] })] })] }) }));
}
