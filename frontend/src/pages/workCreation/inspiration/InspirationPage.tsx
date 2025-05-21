import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import WorkStepNavigation from '../components/WorkStepNavigation';

// 组件导入将在实际实现时添加
// import InspirationForm from './components/InspirationForm';
// import AIPromptGenerator from './components/AIPromptGenerator';

interface InspirationData {
  concept: string;
  keywords: string[];
  reference: string;
}

const InspirationPage: React.FC = () => {
  const navigate = useNavigate();
  const [inspirationData, setInspirationData] = useState<InspirationData>({
    concept: '',
    keywords: [],
    reference: ''
  });

  const handleSaveAndContinue = () => {
    // 保存数据到全局状态
    // 这里将来会使用Jotai或其他状态管理工具
    console.log('保存灵感配置数据:', inspirationData);
    
    // 导航到下一步
    navigate('/workspace/works/create/genre');
  };

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-indigo-600 mb-6">配置作品灵感</h1>
      
      {/* 步骤导航 */}
      <WorkStepNavigation currentStep="inspiration" />
      
      <div className="bg-gray-800 rounded-lg p-4 mb-6">
        <p className="text-gray-300">
          在这一步中，你可以设定你的创作灵感、关键词和参考资料，帮助你更好地构思作品。
        </p>
      </div>
      
      <div className="space-y-6">
        {/* 灵感概念输入 */}
        <div>
          <label htmlFor="concept" className="block text-sm font-medium text-gray-300 mb-2">
            创作概念
          </label>
          <textarea
            id="concept"
            rows={4}
            className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500"
            placeholder="描述你的创作概念..."
            value={inspirationData.concept}
            onChange={(e) => setInspirationData({...inspirationData, concept: e.target.value})}
          ></textarea>
        </div>
        
        {/* 关键词输入 */}
        <div>
          <label htmlFor="keywords" className="block text-sm font-medium text-gray-300 mb-2">
            关键词（用逗号分隔）
          </label>
          <input
            type="text"
            id="keywords"
            className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500"
            placeholder="奇幻, 冒险, 成长..."
            value={inspirationData.keywords.join(', ')}
            onChange={(e) => setInspirationData({
              ...inspirationData, 
              keywords: e.target.value.split(',').map(k => k.trim()).filter(k => k)
            })}
          />
        </div>
        
       
        
        {/* AI辅助功能按钮 */}
        <div className="bg-gray-700 rounded-lg p-4">
          <h3 className="text-lg font-medium text-white mb-2">AI灵感助手</h3>
          <p className="text-gray-300 mb-3">使用AI帮助你生成创作灵感和关键词</p>
          <button
            type="button"
            className="px-4 py-2 bg-purple-600 hover:bg-purple-700 rounded-md text-white transition-colors"
          >
            生成灵感建议
          </button>
        </div>
      </div>
      
      {/* 导航按钮 */}
      <div className="mt-8 flex justify-between">
        <button
          type="button"
          className="px-4 py-2 bg-gray-600 hover:bg-gray-700 rounded-md text-white transition-colors"
          onClick={() => navigate('/workspace/works')}
        >
          返回
        </button>
        <button
          type="button"
          className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 rounded-md text-white transition-colors"
          onClick={handleSaveAndContinue}
        >
          保存并继续
        </button>
      </div>
    </div>
  );
};

export default InspirationPage; 