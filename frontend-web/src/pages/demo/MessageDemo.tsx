import React, { useState } from 'react';
import { message, MessageProvider } from '@/components/ui';

const MessageDemo: React.FC = () => {
  const [loadingKey, setLoadingKey] = useState<string | number | null>(null);

  const showSuccessMessage = () => {
    message.success('操作成功完成！', 2000);
  };

  const showErrorMessage = () => {
    message.error('操作失败，请重试', 3000);
  };

  const showInfoMessage = () => {
    message.info('这是一条信息提示');
  };

  const showWarningMessage = () => {
    message.warning('请注意此操作的风险');
  };

  const showLoadingMessage = () => {
    const key = Date.now();
    setLoadingKey(key);
    message.loading('正在处理中...', 0, () => {
      setLoadingKey(null);
    });

    // 3秒后自动关闭loading
    setTimeout(() => {
      message.destroy(key);
      message.success('处理完成！');
      setLoadingKey(null);
    }, 3000);
  };

  const showCustomMessage = () => {
    message.open({
      type: 'success',
      content: (
        <div>
          <strong>自定义消息</strong>
          <br />
          <span className="text-sm">支持React节点作为内容</span>
        </div>
      ),
      duration: 4000,
      className: 'custom-message',
      onClose: () => {
  
      }
    });
  };

  const showSequentialMessages = () => {
    message.info('第一条消息');
    setTimeout(() => message.warning('第二条消息'), 500);
    setTimeout(() => message.success('第三条消息'), 1000);
  };

  const destroyAllMessages = () => {
    message.destroy();
  };

  const configureGlobal = () => {
    message.config({
      duration: 5000,
      top: 100,
      maxCount: 5
    });
    message.info('已更新全局配置：持续5秒，顶部100px，最多5条');
  };

  return (
    <div className="min-h-screen bg-gray-50 p-8">
      <div className="max-w-4xl mx-auto">
        <div className="text-center mb-8">
          <h1 className="text-4xl font-bold text-gray-900 mb-4">
            📢 Message 组件演示
          </h1>
          <p className="text-lg text-gray-600">
            完全对标Ant Design的Message组件，支持所有API和功能
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {/* 基础消息类型 */}
          <div className="bg-white rounded-lg p-6 shadow-sm border border-gray-200">
            <h3 className="text-lg font-semibold text-gray-900 mb-4">基础消息类型</h3>
            <div className="space-y-3">
              <button
                onClick={showSuccessMessage}
                className="w-full bg-green-600 text-white px-4 py-2 rounded-lg hover:bg-green-700 transition-colors"
              >
                成功消息
              </button>
              <button
                onClick={showErrorMessage}
                className="w-full bg-red-600 text-white px-4 py-2 rounded-lg hover:bg-red-700 transition-colors"
              >
                错误消息
              </button>
              <button
                onClick={showInfoMessage}
                className="w-full bg-blue-600 text-white px-4 py-2 rounded-lg hover:bg-blue-700 transition-colors"
              >
                信息消息
              </button>
              <button
                onClick={showWarningMessage}
                className="w-full bg-yellow-600 text-white px-4 py-2 rounded-lg hover:bg-yellow-700 transition-colors"
              >
                警告消息
              </button>
            </div>
          </div>

          {/* 特殊功能 */}
          <div className="bg-white rounded-lg p-6 shadow-sm border border-gray-200">
            <h3 className="text-lg font-semibold text-gray-900 mb-4">特殊功能</h3>
            <div className="space-y-3">
              <button
                onClick={showLoadingMessage}
                disabled={loadingKey !== null}
                className="w-full bg-purple-600 text-white px-4 py-2 rounded-lg hover:bg-purple-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {loadingKey ? '处理中...' : '加载消息'}
              </button>
              <button
                onClick={showCustomMessage}
                className="w-full bg-indigo-600 text-white px-4 py-2 rounded-lg hover:bg-indigo-700 transition-colors"
              >
                自定义消息
              </button>
              <button
                onClick={showSequentialMessages}
                className="w-full bg-pink-600 text-white px-4 py-2 rounded-lg hover:bg-pink-700 transition-colors"
              >
                连续消息
              </button>
            </div>
          </div>

          {/* 控制功能 */}
          <div className="bg-white rounded-lg p-6 shadow-sm border border-gray-200">
            <h3 className="text-lg font-semibold text-gray-900 mb-4">控制功能</h3>
            <div className="space-y-3">
              <button
                onClick={destroyAllMessages}
                className="w-full bg-gray-600 text-white px-4 py-2 rounded-lg hover:bg-gray-700 transition-colors"
              >
                清除所有消息
              </button>
              <button
                onClick={configureGlobal}
                className="w-full bg-teal-600 text-white px-4 py-2 rounded-lg hover:bg-teal-700 transition-colors"
              >
                更新全局配置
              </button>
            </div>
          </div>
        </div>

        {/* API使用示例 */}
        <div className="mt-8 bg-white rounded-lg p-6 shadow-sm border border-gray-200">
          <h3 className="text-lg font-semibold text-gray-900 mb-4">📝 API使用示例</h3>
          
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <h4 className="font-medium text-gray-900 mb-2">基础用法</h4>
              <pre className="bg-gray-50 p-3 rounded-md text-sm overflow-x-auto">
{`// 导入
import { message } from '@/components/ui';

// 基础用法
message.success('成功');
message.error('失败');
message.info('信息');
message.warning('警告');
message.loading('加载中...');`}
              </pre>
            </div>

            <div>
              <h4 className="font-medium text-gray-900 mb-2">高级用法</h4>
              <pre className="bg-gray-50 p-3 rounded-md text-sm overflow-x-auto">
{`// 自定义时长和回调
message.success('成功', 2000, () => {
  
});

// 自定义配置
message.open({
  type: 'info',
  content: '自定义内容',
  duration: 4000,
  key: 'my-message',
  onClose: () => {}
});`}
              </pre>
            </div>

            <div>
              <h4 className="font-medium text-gray-900 mb-2">全局配置</h4>
              <pre className="bg-gray-50 p-3 rounded-md text-sm overflow-x-auto">
{`// 配置默认参数
message.config({
  duration: 3000,
  top: 24,
  maxCount: 10
});`}
              </pre>
            </div>

            <div>
              <h4 className="font-medium text-gray-900 mb-2">销毁消息</h4>
              <pre className="bg-gray-50 p-3 rounded-md text-sm overflow-x-auto">
{`// 销毁指定消息
message.destroy('my-key');

// 销毁所有消息
message.destroy();`}
              </pre>
            </div>
          </div>
        </div>

        {/* 特性说明 */}
        <div className="mt-8 bg-blue-50 border border-blue-200 rounded-lg p-6">
          <h3 className="text-lg font-semibold text-blue-900 mb-3">
            ✨ 功能特性
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm text-blue-800">
            <div>
              <h4 className="font-medium mb-2">API兼容性</h4>
              <ul className="space-y-1">
                <li>• 完全对标Ant Design Message API</li>
                <li>• 支持所有消息类型和方法</li>
                <li>• 相同的调用方式和参数</li>
                <li>• TypeScript完整支持</li>
              </ul>
            </div>
            <div>
              <h4 className="font-medium mb-2">视觉体验</h4>
              <ul className="space-y-1">
                <li>• 平滑的进入和退出动画</li>
                <li>• 响应式设计和自适应布局</li>
                <li>• 支持手动关闭和自动消失</li>
                <li>• 多消息堆叠管理</li>
              </ul>
            </div>
          </div>
        </div>

        <div className="mt-6 text-center">
          <a
            href="/workspace/works/create/genre"
            className="inline-flex items-center text-blue-600 hover:text-blue-700 text-sm font-medium"
          >
            ← 返回作品创建流程查看实际应用
          </a>
        </div>
      </div>
    </div>
  );
};

export default MessageDemo;