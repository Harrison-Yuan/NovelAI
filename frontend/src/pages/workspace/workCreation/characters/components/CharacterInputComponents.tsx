import React, { useState } from 'react';
import { PlusIcon, XMarkIcon } from '@heroicons/react/24/outline';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { Select, SelectOption } from '@/components/ui/select';

// 基础属性接口
interface BaseInputProps {
  label: string;
  section: string;
  field: string;
  onUpdate: (section: string, data: any) => void;
  value?: any;
}

// 标签输入组件属性
interface TagInputProps extends BaseInputProps {
  suggestions?: string[];
  placeholder?: string;
  maxTags?: number;
  allowCustom?: boolean;
}

// 文本输入组件属性
interface TextInputProps extends BaseInputProps {
  placeholder?: string;
  multiline?: boolean;
  rows?: number;
  type?: 'text' | 'number' | 'email';
  min?: number;
  max?: number;
}

// 选择框组件属性
interface SelectInputProps extends BaseInputProps {
  options: { id: string; name: string }[];
  placeholder?: string;
}

// 复杂对象输入组件属性
interface ComplexObjectInputProps extends BaseInputProps {
  subFields: { key: string; label: string; placeholder?: string }[];
}

// 标签输入组件
export const TagInput: React.FC<TagInputProps> = ({
  label,
  section,
  field,
  onUpdate,
  value = [],
  suggestions = [],
  placeholder = "输入后按回车添加",
  maxTags,
  allowCustom = true
}) => {
  const [inputValue, setInputValue] = useState('');
  const currentArray = Array.isArray(value) ? value : [];

  const addArrayItem = (newValue: string) => {
    if (!newValue.trim()) return;
    
    if (maxTags && currentArray.length >= maxTags) {
      console.warn(`最多只能添加 ${maxTags} 个标签`);
      return;
    }
    
    if (!currentArray.includes(newValue.trim())) {
      onUpdate(section, {
        [field]: [...currentArray, newValue.trim()]
      });
    }
    setInputValue('');
  };

  const removeArrayItem = (index: number) => {
    onUpdate(section, {
      [field]: currentArray.filter((_, i) => i !== index)
    });
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      addArrayItem(inputValue);
    }
  };

  const handleSuggestionClick = (suggestion: string) => {
    addArrayItem(suggestion);
  };

  // 过滤出未使用的建议
  const availableSuggestions = suggestions.filter(s => !currentArray.includes(s)).slice(0, 8);

  return (
    <div className="mb-4">
      <label className="block text-sm font-medium text-gray-700 mb-2">
        {label}
        {maxTags && (
          <span className="text-xs text-gray-500 ml-2">
            ({currentArray.length}/{maxTags})
          </span>
        )}
      </label>
      
      {/* 已添加的标签 */}
      <div className="flex flex-wrap gap-2 mb-2">
        {currentArray.map((item: string, index: number) => (
          <span
            key={index}
            className="inline-flex items-center px-3 py-1 rounded-full text-xs bg-purple-100 text-purple-800"
          >
            {item}
            <button
              onClick={() => removeArrayItem(index)}
              className="ml-2 text-purple-600 hover:text-purple-800"
            >
              <XMarkIcon className="w-3 h-3" />
            </button>
          </span>
        ))}
      </div>

      {/* 输入框 */}
      {allowCustom && (!maxTags || currentArray.length < maxTags) && (
        <div className="flex space-x-2">
          <Input
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyPress={handleKeyPress}
            placeholder={placeholder}
            className="flex-1 px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500"
          />
          <button
            onClick={() => addArrayItem(inputValue)}
            className="px-3 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 transition-colors"
          >
            <PlusIcon className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* 建议标签 */}
      {availableSuggestions.length > 0 && (!maxTags || currentArray.length < maxTags) && (
        <div className="mt-2">
          <div className="text-xs text-gray-500 mb-1">建议选项：</div>
          <div className="flex flex-wrap gap-1">
            {availableSuggestions.map((suggestion, index) => (
              <button
                key={index}
                onClick={() => handleSuggestionClick(suggestion)}
                className="px-2 py-1 text-xs bg-gray-100 text-gray-700 rounded hover:bg-gray-200 transition-colors"
              >
                {suggestion}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

// 文本输入组件
export const TextInput: React.FC<TextInputProps> = ({
  label,
  section,
  field,
  onUpdate,
  value = '',
  placeholder = '',
  multiline = false,
  rows = 4,
  type = 'text',
  min = 0,
  max = 200
}) => {
  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    const newValue = type === 'number' ? parseInt(e.target.value) || 0 : e.target.value;
    onUpdate(section, { [field]: newValue });
  };

  return (
    <div className="mb-4">
      <label className="block text-sm font-medium text-gray-700 mb-2">
        {label}
      </label>
      {multiline ? (
        <Textarea
          value={value}
          onChange={handleChange}
          placeholder={placeholder}
          className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 resize-none"
          rows={rows}
        />
      ) : (
        <Input
          type={type}
          value={value}
          onChange={handleChange}
          placeholder={placeholder}
          className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500"
          min={type === 'number' ? min : undefined}
          max={type === 'number' ? max : undefined}
        />
      )}
    </div>
  );
};

// 选择框组件
export const SelectInput: React.FC<SelectInputProps> = ({
  label,
  section,
  field,
  onUpdate,
  value = '',
  options,
  placeholder = '请选择...'
}) => {
  const selectOptions: SelectOption[] = options.map(option => ({
    label: option.name,
    value: option.id
  }));

  const handleChange = (newValue: string | number) => {
    onUpdate(section, { [field]: newValue });
  };

  return (
    <div className="mb-4">
      <label className="block text-sm font-medium text-gray-700 mb-2">
        {label}
      </label>
      <Select
        value={value}
        onChange={handleChange}
        options={selectOptions}
        placeholder={placeholder}
        className="w-full"
      />
    </div>
  );
};

// 复杂对象输入组件
export const ComplexObjectInput: React.FC<ComplexObjectInputProps> = ({
  label,
  section,
  field,
  onUpdate,
  value = {},
  subFields
}) => {
  const currentValue = typeof value === 'object' ? value : {};

  const handleSubFieldChange = (subKey: string, subValue: string) => {
    onUpdate(section, {
      [field]: { ...currentValue, [subKey]: subValue }
    });
  };

  return (
    <div className="mb-4">
      <label className="block text-sm font-medium text-gray-700 mb-2">
        {label}
      </label>
      <div className="space-y-3 pl-4 border-l-2 border-gray-200">
        {subFields.map(subField => (
          <div key={subField.key}>
            <label className="block text-xs font-medium text-gray-600 mb-1">
              {subField.label}
            </label>
            <Input
              type="text"
              value={currentValue[subField.key] || ''}
              onChange={(e) => handleSubFieldChange(subField.key, e.target.value)}
              placeholder={subField.placeholder || ''}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-sm"
            />
          </div>
        ))}
      </div>
    </div>
  );
};

// 输入组件配置类型
export interface InputConfig {
  type: 'tag' | 'text' | 'select' | 'complex' | 'array';
  label: string;
  field: string;
  // Tag 相关配置
  suggestions?: string[];
  maxTags?: number;
  allowCustom?: boolean;
  // Text 相关配置
  placeholder?: string;
  multiline?: boolean;
  rows?: number;
  inputType?: 'text' | 'number' | 'email';
  min?: number;
  max?: number;
  // Select 相关配置
  options?: { id: string; name: string }[];
  defaultValue?: string;
  // Complex 相关配置
  subFields?: { key: string; label: string; placeholder?: string }[];
  // Array 相关配置
  maxItems?: number;
}

// 数组对象输入组件
export const ArrayObjectInput: React.FC<{
  label: string;
  section: string;
  field: string;
  onUpdate: (section: string, data: any) => void;
  value: any[];
  subFields: { key: string; label: string; placeholder?: string }[];
  maxItems?: number;
}> = ({
  label,
  section,
  field,
  onUpdate,
  value = [],
  subFields,
  maxItems = 5
}) => {
  const currentValue = Array.isArray(value) ? value : [];

  const handleAddItem = () => {
    if (currentValue.length >= maxItems) return;
    const newItem: any = {};
    subFields.forEach(subField => {
      newItem[subField.key] = '';
    });
    onUpdate(section, {
      [field]: [...currentValue, newItem]
    });
  };

  const handleRemoveItem = (index: number) => {
    const newValue = currentValue.filter((_, i) => i !== index);
    onUpdate(section, {
      [field]: newValue
    });
  };

  const handleItemChange = (index: number, subKey: string, subValue: string) => {
    const newValue = [...currentValue];
    newValue[index] = { ...newValue[index], [subKey]: subValue };
    onUpdate(section, {
      [field]: newValue
    });
  };

  return (
    <div className="mb-4">
      <label className="block text-sm font-medium text-gray-700 mb-2">
        {label}
      </label>
      <div className="space-y-3">
        {currentValue.map((item, index) => (
          <div key={index} className="p-4 border border-gray-200 rounded-lg bg-gray-50">
            <div className="flex justify-between items-center mb-3">
              <span className="text-sm font-medium text-gray-600">项目 {index + 1}</span>
              <button
                type="button"
                onClick={() => handleRemoveItem(index)}
                className="text-red-500 hover:text-red-700 text-sm"
              >
                删除
              </button>
            </div>
            <div className="space-y-2">
              {subFields.map(subField => (
                <div key={subField.key}>
                  <label className="block text-xs font-medium text-gray-600 mb-1">
                    {subField.label}
                  </label>
                  <Input
                    type="text"
                    value={item[subField.key] || ''}
                    onChange={(e) => handleItemChange(index, subField.key, e.target.value)}
                    placeholder={subField.placeholder || ''}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 text-sm"
                  />
                </div>
              ))}
            </div>
          </div>
        ))}
        {currentValue.length < maxItems && (
          <button
            type="button"
            onClick={handleAddItem}
            className="w-full p-3 border-2 border-dashed border-gray-300 rounded-lg text-gray-500 hover:border-purple-500 hover:text-purple-500 transition-colors"
          >
            + 添加{label}
          </button>
        )}
      </div>
    </div>
  );
};

// 统一输入组件
export const UnifiedInput: React.FC<{
  config: InputConfig;
  section: string;
  value: any;
  onUpdate: (section: string, data: any) => void;
}> = ({ config, section, value, onUpdate }) => {
  // 如果值为空且有默认值，使用默认值
  const effectiveValue = (value === '' || value === undefined || value === null) && config.defaultValue ? config.defaultValue : value;
  
  const baseProps = {
    label: config.label,
    section,
    field: config.field,
    onUpdate,
    value: effectiveValue
  };

  switch (config.type) {
    case 'tag':
      return (
        <TagInput
          {...baseProps}
          suggestions={config.suggestions}
          maxTags={config.maxTags}
          allowCustom={config.allowCustom}
          placeholder={config.placeholder}
        />
      );
    case 'text':
      return (
        <TextInput
          {...baseProps}
          placeholder={config.placeholder}
          multiline={config.multiline}
          rows={config.rows}
          type={config.inputType}
          min={config.min}
          max={config.max}
        />
      );
    case 'select':
      return (
        <SelectInput
          {...baseProps}
          options={config.options || []}
          placeholder={config.placeholder}
        />
      );
    case 'complex':
      return (
        <ComplexObjectInput
          {...baseProps}
          subFields={config.subFields || []}
        />
      );
    case 'array':
      return (
        <ArrayObjectInput
          {...baseProps}
          subFields={config.subFields || []}
          maxItems={config.maxItems}
        />
      );
    default:
      return null;
  }
};