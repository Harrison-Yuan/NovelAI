import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { WorkCreationMenu, WORK_CREATION_STEPS } from '@/components/common/WorkCreationMenu';

const WorkCreationMenuDemo: React.FC = () => {
  const navigate = useNavigate();
  const [currentStep, setCurrentStep] = useState('genre');
  
  // 处理步骤点击
  const handleStepClick = (stepId: string, path: string) => {
    console.log('点击步骤:', stepId, path);
    setCurrentStep(stepId);
    // 可以选择是否实际导航
    // navigate(path);
  };
  
  return (
    <div className="min-h-screen bg-gray-100 p-4">
      <div className="max-w-7xl mx-auto">
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-gray-900 mb-2">创建作品流程导航组件演示</h1>
          <p className="text-gray-600">
            这是一个类似左侧导航栏的菜单组件，用于展示创建作品的各个步骤。
          </p>
        </div>
        
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          {/* 左侧：导航菜单 */}
          <div className="lg:col-span-1">
            <WorkCreationMenu
              currentStep={currentStep}
              onStepClick={handleStepClick}
              showProgress={true}
            />
          </div>
          
          {/* 右侧：内容区域 */}
          <div className="lg:col-span-2">
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
              <h2 className="text-xl font-semibold text-gray-900 mb-4">
                当前步骤: {WORK_CREATION_STEPS.find(step => step.id === currentStep)?.title}
              </h2>
              
              <div className="space-y-4">
                <div className="p-4 bg-blue-50 rounded-lg border border-blue-200">
                  <h3 className="font-medium text-blue-900 mb-2">组件特性</h3>
                  <ul className="text-sm text-blue-800 space-y-1">
                    <li>• 类似左侧导航栏的垂直布局</li>
                    <li>• 清晰的步骤状态指示（待完成、进行中、已完成）</li>
                    <li>• 进度条显示整体进度</li>
                    <li>• 只允许点击当前及之前的步骤</li>
                    <li>• 响应式设计，适配移动端</li>
                    <li>• 悬停效果和过渡动画</li>
                  </ul>
                </div>
                
                <div className="p-4 bg-green-50 rounded-lg border border-green-200">
                  <h3 className="font-medium text-green-900 mb-2">当前步骤信息</h3>
                  <div className="text-sm text-green-800 space-y-2">
                    <p><strong>步骤ID:</strong> {currentStep}</p>
                    <p><strong>标题:</strong> {WORK_CREATION_STEPS.find(step => step.id === currentStep)?.title}</p>
                    <p><strong>描述:</strong> {WORK_CREATION_STEPS.find(step => step.id === currentStep)?.description}</p>
                    <p><strong>路径:</strong> {WORK_CREATION_STEPS.find(step => step.id === currentStep)?.path}</p>
                  </div>
                </div>
                
                <div className="p-4 bg-yellow-50 rounded-lg border border-yellow-200">
                  <h3 className="font-medium text-yellow-900 mb-2">使用方法</h3>
                  <div className="text-sm text-yellow-800 space-y-2">
                    <p>1. 导入组件: <code className="bg-yellow-100 px-1 rounded">import WorkCreationMenu from '@/components/common/WorkCreationMenu'</code></p>
                    <p>2. 使用组件: <code className="bg-yellow-100 px-1 rounded">&lt;WorkCreationMenu currentStep="genre" onStepClick={`{handleStepClick}`} /&gt;</code></p>
                    <p>3. 可选属性: steps, currentStep, onStepClick, className, showProgress</p>
                  </div>
                </div>
                
                <div className="flex space-x-4">
                  <button
                    onClick={() => {
                      const currentIndex = WORK_CREATION_STEPS.findIndex(step => step.id === currentStep);
                      if (currentIndex > 0) {
                        const prevStep = WORK_CREATION_STEPS[currentIndex - 1];
                        setCurrentStep(prevStep.id);
                      }
                    }}
                    className="px-4 py-2 bg-gray-500 text-white rounded-lg hover:bg-gray-600 transition-colors"
                    disabled={WORK_CREATION_STEPS.findIndex(step => step.id === currentStep) === 0}
                  >
                    上一步
                  </button>
                  
                  <button
                    onClick={() => {
                      const currentIndex = WORK_CREATION_STEPS.findIndex(step => step.id === currentStep);
                      if (currentIndex < WORK_CREATION_STEPS.length - 1) {
                        const nextStep = WORK_CREATION_STEPS[currentIndex + 1];
                        setCurrentStep(nextStep.id);
                      }
                    }}
                    className="px-4 py-2 bg-indigo-500 text-white rounded-lg hover:bg-indigo-600 transition-colors"
                    disabled={WORK_CREATION_STEPS.findIndex(step => step.id === currentStep) === WORK_CREATION_STEPS.length - 1}
                  >
                    下一步
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
        
        {/* 底部：不同尺寸的组件展示 */}
        <div className="mt-8 space-y-6">
          <h2 className="text-2xl font-bold text-gray-900">不同配置展示</h2>
          
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* 紧凑版本 */}
            <div>
              <h3 className="text-lg font-semibold text-gray-800 mb-3">紧凑版本（无进度条）</h3>
              <WorkCreationMenu
                currentStep={currentStep}
                onStepClick={handleStepClick}
                showProgress={false}
                className="max-w-sm"
              />
            </div>
            
            {/* 只读版本 */}
            <div>
              <h3 className="text-lg font-semibold text-gray-800 mb-3">只读版本（无点击事件）</h3>
              <WorkCreationMenu
                currentStep={currentStep}
                className="max-w-sm"
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default WorkCreationMenuDemo;