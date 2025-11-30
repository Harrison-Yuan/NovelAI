import { jsx as _jsx } from "react/jsx-runtime";
import * as React from "react";
import { cn } from "@/lib/utils";
const DropdownMenuContext = React.createContext({
    open: false,
    setOpen: () => { },
});
const DropdownMenu = ({ children }) => {
    const [open, setOpen] = React.useState(false);
    return (_jsx(DropdownMenuContext.Provider, { value: { open, setOpen }, children: _jsx("div", { className: "relative inline-block", children: children }) }));
};
const DropdownMenuTrigger = React.forwardRef(({ className, children, asChild, onClick, ...props }, ref) => {
    const { setOpen } = React.useContext(DropdownMenuContext);
    const handleClick = (e) => {
        e.stopPropagation();
        setOpen(true);
        onClick?.(e);
    };
    if (asChild && React.isValidElement(children)) {
        return React.cloneElement(children, {
            ref,
            onClick: handleClick,
            ...props,
        });
    }
    return (_jsx("div", { ref: ref, className: className, onClick: handleClick, ...props, children: children }));
});
DropdownMenuTrigger.displayName = "DropdownMenuTrigger";
const DropdownMenuContent = React.forwardRef(({ className, align = "start", children, ...props }, ref) => {
    const { open, setOpen } = React.useContext(DropdownMenuContext);
    const contentRef = React.useRef(null);
    React.useEffect(() => {
        if (!open)
            return;
        const handleClickOutside = (e) => {
            if (contentRef.current && !contentRef.current.contains(e.target)) {
                setOpen(false);
            }
        };
        const handleEscape = (e) => {
            if (e.key === 'Escape') {
                setOpen(false);
            }
        };
        document.addEventListener('mousedown', handleClickOutside);
        document.addEventListener('keydown', handleEscape);
        return () => {
            document.removeEventListener('mousedown', handleClickOutside);
            document.removeEventListener('keydown', handleEscape);
        };
    }, [open, setOpen]);
    if (!open)
        return null;
    return (_jsx("div", { ref: contentRef, className: cn("absolute z-50 min-w-[8rem] overflow-hidden rounded-md border bg-white p-1 shadow-md", "animate-in fade-in-80 data-[side=bottom]:slide-in-from-top-2", align === "end" ? "right-0" : "left-0", "top-full mt-1", className), ...props, children: children }));
});
DropdownMenuContent.displayName = "DropdownMenuContent";
const DropdownMenuItem = React.forwardRef(({ className, onClick, ...props }, ref) => {
    const { setOpen } = React.useContext(DropdownMenuContext);
    const handleClick = (e) => {
        onClick?.(e);
        setOpen(false);
    };
    return (_jsx("div", { ref: ref, className: cn("relative flex cursor-pointer select-none items-center rounded-sm px-2 py-1.5 text-sm outline-none", "transition-colors hover:bg-gray-100", "data-[disabled]:pointer-events-none data-[disabled]:opacity-50", className), onClick: handleClick, ...props }));
});
DropdownMenuItem.displayName = "DropdownMenuItem";
export { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem };
