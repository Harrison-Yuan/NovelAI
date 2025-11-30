import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 编辑角色关系对话框
 */
import { useState } from 'react';
import { X, Trash2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { updateCharacterRelationship, deleteCharacterRelationship } from '@/api/character-relationship.api';
const RELATIONSHIP_TYPES = [
    { value: 'family', label: '家人', examples: ['父子', '母女', '兄弟', '姐妹'] },
    { value: 'friend', label: '朋友', examples: ['好友', '挚友', '知己'] },
    { value: 'enemy', label: '敌人', examples: ['仇敌', '对手', '竞争者'] },
    { value: 'mentor', label: '师徒', examples: ['师父', '徒弟', '导师'] },
    { value: 'lover', label: '爱情', examples: ['恋人', '夫妻', '情侣'] },
    { value: 'other', label: '其他', examples: ['同事', '邻居', '陌生人'] }
];
export function EditRelationshipDialog({ relationship, onClose, onSuccess }) {
    const [relationshipType, setRelationshipType] = useState(relationship.relationship_type);
    const [relationshipLabel, setRelationshipLabel] = useState(relationship.relationship_label);
    const [description, setDescription] = useState(relationship.description || '');
    const [strength, setStrength] = useState(relationship.strength);
    const [isBidirectional, setIsBidirectional] = useState(relationship.is_bidirectional);
    const [saving, setSaving] = useState(false);
    const [deleting, setDeleting] = useState(false);
    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!relationshipLabel.trim()) {
            alert('请输入关系标签');
            return;
        }
        try {
            setSaving(true);
            await updateCharacterRelationship(relationship.id, {
                relationship_type: relationshipType,
                relationship_label: relationshipLabel.trim(),
                description: description.trim() || undefined,
                strength,
                is_bidirectional: isBidirectional
            });
            onSuccess();
        }
        catch (error) {
            console.error('更新关系失败:', error);
            alert(error.response?.data?.detail || '更新关系失败');
        }
        finally {
            setSaving(false);
        }
    };
    const handleDelete = async () => {
        if (!window.confirm('确定要删除这个关系吗？'))
            return;
        try {
            setDeleting(true);
            await deleteCharacterRelationship(relationship.id);
            onSuccess();
        }
        catch (error) {
            console.error('删除关系失败:', error);
            alert(error.response?.data?.detail || '删除关系失败');
        }
        finally {
            setDeleting(false);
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
    return (_jsx("div", { className: "fixed inset-0 bg-black/50 flex items-center justify-center z-50", children: _jsxs("div", { className: "bg-white rounded-lg shadow-xl w-[500px] max-h-[90vh] overflow-y-auto", children: [_jsxs("div", { className: "flex items-center justify-between p-4 border-b", children: [_jsx("h3", { className: "text-lg font-semibold", children: "\u7F16\u8F91\u89D2\u8272\u5173\u7CFB" }), _jsx("button", { onClick: onClose, className: "text-gray-400 hover:text-gray-600", children: _jsx(X, { className: "w-5 h-5" }) })] }), _jsxs("form", { onSubmit: handleSubmit, className: "p-4 space-y-4", children: [_jsx("div", { className: "bg-gray-50 border border-gray-200 rounded-md p-3", children: _jsxs("p", { className: "text-xs text-gray-600", children: [_jsx("span", { className: "font-semibold", children: relationship.source_character_name }), ' → ', _jsx("span", { className: "font-semibold", children: relationship.target_character_name })] }) }), _jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-1", children: "\u5173\u7CFB\u7C7B\u578B" }), _jsx("select", { value: relationshipType, onChange: (e) => handleTypeChange(e.target.value), className: "w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500", children: RELATIONSHIP_TYPES.map(type => (_jsx("option", { value: type.value, children: type.label }, type.value))) })] }), _jsxs("div", { children: [_jsxs("label", { className: "block text-sm font-medium text-gray-700 mb-1", children: ["\u5173\u7CFB\u6807\u7B7E ", _jsx("span", { className: "text-red-500", children: "*" })] }), _jsx(Input, { value: relationshipLabel, onChange: (e) => setRelationshipLabel(e.target.value), placeholder: "\u5982\uFF1A\u7236\u5B50\u3001\u5E08\u5F92\u3001\u597D\u53CB", required: true }), _jsx("div", { className: "mt-1 flex flex-wrap gap-1", children: RELATIONSHIP_TYPES.find(t => t.value === relationshipType)?.examples.map(example => (_jsx("button", { type: "button", onClick: () => setRelationshipLabel(example), className: "text-xs px-2 py-1 bg-gray-100 hover:bg-gray-200 rounded", children: example }, example))) })] }), _jsxs("div", { children: [_jsx("label", { className: "block text-sm font-medium text-gray-700 mb-1", children: "\u5173\u7CFB\u63CF\u8FF0\uFF08\u53EF\u9009\uFF09" }), _jsx(Textarea, { value: description, onChange: (e) => setDescription(e.target.value), placeholder: "\u8BE6\u7EC6\u63CF\u8FF0\u8FD9\u6BB5\u5173\u7CFB...", rows: 3 })] }), _jsxs("div", { children: [_jsxs("label", { className: "block text-sm font-medium text-gray-700 mb-1", children: ["\u5173\u7CFB\u5F3A\u5EA6: ", strength] }), _jsx("input", { type: "range", min: "1", max: "10", value: strength, onChange: (e) => setStrength(Number(e.target.value)), className: "w-full" }), _jsxs("div", { className: "flex justify-between text-xs text-gray-500", children: [_jsx("span", { children: "\u5F31" }), _jsx("span", { children: "\u5F3A" })] })] }), _jsxs("div", { className: "flex items-center gap-2", children: [_jsx("input", { type: "checkbox", id: "bidirectional", checked: isBidirectional, onChange: (e) => setIsBidirectional(e.target.checked), className: "w-4 h-4" }), _jsx("label", { htmlFor: "bidirectional", className: "text-sm text-gray-700", children: "\u53CC\u5411\u5173\u7CFB\uFF08\u4E24\u4E2A\u89D2\u8272\u4E92\u76F8\u6709\u8FD9\u79CD\u5173\u7CFB\uFF09" })] }), _jsxs("div", { className: "flex justify-between pt-4", children: [_jsxs(Button, { type: "button", variant: "outline", onClick: handleDelete, disabled: deleting || saving, className: "text-red-600 hover:text-red-700 hover:bg-red-50", children: [_jsx(Trash2, { className: "w-4 h-4 mr-1" }), deleting ? '删除中...' : '删除关系'] }), _jsxs("div", { className: "flex gap-2", children: [_jsx(Button, { type: "button", variant: "outline", onClick: onClose, disabled: saving || deleting, children: "\u53D6\u6D88" }), _jsx(Button, { type: "submit", disabled: saving || deleting, children: saving ? '保存中...' : '保存修改' })] })] })] })] }) }));
}
