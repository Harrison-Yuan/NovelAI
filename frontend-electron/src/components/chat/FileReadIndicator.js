import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
export const FileReadIndicator = ({ fileName, lineStart, lineEnd }) => {
    const getLineRange = () => {
        if (lineStart && lineEnd) {
            return `#L${lineStart}-${lineEnd}`;
        }
        if (lineStart) {
            return `#L${lineStart}`;
        }
        return '';
    };
    return (_jsxs("div", { className: "inline-flex items-center gap-1.5 px-2 py-1 bg-gray-100 dark:bg-gray-800 rounded text-xs text-gray-700 dark:text-gray-300 font-mono", children: [_jsx("span", { className: "text-blue-600 dark:text-blue-400", children: "\uD83D\uDCC4" }), _jsx("span", { children: "Read" }), _jsx("span", { className: "font-semibold", children: fileName }), getLineRange() && (_jsx("span", { className: "text-gray-500 dark:text-gray-400", children: getLineRange() }))] }));
};
