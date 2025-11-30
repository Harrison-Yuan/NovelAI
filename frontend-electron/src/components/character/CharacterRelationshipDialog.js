import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 角色关系网弹窗
 * 以弹窗形式展示角色关系网
 */
import { X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { CharacterRelationshipGraph } from './CharacterRelationshipGraph';
export function CharacterRelationshipDialog({ workId, characters, currentCharacterId, onClose }) {
    return (_jsxs("div", { className: "fixed inset-0 z-50 flex items-center justify-center", children: [_jsx("div", { className: "absolute inset-0 bg-black/50", onClick: onClose }), _jsxs("div", { className: "relative bg-white rounded-lg shadow-2xl w-[90vw] h-[85vh] max-w-7xl flex flex-col", children: [_jsxs("div", { className: "flex-none flex items-center justify-between px-6 py-4 border-b border-gray-200", children: [_jsx("h2", { className: "text-lg font-semibold text-gray-900", children: "\u89D2\u8272\u5173\u7CFB\u7F51" }), _jsx(Button, { size: "sm", variant: "ghost", className: "h-8 w-8 p-0", onClick: onClose, children: _jsx(X, { className: "w-5 h-5" }) })] }), _jsx("div", { className: "flex-1 overflow-hidden", children: _jsx(CharacterRelationshipGraph, { workId: workId, characters: characters, currentCharacterId: currentCharacterId }) })] })] }));
}
