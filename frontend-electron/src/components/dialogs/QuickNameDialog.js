import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
/**
 * 快速取名对话框 - 重构版
 * 使用配置驱动，统一处理所有分类
 */
import { useState } from 'react';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { RefreshCw } from 'lucide-react';
import { nameApi } from '@/api/name.api';
import { CATEGORY_CONFIGS, COMMON_OPTIONS, getRandomSuffixOptions, getCategoryConfig } from './QuickNameDialog.config';
// 为每个分类生成默认示例名字（估算约75个填满右侧区域）
const generateSampleNames = (category) => {
    const count = 75;
    switch (category) {
        case 'character':
            const surnames = ['梅', '丁', '凤', '郝', '廖', '刘', '顾', '常', '俞', '仲', '麻', '高', '席', '葛', '匡', '廉', '袁', '安'];
            const names = ['博宇', '志勇', '暮璃', '晴缀', '语晨', '幼蓉', '斯年', '诗诗', '来纪', '晨泽', '守诚', '灵霄', '若川', '向彤', '香旋', '睿达', '汝贤', '皓宇'];
            return Array.from({ length: count }, (_, i) => surnames[i % surnames.length] + names[i % names.length]);
        case 'location':
            const locationPrefixes = ['青云', '天元', '紫霄', '玄武', '朱雀', '白虎', '苍龙', '凤鸣', '龙渊', '神木', '灵泉', '仙霞', '碧落', '九霄', '太虚', '混元', '无极', '太乙'];
            const locationSuffixes = ['城', '镇', '府', '港', '湾', '岛', '郡', '州', '村', '山', '谷', '峰', '崖', '洞', '宫', '殿', '阁', '楼'];
            return Array.from({ length: count }, (_, i) => locationPrefixes[i % locationPrefixes.length] + locationSuffixes[i % locationSuffixes.length]);
        case 'power':
            const powerPrefixes = ['天', '地', '玄', '黄', '青', '赤', '白', '黑', '紫', '金', '银', '铜', '铁', '木', '水', '火', '土', '风'];
            const powerSuffixes = ['门', '派', '宗', '教', '会', '盟', '帮', '堂', '阁', '楼', '殿', '宫', '府', '院', '社', '团', '组', '联'];
            return Array.from({ length: count }, (_, i) => powerPrefixes[i % powerPrefixes.length] + powerSuffixes[i % powerSuffixes.length]);
        case 'skill':
            const skillPrefixes = ['天罡', '地煞', '九霄', '太虚', '混元', '无极', '太乙', '玄冥', '紫霄', '青云', '碧落', '赤霄', '金刚', '龙象', '凤舞', '虎啸', '狮吼', '鹰击'];
            const skillSuffixes = ['剑', '掌', '拳', '指', '腿', '刀', '枪', '棍', '诀', '术', '法', '功', '式', '招', '手', '爪', '步', '身'];
            return Array.from({ length: count }, (_, i) => skillPrefixes[i % skillPrefixes.length] + skillSuffixes[i % skillSuffixes.length]);
        case 'equipment':
            const equipPrefixes = ['龙渊', '凤鸣', '虎啸', '狮吼', '麒麟', '玄武', '朱雀', '白虎', '青龙', '天罡', '地煞', '紫霄', '碧落', '赤霄', '金刚', '银月', '铜雀', '铁血'];
            const equipSuffixes = ['剑', '刀', '枪', '戟', '斧', '锤', '弓', '弩', '甲', '盔', '盾', '靴', '袍', '珠', '符', '印', '镜', '钟'];
            return Array.from({ length: count }, (_, i) => equipPrefixes[i % equipPrefixes.length] + equipSuffixes[i % equipSuffixes.length]);
        case 'monster':
            const monsterPrefixes = ['赤炎', '冰霜', '雷电', '暗影', '光明', '毒瘴', '狂风', '巨石', '深渊', '血月', '幽冥', '烈焰', '寒冰', '雷霆', '暗黑', '圣光', '剧毒', '狂暴'];
            const monsterSuffixes = ['兽', '妖', '怪', '精', '魔', '鬼', '灵', '龙', '凤', '虎', '狼', '豹', '熊', '狮', '鹰', '蛇', '蝎', '蛛'];
            return Array.from({ length: count }, (_, i) => monsterPrefixes[i % monsterPrefixes.length] + monsterSuffixes[i % monsterSuffixes.length]);
        case 'item':
            // 道具使用配置中的预设名称
            return [];
        default:
            return [];
    }
};
export function QuickNameDialog({ open, onOpenChange, onSelectName, }) {
    const [selectedCategory, setSelectedCategory] = useState('character');
    // 初始化时根据默认分类设置字段值
    const initialConfig = getCategoryConfig('character');
    const [fieldValues, setFieldValues] = useState({
        location: '中国',
        gender: '不限',
        wordCount: '不限',
        surname: '',
        suffix: initialConfig.suffixField?.defaultValue || '',
        type: initialConfig.typeField?.defaultValue || '',
    });
    const [requirement, setRequirement] = useState('');
    const [generatedNames, setGeneratedNames] = useState(generateSampleNames('character'));
    const [isGenerating, setIsGenerating] = useState(false);
    const currentConfig = getCategoryConfig(selectedCategory);
    const updateField = (field, value) => {
        setFieldValues(prev => ({ ...prev, [field]: value }));
    };
    const handleCategoryChange = (categoryId) => {
        setSelectedCategory(categoryId);
        const config = getCategoryConfig(categoryId);
        // 切换分类时重置所有字段为默认值，避免参数相互影响
        setFieldValues({
            location: '中国',
            gender: '不限',
            wordCount: '不限',
            surname: '',
            suffix: config.suffixField?.defaultValue || '',
            type: config.typeField?.defaultValue || '',
        });
        // 清空取名灵感
        setRequirement('');
        // 切换分类时加载该分类的默认示例名字
        setGeneratedNames(generateSampleNames(categoryId));
    };
    const handleRandomSurname = async (surnameType) => {
        try {
            const surname = await nameApi.getRandomSurname({
                location: fieldValues.location,
                surname_type: surnameType
            });
            updateField('surname', surname);
        }
        catch (error) {
            console.error('获取随机姓氏失败:', error);
        }
    };
    const handleRandomSuffix = () => {
        const options = getRandomSuffixOptions(currentConfig, fieldValues.type);
        if (options.length > 0) {
            const randomSuffix = options[Math.floor(Math.random() * options.length)];
            updateField('suffix', randomSuffix);
        }
    };
    const handleGenerateName = async () => {
        setIsGenerating(true);
        try {
            const names = await nameApi.generateNames({
                category: selectedCategory,
                location: fieldValues.location,
                gender: fieldValues.gender,
                word_count: fieldValues.wordCount,
                surname: fieldValues.surname,
                suffix: fieldValues.suffix,
                skill_type: selectedCategory === 'skill' ? fieldValues.type : undefined,
                equipment_type: selectedCategory === 'equipment' ? fieldValues.type : undefined,
                monster_type: selectedCategory === 'monster' ? fieldValues.type : undefined,
                item_type: selectedCategory === 'item' ? fieldValues.type : undefined,
                requirement,
            });
            setGeneratedNames(names);
        }
        catch (error) {
            console.error('生成名字失败:', error);
            setGeneratedNames(generateSampleNames(selectedCategory));
        }
        finally {
            setIsGenerating(false);
        }
    };
    return (_jsx(Dialog, { open: open, onOpenChange: onOpenChange, children: _jsxs(DialogContent, { className: "sm:max-w-[900px] max-h-[80vh] overflow-hidden flex flex-col", children: [_jsx(DialogHeader, { children: _jsx(DialogTitle, { children: "\u5FEB\u901F\u53D6\u540D" }) }), _jsxs("div", { className: "flex gap-6 flex-1 overflow-hidden", children: [_jsx("div", { className: "w-[200px] flex-none space-y-2 overflow-y-auto", children: CATEGORY_CONFIGS.map((config) => (_jsx("button", { onClick: () => handleCategoryChange(config.id), className: `w-full px-4 h-[32px] text-left rounded-lg transition-colors ${selectedCategory === config.id
                                    ? 'bg-blue-50 text-blue-600 font-medium'
                                    : 'hover:bg-gray-100'}`, children: config.name }, config.id))) }), _jsxs("div", { className: "flex-1 space-y-6 overflow-y-auto", children: [currentConfig.typeField && (_jsxs("div", { className: "space-y-2", children: [_jsx("label", { className: "text-sm font-medium", children: currentConfig.typeField.label }), _jsx("div", { className: "flex flex-wrap gap-2", children: currentConfig.typeField.options.map((option) => (_jsx("button", { onClick: () => updateField('type', option), className: `px-4 h-[32px] rounded-lg border transition-colors ${fieldValues.type === option
                                                    ? 'border-blue-500 bg-blue-50 text-blue-600'
                                                    : 'border-gray-300 hover:border-gray-400'}`, children: option }, option))) })] })), currentConfig.hasLocation && (_jsxs("div", { className: "space-y-2", children: [_jsx("label", { className: "text-sm font-medium", children: "\u4F4D\u7F6E" }), _jsx("div", { className: "flex gap-2", children: COMMON_OPTIONS.locations.map((loc) => (_jsx("button", { onClick: () => updateField('location', loc), className: `px-4 h-[32px] rounded-lg border transition-colors ${fieldValues.location === loc
                                                    ? 'border-blue-500 bg-blue-50 text-blue-600'
                                                    : 'border-gray-300 hover:border-gray-400'}`, children: loc }, loc))) })] })), currentConfig.hasGender && (_jsxs("div", { className: "space-y-2", children: [_jsx("label", { className: "text-sm font-medium", children: "\u6027\u522B" }), _jsx("div", { className: "flex gap-2", children: COMMON_OPTIONS.genders.map((gender) => (_jsx("button", { onClick: () => updateField('gender', gender), className: `px-4 h-[32px] rounded-lg border transition-colors ${fieldValues.gender === gender
                                                    ? 'border-blue-500 bg-blue-50 text-blue-600'
                                                    : 'border-gray-300 hover:border-gray-400'}`, children: gender }, gender))) })] })), currentConfig.hasWordCount && (_jsxs("div", { className: "space-y-2", children: [_jsx("label", { className: "text-sm font-medium", children: "\u5B57\u6570" }), _jsx("div", { className: "flex gap-2", children: COMMON_OPTIONS.wordCounts.map((count) => (_jsx("button", { onClick: () => updateField('wordCount', count), className: `px-4 h-[32px] rounded-lg border transition-colors ${fieldValues.wordCount === count
                                                    ? 'border-blue-500 bg-blue-50 text-blue-600'
                                                    : 'border-gray-300 hover:border-gray-400'}`, children: count }, count))) })] })), currentConfig.hasSurname && (_jsxs("div", { className: "space-y-2", children: [_jsxs("div", { className: "flex items-center justify-between", children: [_jsx("label", { className: "text-sm font-medium", children: "\u59D3\u6C0F" }), _jsx("div", { className: "flex gap-2 text-xs", children: fieldValues.location === '中国' ? (_jsxs(_Fragment, { children: [_jsx("button", { onClick: () => handleRandomSurname('single'), className: "text-blue-600 hover:underline", children: "\u5355\u59D3" }), _jsx("button", { onClick: () => handleRandomSurname('double'), className: "text-blue-600 hover:underline", children: "\u590D\u59D3" })] })) : (_jsx("button", { onClick: () => handleRandomSurname('single'), className: "text-blue-600 hover:underline", children: "\u968F\u673A\u59D3\u6C0F" })) })] }), _jsx("input", { type: "text", placeholder: fieldValues.location === '中国' ? '选填，仅支持汉字' : '选填', value: fieldValues.surname, onChange: (e) => updateField('surname', e.target.value), maxLength: 20, className: "w-full h-[32px] px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary" }), _jsxs("p", { className: "text-xs text-gray-500", children: [fieldValues.surname.length, " / ", fieldValues.location === '中国' ? '8' : '20'] })] })), currentConfig.suffixField && (_jsxs("div", { className: "space-y-2", children: [_jsxs("div", { className: "flex items-center justify-between", children: [_jsx("label", { className: "text-sm font-medium", children: currentConfig.suffixField.label }), _jsx("button", { onClick: handleRandomSuffix, className: "text-xs text-blue-600 hover:underline", children: "\u968F\u673A" })] }), _jsx("input", { type: "text", placeholder: currentConfig.suffixField.placeholder, value: fieldValues.suffix, onChange: (e) => updateField('suffix', e.target.value), maxLength: currentConfig.suffixField.maxLength, className: "w-full h-[32px] px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary" }), _jsxs("p", { className: "text-xs text-gray-500", children: [fieldValues.suffix.length, " / ", currentConfig.suffixField.maxLength] })] })), _jsxs("div", { className: "space-y-2", children: [_jsx("label", { className: "text-sm font-medium", children: "\u53D6\u540D\u7075\u611F" }), _jsx("textarea", { placeholder: "\u9009\u586B\uFF0C\u53EF\u8F93\u5165\u4E00\u6BB5\u5177\u4F53\u8981\u6C42\uFF0C\u5C06\u4E3A\u4F60\u53D6\u540D\u7075\u611F\u5BF9\u5E94\u5206\u7C7B\u4E0B\u7684\u540D\u5B57", value: requirement, onChange: (e) => setRequirement(e.target.value), maxLength: 150, rows: 3, className: "w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:border-blue-500 resize-none" }), _jsx("p", { className: "text-xs text-gray-500", children: "\u8F93\u5165\u5185\u5BB9\u4EC5\u7528\u4E8E\u5373\u65F6\u54CD\u5E94\uFF0C\u65E0\u5728\u4F55AI\u8BAD\u7EC3\uFF0C\u8BF7\u5B88\u5999\u9F84\u4F7F\u7528\u534F\u8BAE" }), _jsxs("p", { className: "text-xs text-gray-500", children: [requirement.length, " / 150"] })] }), _jsxs(Button, { onClick: handleGenerateName, disabled: isGenerating, className: "w-full h-[32px] gap-2", children: [_jsx(RefreshCw, { className: `h-4 w-4 ${isGenerating ? 'animate-spin' : ''}` }), isGenerating ? '生成中...' : '随机取名'] })] }), _jsx("div", { className: "w-[280px] flex-none flex flex-col overflow-hidden", children: _jsx("div", { className: "flex-1 overflow-y-auto px-4 py-2", children: _jsx("div", { className: "flex flex-wrap gap-x-6 gap-y-3", children: generatedNames.map((name, index) => (_jsx("span", { onClick: () => onSelectName(name), className: "cursor-pointer hover:text-blue-600 transition-colors whitespace-nowrap text-[15px] leading-relaxed", children: name }, index))) }) }) })] })] }) }));
}
