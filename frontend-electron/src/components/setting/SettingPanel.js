import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
/**
 * 设定管理面板
 * 显示在编辑器右侧，包含设定分组和设定列表
 */
import { useState, useEffect } from 'react';
import { FilePlus, Search, FileText, FolderPlus, Trash2, Pencil } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { ScrollArea } from '@/components/ui/scroll-area';
import { SettingEditPanel } from './SettingEditPanel';
import { ContextMenu } from '@/components/ui/context-menu';
export function SettingPanel({ workId }) {
    const [searchQuery, setSearchQuery] = useState('');
    const [selectedSetting, setSelectedSetting] = useState(null);
    const [editingCategoryId, setEditingCategoryId] = useState(null);
    const [editingCategoryName, setEditingCategoryName] = useState('');
    // 右键菜单状态
    const [contextMenu, setContextMenu] = useState(null);
    // 分类列表
    const [categories, setCategories] = useState([]);
    // 设定列表
    const [settings, setSettings] = useState([]);
    const [loading, setLoading] = useState(true);
    // 组件挂载时自动选中第一个设定
    useEffect(() => {
        if (settings.length > 0 && !selectedSetting) {
            handleSelectSetting(settings[0]);
        }
    }, [settings.length]);
    // 组件卸载时清除选中的设定
    useEffect(() => {
        return () => {
            setSelectedSetting(null);
        };
    }, []);
    // 加载分类和设定数据
    useEffect(() => {
        const loadData = async () => {
            try {
                setLoading(true);
                // 1. 加载分类列表（后端会自动创建默认分类）
                const { getSettingCategories } = await import('@/api/setting.api');
                const categoriesResult = await getSettingCategories(workId);
                const loadedCategories = categoriesResult.map((cat) => ({
                    id: cat.id,
                    name: cat.name,
                    order: cat.order
                }));
                setCategories(loadedCategories);
                console.log('✅ 加载了', loadedCategories.length, '个设定分类');
                // 2. 获取设定列表
                const { getSettings } = await import('@/api/setting.api');
                const result = await getSettings(workId);
                console.log('📋 设定列表数据:', result);
                // 转换数据格式
                const loadedSettings = result.items.map((setting) => ({
                    id: setting.id,
                    name: setting.name,
                    categoryId: setting.category_id || loadedCategories[0]?.id,
                    content: setting.content
                }));
                setSettings(loadedSettings);
                console.log('✅ 加载了', loadedSettings.length, '个设定');
            }
            catch (error) {
                console.error('❌ 加载数据失败:', error);
            }
            finally {
                setLoading(false);
            }
        };
        if (workId) {
            loadData();
        }
    }, [workId]);
    // 过滤设定（只按搜索词过滤）
    const filteredSettings = settings.filter(setting => {
        return setting.name.toLowerCase().includes(searchQuery.toLowerCase());
    });
    // 按分类分组
    const groupedSettings = categories.map(category => ({
        ...category,
        settings: filteredSettings.filter(setting => setting.categoryId === category.id),
    }));
    // 处理新建分类
    const handleCreateCategory = async () => {
        try {
            const { createSettingCategory } = await import('@/api/setting.api');
            const result = await createSettingCategory({
                name: '新分类',
                work_id: workId,
                order: categories.length + 1
            });
            const newCategory = {
                id: result.id,
                name: result.name,
                order: result.order,
            };
            setCategories([...categories, newCategory]);
            setEditingCategoryId(newCategory.id);
            setEditingCategoryName(newCategory.name);
            console.log('✅ 设定分类创建成功:', result);
        }
        catch (error) {
            const { getErrorMessage } = await import('@/utils/errorHandler');
            const errorMsg = getErrorMessage(error);
            console.error('创建设定分类失败:', errorMsg, error);
            alert(`创建设定分类失败: ${errorMsg}`);
        }
    };
    // 处理编辑分类名称
    const handleEditCategoryName = (categoryId, currentName) => {
        setEditingCategoryId(categoryId);
        setEditingCategoryName(currentName);
    };
    // 处理保存分类名称
    const handleSaveCategoryName = async () => {
        if (editingCategoryId && editingCategoryName.trim()) {
            try {
                const { updateSettingCategory } = await import('@/api/setting.api');
                await updateSettingCategory(editingCategoryId, editingCategoryName.trim());
                setCategories(categories.map(cat => cat.id === editingCategoryId
                    ? { ...cat, name: editingCategoryName.trim() }
                    : cat));
                console.log('✅ 设定分类名称更新成功');
            }
            catch (error) {
                const { getErrorMessage } = await import('@/utils/errorHandler');
                const errorMsg = getErrorMessage(error);
                console.error('更新设定分类名称失败:', errorMsg, error);
                alert(`更新设定分类名称失败: ${errorMsg}`);
            }
        }
        setEditingCategoryId(null);
        setEditingCategoryName('');
    };
    // 处理删除分类
    const handleDeleteCategory = async (categoryId) => {
        const categorySettings = settings.filter(setting => setting.categoryId === categoryId);
        if (categorySettings.length > 0) {
            alert(`该分类下还有 ${categorySettings.length} 个设定，无法删除`);
            return;
        }
        const category = categories.find(cat => cat.id === categoryId);
        if (window.confirm(`确定要删除分类「${category?.name}」吗？`)) {
            try {
                const { deleteSettingCategory } = await import('@/api/setting.api');
                await deleteSettingCategory(categoryId);
                setCategories(categories.filter(cat => cat.id !== categoryId));
                console.log('✅ 设定分类删除成功');
            }
            catch (error) {
                const { getErrorMessage } = await import('@/utils/errorHandler');
                const errorMsg = getErrorMessage(error);
                console.error('删除设定分类失败:', errorMsg, error);
                alert(`删除设定分类失败: ${errorMsg}`);
            }
        }
    };
    // 处理新建设定
    const handleCreateSetting = async (categoryId) => {
        try {
            const { createSetting } = await import('@/api/setting.api');
            const result = await createSetting({
                name: '新设定',
                work_id: workId,
                category_id: categoryId
            });
            const newSetting = {
                id: result.id,
                name: result.name,
                categoryId,
            };
            setSettings([...settings, newSetting]);
            setSelectedSetting(newSetting);
            console.log('✅ 设定创建成功:', result);
        }
        catch (error) {
            const { getErrorMessage } = await import('@/utils/errorHandler');
            const errorMsg = getErrorMessage(error);
            console.error('创建设定失败:', errorMsg, error);
            alert(`创建设定失败: ${errorMsg}`);
        }
    };
    // 处理删除设定
    const handleDeleteSetting = async (setting) => {
        if (window.confirm(`确定要删除设定「${setting.name}」吗？`)) {
            try {
                const { deleteSetting } = await import('@/api/setting.api');
                await deleteSetting(setting.id);
                setSettings(settings.filter(s => s.id !== setting.id));
                if (selectedSetting?.id === setting.id) {
                    setSelectedSetting(null);
                }
                console.log('✅ 设定删除成功');
            }
            catch (error) {
                const { getErrorMessage } = await import('@/utils/errorHandler');
                const errorMsg = getErrorMessage(error);
                console.error('删除设定失败:', errorMsg, error);
                alert(`删除设定失败: ${errorMsg}`);
            }
        }
    };
    // 处理选择设定（加载详情）
    const handleSelectSetting = async (setting) => {
        try {
            const { getSetting } = await import('@/api/setting.api');
            const details = await getSetting(setting.id);
            const fullSetting = {
                ...setting,
                content: details.content
            };
            setSelectedSetting(fullSetting);
            console.log('✅ 加载设定详情:', fullSetting);
        }
        catch (error) {
            console.error('加载设定详情失败:', error);
            setSelectedSetting(setting);
        }
    };
    // 处理字段自动保存
    const handleFieldChange = async (settingId, field, value) => {
        try {
            const { updateSettingField } = await import('@/api/setting.api');
            await updateSettingField(settingId, field, value);
            setSettings(settings.map(s => s.id === settingId ? { ...s, [field]: value } : s));
            console.log(`✅ 字段 ${field} 已自动保存`);
        }
        catch (error) {
            console.error('自动保存失败:', error);
        }
    };
    return (_jsxs(_Fragment, { children: [selectedSetting && (_jsx(SettingEditPanel, { setting: selectedSetting, onClose: () => setSelectedSetting(null), onFieldChange: handleFieldChange })), _jsxs("div", { className: "w-[162px] bg-white border-l border-gray-200 flex flex-col h-full", children: [_jsxs("div", { className: "flex-none p-3 border-b border-gray-200", children: [_jsxs("div", { className: "flex items-center justify-between mb-3", children: [_jsx("h2", { className: "text-sm font-semibold text-gray-900", children: "\u8BBE\u5B9A" }), _jsx(Button, { size: "sm", variant: "ghost", className: "h-6 w-6 p-0", onClick: handleCreateCategory, title: "\u65B0\u5EFA\u5206\u7C7B", children: _jsx(FolderPlus, { className: "w-4 h-4" }) })] }), _jsxs("div", { className: "relative", children: [_jsx(Search, { className: "absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" }), _jsx(Input, { placeholder: "\u641C\u7D22\u8BBE\u5B9A...", value: searchQuery, onChange: (e) => setSearchQuery(e.target.value), className: "pl-9" })] })] }), _jsx(ScrollArea, { className: "flex-1", children: _jsxs("div", { className: "p-2 space-y-3", children: [loading ? (_jsx("div", { className: "flex items-center justify-center py-8", children: _jsx("div", { className: "text-xs text-gray-500", children: "\u52A0\u8F7D\u4E2D..." }) })) : groupedSettings.map(category => (_jsxs("div", { className: "space-y-2", children: [_jsx("div", { className: "flex items-center justify-between px-2 py-2 cursor-pointer hover:bg-gray-100 rounded-md transition-colors", onContextMenu: (e) => {
                                                e.preventDefault();
                                                setContextMenu({
                                                    x: e.clientX,
                                                    y: e.clientY,
                                                    type: 'category',
                                                    data: category
                                                });
                                            }, children: editingCategoryId === category.id ? (_jsx(Input, { value: editingCategoryName, onChange: (e) => setEditingCategoryName(e.target.value), onBlur: handleSaveCategoryName, onKeyDown: (e) => {
                                                    if (e.key === 'Enter')
                                                        handleSaveCategoryName();
                                                    if (e.key === 'Escape') {
                                                        setEditingCategoryId(null);
                                                        setEditingCategoryName('');
                                                    }
                                                }, autoFocus: true, className: "h-6 text-xs px-2", onClick: (e) => e.stopPropagation() })) : (_jsxs("div", { className: "flex items-center gap-1.5 flex-1 min-h-[24px]", children: [_jsx("h3", { className: "text-xs font-medium text-gray-600", children: category.name }), _jsxs("span", { className: "text-xs text-gray-400", children: ["(", category.settings.length, ")"] })] })) }), _jsx("div", { className: "space-y-1", children: category.settings.map(setting => (_jsx("div", { className: "flex items-center justify-between px-3 py-2 rounded-md hover:bg-gray-100 transition-colors cursor-pointer", onClick: () => handleSelectSetting(setting), onContextMenu: (e) => {
                                                    e.preventDefault();
                                                    e.stopPropagation();
                                                    setContextMenu({
                                                        x: e.clientX,
                                                        y: e.clientY,
                                                        type: 'setting',
                                                        data: setting
                                                    });
                                                }, children: _jsx("span", { className: "text-sm text-gray-700 truncate", children: setting.name }) }, setting.id))) })] }, category.id))), filteredSettings.length === 0 && !loading && (_jsxs("div", { className: "text-center py-8 px-4", children: [_jsx(FileText, { className: "w-10 h-10 text-gray-300 mx-auto mb-2" }), _jsx("p", { className: "text-xs text-gray-500 mb-3", children: searchQuery ? '没有找到匹配的设定' : '还没有创建设定' }), _jsxs(Button, { size: "sm", variant: "outline", className: "h-7 text-xs", onClick: () => {
                                                console.log('🔘 点击创建设定按钮, categories:', categories);
                                                // 后端保证至少有默认分类，直接在第一个分类下创建设定
                                                if (categories.length > 0) {
                                                    console.log('✅ 在分类下创建设定:', categories[0]);
                                                    handleCreateSetting(categories[0].id);
                                                }
                                                else {
                                                    console.error('❌ 没有可用的分类');
                                                    alert('加载分类失败，请刷新页面重试');
                                                }
                                            }, children: [_jsx(FilePlus, { className: "w-3 h-3 mr-1" }), "\u521B\u5EFA\u8BBE\u5B9A"] })] }))] }) }), _jsx("div", { className: "flex-none p-3 border-t border-gray-200 bg-gray-50", children: _jsx("p", { className: "text-xs text-gray-500 text-center", children: "\uD83D\uDCA1 \u53F3\u952E\u83DC\u5355\u7BA1\u7406\u5206\u7C7B\u548C\u8BBE\u5B9A" }) })] }), contextMenu && (_jsx(ContextMenu, { x: contextMenu.x, y: contextMenu.y, items: contextMenu.type === 'category'
                    ? [
                        {
                            label: '重命名',
                            icon: _jsx(Pencil, { className: "w-4 h-4" }),
                            onClick: () => {
                                const cat = contextMenu.data;
                                handleEditCategoryName(cat.id, cat.name);
                            }
                        },
                        {
                            label: '新建设定',
                            icon: _jsx(FilePlus, { className: "w-4 h-4" }),
                            onClick: () => {
                                const cat = contextMenu.data;
                                handleCreateSetting(cat.id);
                            }
                        },
                        {
                            label: '删除分类',
                            icon: _jsx(Trash2, { className: "w-4 h-4" }),
                            danger: true,
                            onClick: () => {
                                const cat = contextMenu.data;
                                handleDeleteCategory(cat.id);
                            }
                        }
                    ]
                    : [
                        {
                            label: '删除',
                            icon: _jsx(Trash2, { className: "w-4 h-4" }),
                            danger: true,
                            onClick: () => {
                                const setting = contextMenu.data;
                                handleDeleteSetting(setting);
                            }
                        }
                    ], onClose: () => setContextMenu(null) }))] }));
}
