import React, { useState, useEffect } from 'react';
import { Modal, Button as AntButton, Input as AntInput, message, Form, InputNumber } from 'antd';
import { getPromptTemplateByCallType, updatePromptTemplate } from '@/api/deepseek';

const { TextArea } = AntInput;

interface PromptTemplate {
  call_type: string;
  name: string;
  description?: string;
  system_prompt: string;
  user_prompt_template: string;
  max_tokens: number;
  temperature: number;
  is_active: boolean;
}

interface PromptTemplateEditorProps {
  isOpen: boolean;
  onClose: () => void;
  callType: string;
  title: string;
  preloadedTemplate?: PromptTemplate | null;
}

const PromptTemplateEditor: React.FC<PromptTemplateEditorProps> = ({
  isOpen,
  onClose,
  callType,
  title,
  preloadedTemplate
}) => {
  const [template, setTemplate] = useState<PromptTemplate | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formData, setFormData] = useState({
    system_prompt: '',
    user_prompt_template: '',
    max_tokens: 2048,
    temperature: 0.7
  });

  // 加载提示词模板（仅在没有预加载数据时使用）
  const loadTemplate = async () => {
    if (!callType) return;
    
    setLoading(true);
    try {
      const templateData = await getPromptTemplateByCallType(callType);
      if (templateData) {
        setTemplate(templateData);
        setFormData({
          system_prompt: templateData.system_prompt,
          user_prompt_template: templateData.user_prompt_template,
          max_tokens: templateData.max_tokens,
          temperature: templateData.temperature
        });
      }
    } catch (error) {
      console.error('加载提示词模板失败:', error);
      message.error('加载提示词模板失败');
    } finally {
      setLoading(false);
    }
  };

  // 保存提示词模板
  const saveTemplate = async () => {
    if (!template) return;
    
    setSaving(true);
    try {
      const response = await updatePromptTemplate(callType, {
        system_prompt: formData.system_prompt,
        user_prompt_template: formData.user_prompt_template,
        max_tokens: formData.max_tokens,
        temperature: formData.temperature
      });
      
      if (response.success) {
        message.success('提示词模板更新成功');
        // 重新加载模板数据以确保显示最新内容
        await loadTemplate();
        onClose();
      } else {
        throw new Error(response.message || '更新失败');
      }
    } catch (error: any) {
      console.error('保存提示词模板失败:', error);
      message.error(error.message || '保存提示词模板失败');
    } finally {
      setSaving(false);
    }
  };

  // 当弹窗打开时加载模板
  useEffect(() => {
    if (isOpen && callType) {
      // 如果有预加载数据，直接使用，不调用loadTemplate
      if (preloadedTemplate) {
        setTemplate(preloadedTemplate);
        setFormData({
          system_prompt: preloadedTemplate.system_prompt,
          user_prompt_template: preloadedTemplate.user_prompt_template,
          max_tokens: preloadedTemplate.max_tokens,
          temperature: preloadedTemplate.temperature
        });
      } else {
        // 只有在没有预加载数据时才调用loadTemplate
        loadTemplate();
      }
    }
  }, [isOpen, callType, preloadedTemplate]);

  // 处理表单字段变化
  const handleFieldChange = (field: string, value: string | number) => {
    setFormData(prev => ({
      ...prev,
      [field]: value
    }));
  };



  return (
    <Modal
      title={`编辑${title}提示词模板`}
      open={isOpen}
      onCancel={onClose}
      width={800}
      footer={[
        <AntButton key="cancel" onClick={onClose} disabled={saving}>
          取消
        </AntButton>,
        <AntButton
          key="save"
          type="primary"
          loading={saving}
          onClick={saveTemplate}
          disabled={!template}
        >
          保存
        </AntButton>,
      ]}
    >
      {loading ? (
        <div className="flex items-center justify-center py-8">
          <div className="animate-spin w-6 h-6 border-2 border-blue-500 border-t-transparent rounded-full"></div>
          <span className="ml-2 text-gray-600">加载中...</span>
        </div>
      ) : template ? (
        <Form 
          layout="vertical" 
          className="space-y-4"
          onFinish={() => {
            // 阻止默认表单提交，使用自定义保存逻辑
            saveTemplate();
          }}
        >
          {/* 模板基本信息 */}
          <div className="bg-gray-50 p-4 rounded-lg mb-4">
            <h3 className="font-medium text-gray-900 mb-2">{template.name}</h3>
            {template.description && (
              <p className="text-sm text-gray-600">{template.description}</p>
            )}
          </div>

          {/* 系统提示词 */}
          <Form.Item label="系统提示词">
            <TextArea
              value={formData.system_prompt}
              onChange={(e) => handleFieldChange('system_prompt', e.target.value)}
              rows={6}
              placeholder="输入系统提示词..."
            />
          </Form.Item>

          {/* 用户提示词模板 */}
          <Form.Item 
            label="用户提示词模板"
            help="可用占位符：{user_input}, {context_data}"
          >
            <TextArea
              value={formData.user_prompt_template}
              onChange={(e) => handleFieldChange('user_prompt_template', e.target.value)}
              rows={8}
              placeholder="输入用户提示词模板，可使用 {user_input} 等占位符..."
            />
          </Form.Item>

          {/* 参数设置 */}
          <div className="grid grid-cols-2 gap-4">
            <Form.Item label="最大Token数">
              <InputNumber
                value={formData.max_tokens}
                onChange={(value) => handleFieldChange('max_tokens', value || 2048)}
                min={1}
                max={8192}
                style={{ width: '100%' }}
              />
            </Form.Item>
            <Form.Item label="温度参数">
              <InputNumber
                value={formData.temperature}
                onChange={(value) => handleFieldChange('temperature', value || 0.7)}
                min={0}
                max={2}
                step={0.1}
                style={{ width: '100%' }}
              />
            </Form.Item>
          </div>
        </Form>
      ) : (
        <div className="text-center py-8 text-gray-500">
          未找到对应的提示词模板
        </div>
      )}
    </Modal>
  );
};

export default PromptTemplateEditor;