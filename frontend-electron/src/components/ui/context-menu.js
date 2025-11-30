import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 右键菜单组件
 */
import { useEffect, useRef } from 'react';
export function ContextMenu({ x, y, items, onClose }) {
    const menuRef = useRef(null);
    useEffect(() => {
        const handleClickOutside = (e) => {
            if (menuRef.current && !menuRef.current.contains(e.target)) {
                onClose();
            }
        };
        const handleEscape = (e) => {
            if (e.key === 'Escape') {
                onClose();
            }
        };
        document.addEventListener('mousedown', handleClickOutside);
        document.addEventListener('keydown', handleEscape);
        return () => {
            document.removeEventListener('mousedown', handleClickOutside);
            document.removeEventListener('keydown', handleEscape);
        };
    }, [onClose]);
    return (_jsx("div", { ref: menuRef, className: "fixed bg-white rounded-md shadow-lg border border-gray-200 py-1 z-50 min-w-[120px]", style: { left: x, top: y }, children: items.map((item, index) => (_jsxs("button", { className: `w-full px-3 py-1.5 text-left text-sm hover:bg-gray-100 flex items-center gap-2 ${item.danger ? 'text-red-600' : 'text-gray-700'}`, onClick: () => {
                item.onClick();
                onClose();
            }, children: [item.icon && _jsx("span", { className: "w-4 h-4", children: item.icon }), item.label] }, index))) }));
}
