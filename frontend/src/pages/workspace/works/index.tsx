import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { fetchWorks, deleteWork } from '@/api/works';
import { getGenreDisplayName, getStyleDisplayName } from '@/utils/labelMapping';
import { AnimatedTag } from '@/components/common';
import { message } from '@/components/ui';

interface Work {
  id: string;
  work_name: string;
  novel_genre: string;
  writing_style: string;
  basic_info_extra: { [key: string]: any };
  user_id: number;
  created_at: string;
  updated_at: string;
  worldbuilding?: {
    id: number;
    work_id: string;
    environment_setting?: string;
    social_structure?: string;
    rule_system?: string;
    historical_background?: string;
    worldbuilding_extra: { [key: string]: any };
    created_at: string;
    updated_at: string;
  };
}

export default function WorksPage() {
  const [works, setWorks] = useState<Work[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [authError, setAuthError] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    const loadWorks = async () => {
      try {
        setLoading(true);
        
        // 检查token
        const token = localStorage.getItem('token');
        
        const response = await fetchWorks();
        
        if (response.success) {
          // 处理items格式或直接数组格式
          let worksData = response.data;
          if (worksData && worksData.items) {
            worksData = worksData.items;
          }
          
          setWorks(Array.isArray(worksData) ? worksData : []);
          setError(null);
          setAuthError(false);
          
        } else {
          console.error('API返回错误:', response.message);
          setError(response.message || '获取作品列表失败');
        }
      } catch (err: any) {
        console.error('获取作品列表错误:', err);
        
        // 打印详细错误信息以便调试
        if (err.code !== undefined) {
          console.error('错误代码:', err.code);
        }
        if (err.message) {
          console.error('错误消息:', err.message);
        }
        if (err.response) {
          console.error('错误响应:', err.response);
        }
        
        if (err.code === 401) {
          setAuthError(true);
          setError('登录已过期，请重新登录');
          localStorage.removeItem('token');
          setTimeout(() => {
            navigate('/auth/login', { state: { from: location.pathname } });
          }, 2000);
        } else if (err.code === 404) {
          setError('API路径不正确 (404)，请联系管理员');
        } else {
          setError(`获取作品列表失败: ${err.message || '未知错误'}`);
        }
      } finally {
        setLoading(false);
      }
    };

    // 检查token是否存在
    const token = localStorage.getItem('token');
    if (!token) {
      setAuthError(true);
      setError('您尚未登录或登录已过期');
      setLoading(false);
    } else {
      loadWorks();
    }
  }, [navigate]);

  const handleDeleteWork = async (id: string, e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    
    if (!window.confirm('确定要删除这个作品吗？此操作不可撤销。')) {
      return;
    }

    try {
      // 删除作品
      const response = await deleteWork(id);
      
      if (response.success) {
        // 删除成功，更新列表
        setWorks(works.filter(work => work.id !== id));
      } else {
        console.error(`删除作品失败:`, response);
        message.error(response.message || '删除作品失败');
      }
    } catch (err: any) {
      console.error('删除作品时发生错误:', err);
      
      // 详细记录错误信息
      if (err.code) console.error('错误代码:', err.code);
      if (err.message) console.error('错误消息:', err.message);
      if (err.originalResponse) console.error('原始响应:', err.originalResponse);
      
      if (err.code === 401) {
        message.error('登录已过期，请重新登录');
        navigate('/auth/login');
      } else if (err.code === 422) {
        // 处理验证错误
        message.error(`删除作品请求无效: ${err.message || '参数错误'}`);
        console.error('422错误详情:', err);
        
        // 尝试刷新页面重新加载数据
        window.location.reload();
      } else {
        message.error(`删除作品失败: ${err.message || '未知错误'}`);
      }
    }
  };

  const handleEditWork = (id: string, e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    // 跳转到创建流程页面并传递作品ID进行编辑
    navigate(`/workspace/works/create?workId=${id}`);
  };

  const handleLogin = (e: React.MouseEvent) => {
    e.preventDefault();
    navigate('/auth/login', { state: { from: location.pathname } });
  };

  return (
    <div className="container mx-auto py-8 px-4">
      <h1 className="text-2xl font-bold mb-6">我的作品</h1>
      
      {error && (
        <div className={`${authError ? 'bg-yellow-900' : 'bg-red-900'} text-white rounded-lg p-4 mb-6`}>
          <p>{error}</p>
          {authError && (
            <button 
              onClick={handleLogin}
              className="mt-2 bg-yellow-700 hover:bg-yellow-600 text-white px-4 py-2 rounded"
            >
              立即登录
            </button>
          )}
        </div>
      )}
      
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {/* 创建作品卡片 - 始终作为第一项 */}
        <Link 
          to="/workspace/works/create"
          className="bg-gray-800 rounded-lg overflow-hidden shadow-lg hover:shadow-xl transition-all duration-300 border-2 border-dashed border-indigo-500 hover:border-indigo-400 group"
        >
          <div className="h-40 bg-gradient-to-r from-indigo-800 to-indigo-900 flex items-center justify-center">
            <div className="text-center">
              <div className="w-16 h-16 mx-auto mb-2 rounded-full bg-indigo-600 flex items-center justify-center group-hover:bg-indigo-500 transition-colors">
                <svg xmlns="http://www.w3.org/2000/svg" className="h-8 w-8 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 6v6m0 0v6m0-6h6m-6 0H6" />
                </svg>
              </div>
              <span className="text-white text-xl font-bold">创建新作品</span>
            </div>
          </div>
          <div className="p-4">
            <p className="text-gray-400 text-sm">
              开始一个全新的创作，设定故事背景、角色和情节...
            </p>
          </div>
        </Link>

        {/* 作品列表 */}
        {loading ? (
          <div className="col-span-full flex justify-center items-center py-12">
            <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-indigo-500"></div>
          </div>
        ) : !authError && works.length > 0 ? (
          works.map((work) => (
            <div 
              key={work.id} 
              className="bg-gray-800 rounded-lg overflow-hidden shadow-lg hover:shadow-xl transition-shadow duration-300 cursor-pointer"
              onClick={() => navigate(`/workspace/works/create?workId=${work.id}`)}
            >
              <div className="h-40 bg-gradient-to-r from-purple-500 to-indigo-600 flex items-center justify-center relative">
                <span className="text-white text-xl font-bold text-center px-4">{work.work_name}</span>
                <div className="absolute top-2 right-2">
                  <span className="bg-white/20 backdrop-blur-sm text-white text-xs px-2 py-1 rounded-full">
                    {getGenreDisplayName(work.novel_genre)}
                  </span>
                </div>
              </div>
              <div className="p-4">
                <h3 className="text-lg font-semibold mb-2 text-white">{work.work_name}</h3>
                
                {/* 标签区域 */}
                <div className="flex flex-wrap gap-2 mb-3">
                  <AnimatedTag variant="genre">
                    📚 {getGenreDisplayName(work.novel_genre)}
                  </AnimatedTag>
                  <AnimatedTag variant="style">
                    ✍️ {getStyleDisplayName(work.writing_style)}
                  </AnimatedTag>
                </div>

                {/* 世界观信息 */}
                {work.worldbuilding && (
                  <div className="mb-3">
                    <p className="text-gray-400 text-xs mb-1">世界观设定:</p>
                    <div className="text-gray-300 text-sm">
                      {work.worldbuilding.environment_setting && (
                        <div className="truncate">🌍 {work.worldbuilding.environment_setting}</div>
                      )}
                      {work.worldbuilding.social_structure && (
                        <div className="truncate">🏛️ {work.worldbuilding.social_structure}</div>
                      )}
                    </div>
                  </div>
                )}

                {/* 底部信息和操作 */}
                <div className="flex justify-between items-center">
                  <div className="text-xs text-gray-500">
                    <div>创建: {new Date(work.created_at).toLocaleDateString()}</div>
                    <div>更新: {new Date(work.updated_at).toLocaleDateString()}</div>
                  </div>
                  <div className="flex space-x-2">
                    <button 
                      className="bg-red-600 hover:bg-red-700 text-white px-3 py-1 rounded text-sm transition-colors"
                      onClick={(e) => handleDeleteWork(work.id, e)}
                    >
                      删除
                    </button>
                    <button 
                      className="bg-indigo-600 hover:bg-indigo-700 text-white px-3 py-1 rounded text-sm transition-colors"
                      onClick={(e) => handleEditWork(work.id, e)}
                    >
                      编辑
                    </button>
                  </div>
                </div>
              </div>
            </div>
          ))
        ) : !authError ? (
          <div className="col-span-full bg-gray-800 rounded-lg p-6">
            <p className="text-gray-300 text-center">
              您还没有创建任何作品，点击左侧"创建新作品"开始您的创作之旅！
            </p>
          </div>
        ) : null}
      </div>
    </div>
  );
} 