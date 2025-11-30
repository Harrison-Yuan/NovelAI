import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect, useState } from 'react';
import { getCharacter } from '@/api/character.api';
export function CharacterTooltip({ characterId, position }) {
    const [character, setCharacter] = useState(null);
    const [loading, setLoading] = useState(true);
    useEffect(() => {
        const loadCharacter = async () => {
            try {
                setLoading(true);
                const data = await getCharacter(characterId);
                setCharacter(data);
            }
            catch (error) {
                console.error('加载角色详情失败:', error);
            }
            finally {
                setLoading(false);
            }
        };
        loadCharacter();
    }, [characterId]);
    return (_jsx("div", { className: "fixed z-50 bg-white dark:bg-gray-800 rounded-xl shadow-2xl border border-gray-200 dark:border-gray-700 w-80", style: {
            left: `${position.x}px`,
            top: `${position.y}px`,
            transform: 'translateY(8px)',
        }, children: loading ? (_jsxs("div", { className: "flex items-center gap-2 text-sm text-gray-500 p-4", children: [_jsx("div", { className: "w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" }), _jsx("span", { children: "\u52A0\u8F7D\u4E2D..." })] })) : character ? (_jsxs("div", { children: [_jsxs("div", { className: "px-4 py-3 border-b border-gray-100 dark:border-gray-700", children: [_jsx("h3", { className: "text-base font-medium text-gray-900 dark:text-gray-100", children: character.name }), character.status && (_jsx("p", { className: "text-xs text-gray-400 dark:text-gray-500 mt-0.5", children: character.status }))] }), _jsxs("div", { className: "px-4 py-3 space-y-3 text-sm max-h-80 overflow-y-auto", children: [character.background && (_jsxs("div", { children: [_jsx("div", { className: "text-xs text-gray-400 dark:text-gray-500 mb-1", children: "\u80CC\u666F" }), _jsx("div", { className: "text-gray-900 dark:text-gray-100 leading-relaxed", children: character.background })] })), character.personality && (_jsxs("div", { children: [_jsx("div", { className: "text-xs text-gray-400 dark:text-gray-500 mb-1", children: "\u6027\u683C" }), _jsx("div", { className: "text-gray-900 dark:text-gray-100 leading-relaxed", children: character.personality })] })), character.appearance && (_jsxs("div", { children: [_jsx("div", { className: "text-xs text-gray-400 dark:text-gray-500 mb-1", children: "\u5916\u8C8C" }), _jsx("div", { className: "text-gray-900 dark:text-gray-100 leading-relaxed", children: character.appearance })] })), character.other && (_jsxs("div", { children: [_jsx("div", { className: "text-xs text-gray-400 dark:text-gray-500 mb-1", children: "\u5176\u4ED6" }), _jsx("div", { className: "text-gray-900 dark:text-gray-100 leading-relaxed", children: character.other })] }))] })] })) : (_jsx("div", { className: "text-sm text-gray-500 p-4", children: "\u89D2\u8272\u4FE1\u606F\u52A0\u8F7D\u5931\u8D25" })) }));
}
