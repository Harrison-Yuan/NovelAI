import { useState, useEffect } from "react";
import { Menu } from "@headlessui/react";
import { twMerge } from "tailwind-merge";
import { clsx } from "clsx";
import axios from "axios";

// 工具函数合并tailwind类
const cn = (...inputs: (string | undefined | null | false)[]) => {
  return twMerge(clsx(inputs));
};

// 作品类型定义
interface Work {
  id: number;
  title: string;
  type: string;
  style: string;
  concept: string;
  content?: string;
  created_at: string;
  updated_at: string;
  // 添加UI需要的字段，从后端数据映射
  cover?: string;
  wordCount?: number;
  chapterCount?: number;
  description?: string;
  status?: string;
  lastUpdated?: string;
}

// 状态标签颜色
const statusColors: Record<string, string> = {
  进行中: "bg-blue-900 text-blue-300",
  已完成: "bg-green-900 text-green-300",
  构思中: "bg-purple-900 text-purple-300",
  已发布: "bg-yellow-900 text-yellow-300",
  已归档: "bg-gray-800 text-gray-400",
};

// 默认封面图片
const DEFAULT_COVER = "https://images.unsplash.com/photo-1518791841217-8f162f1e1131?ixlib=rb-1.2.1&auto=format&fit=crop&w=800&q=60";

export default function WorksPage() {
  const [searchQuery, setSearchQuery] = useState("");
  const [works, setWorks] = useState<Work[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // 在组件挂载时从API获取作品列表
  useEffect(() => {
    const fetchWorks = async () => {
      setLoading(true);
      try {
        // 获取访问令牌
        const token = localStorage.getItem('token');
        if (!token) {
          throw new Error('未登录，请先登录');
        }

        // 调用API获取作品列表
        const response = await axios.get(`${import.meta.env.VITE_API_BASE_URL}/api/works`, {
          headers: {
            Authorization: `Bearer ${token}`
          }
        });

        if (response.data.success) {
          // 处理作品数据，添加UI所需的字段
          const fetchedWorks = response.data.data.items.map((work: any) => ({
            ...work,
            cover: DEFAULT_COVER, // 使用默认封面或随机生成
            description: work.concept || '暂无描述',
            wordCount: work.content ? work.content.length : 0,
            chapterCount: Math.floor(Math.random() * 20) + 1, // 示例数据
            status: getWorkStatus(work),
            lastUpdated: new Date(work.updated_at).toLocaleDateString()
          }));
          setWorks(fetchedWorks);
        } else {
          throw new Error(response.data.message || '获取作品列表失败');
        }
      } catch (err: any) {
        console.error('获取作品列表出错:', err);
        setError(err.message || '获取作品列表失败');
      } finally {
        setLoading(false);
      }
    };

    fetchWorks();
  }, []);

  // 根据后端数据推断作品状态
  const getWorkStatus = (work: Work): string => {
    if (!work.concept) return '构思中';
    if (work.content && work.content.length > 10000) return '已完成';
    return '进行中';
  };

  // 创建新作品
  const handleCreateWork = async () => {
    try {
      const token = localStorage.getItem('token');
      if (!token) {
        throw new Error('未登录，请先登录');
      }

      const response = await axios.post(
        `${import.meta.env.VITE_API_BASE_URL}/api/works`,
        {
          title: "新作品 " + new Date().toLocaleString(),
          genre: "小说",
          description: "新的创作开始了..."
        },
        {
          headers: {
            Authorization: `Bearer ${token}`,
            'Content-Type': 'application/json'
          }
        }
      );

      if (response.data.success) {
        // 添加新创建的作品到列表
        const newWork = {
          ...response.data.data,
          cover: DEFAULT_COVER,
          description: response.data.data.concept || '暂无描述',
          wordCount: 0,
          chapterCount: 0,
          status: '构思中',
          lastUpdated: new Date().toLocaleDateString()
        };
        setWorks([newWork, ...works]);
      } else {
        throw new Error(response.data.message || '创建作品失败');
      }
    } catch (err: any) {
      console.error('创建作品出错:', err);
      alert(err.message || '创建作品失败');
    }
  };

  // 删除作品
  const handleDeleteWork = async (workId: number) => {
    if (!confirm('确定要删除这个作品吗？此操作不可恢复。')) {
      return;
    }

    try {
      const token = localStorage.getItem('token');
      if (!token) {
        throw new Error('未登录，请先登录');
      }

      const response = await axios.delete(
        `${import.meta.env.VITE_API_BASE_URL}/api/works/${workId}`,
        {
          headers: {
            Authorization: `Bearer ${token}`
          }
        }
      );

      if (response.data.success) {
        // 从列表中移除已删除的作品
        setWorks(works.filter(work => work.id !== workId));
      } else {
        throw new Error(response.data.message || '删除作品失败');
      }
    } catch (err: any) {
      console.error('删除作品出错:', err);
      alert(err.message || '删除作品失败');
    }
  };

  // 过滤作品
  const filteredWorks = works.filter(
    (work) =>
      work.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (work.description && work.description.toLowerCase().includes(searchQuery.toLowerCase()))
  );

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h1 className="text-2xl font-bold text-white">我的作品</h1>
        <button
          type="button"
          onClick={handleCreateWork}
          className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-md shadow focus:outline-none focus:ring-2 focus:ring-indigo-500"
        >
          创建新作品
        </button>
      </div>

      {/* 搜索栏 */}
      <div className="relative">
        <input
          type="text"
          placeholder="搜索作品..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          className="block w-full rounded-md bg-gray-800 border-gray-700 text-white shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm pl-10 py-2"
        />
        <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
          <svg
            className="h-5 w-5 text-gray-400"
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 20 20"
            fill="currentColor"
            aria-hidden="true"
          >
            <path
              fillRule="evenodd"
              d="M9 3.5a5.5 5.5 0 100 11 5.5 5.5 0 000-11zM2 9a7 7 0 1112.452 4.391l3.328 3.329a.75.75 0 11-1.06 1.06l-3.329-3.328A7 7 0 012 9z"
              clipRule="evenodd"
            />
          </svg>
        </div>
      </div>

      {/* 加载中 */}
      {loading && (
        <div className="text-center py-12">
          <div className="mx-auto h-16 w-16 text-gray-400 animate-spin">
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" d="M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0l3.181 3.183a8.25 8.25 0 0013.803-3.7M4.031 9.865a8.25 8.25 0 0113.803-3.7l3.181 3.182m0-4.991v4.99" />
            </svg>
          </div>
          <h3 className="mt-2 text-lg font-medium text-white">正在加载作品...</h3>
        </div>
      )}

      {/* 错误信息 */}
      {error && !loading && (
        <div className="text-center py-12">
          <div className="mx-auto h-16 w-16 text-red-400">
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
            </svg>
          </div>
          <h3 className="mt-2 text-lg font-medium text-white">加载出错</h3>
          <p className="mt-1 text-sm text-red-500">{error}</p>
        </div>
      )}

      {/* 作品网格 */}
      {!loading && !error && filteredWorks.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredWorks.map((work) => (
            <div
              key={work.id}
              className="bg-gray-800 rounded-lg overflow-hidden shadow-md hover:shadow-lg transition-shadow duration-300"
            >
              <div className="relative h-44">
                <img
                  src={work.cover}
                  alt={work.title}
                  className="w-full h-full object-cover"
                />
                <div className="absolute top-2 right-2">
                  <span
                    className={cn(
                      "inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium",
                      statusColors[work.status || '构思中'] || "bg-gray-800 text-gray-300"
                    )}
                  >
                    {work.status || '构思中'}
                  </span>
                </div>
              </div>

              <div className="p-4 space-y-3">
                <h3 className="text-lg font-semibold text-white truncate">
                  {work.title}
                </h3>
                <p className="text-gray-400 text-sm line-clamp-2">
                  {work.description}
                </p>

                <div className="flex justify-between text-xs text-gray-500">
                  <span>{work.wordCount?.toLocaleString() || 0} 字</span>
                  <span>{work.chapterCount || 0} 章节</span>
                  <span>更新: {work.lastUpdated || new Date(work.updated_at).toLocaleDateString()}</span>
                </div>

                <div className="flex justify-between items-center pt-2">
                  <button className="px-3 py-1 text-sm bg-indigo-600 hover:bg-indigo-700 text-white rounded">
                    继续创作
                  </button>

                  <Menu as="div" className="relative">
                    <Menu.Button className="p-1 rounded-full hover:bg-gray-700 focus:outline-none">
                      <svg
                        xmlns="http://www.w3.org/2000/svg"
                        className="h-5 w-5 text-gray-400"
                        viewBox="0 0 20 20"
                        fill="currentColor"
                      >
                        <path d="M10 6a2 2 0 110-4 2 2 0 010 4zM10 12a2 2 0 110-4 2 2 0 010 4zM10 18a2 2 0 110-4 2 2 0 010 4z" />
                      </svg>
                    </Menu.Button>
                    <Menu.Items className="absolute right-0 z-10 mt-2 w-40 origin-top-right rounded-md bg-gray-700 shadow-lg ring-1 ring-black ring-opacity-5 focus:outline-none">
                      <div className="py-1">
                        {[
                          {
                            name: "编辑信息",
                            action: () => console.log("编辑", work.id),
                          },
                          {
                            name: "导出作品",
                            action: () => console.log("导出", work.id),
                          },
                          {
                            name: "复制作品",
                            action: () => console.log("复制", work.id),
                          },
                          {
                            name: "删除作品",
                            action: () => handleDeleteWork(work.id),
                            danger: true,
                          },
                        ].map((item) => (
                          <Menu.Item key={item.name}>
                            {({ active }) => (
                              <button
                                onClick={item.action}
                                className={cn(
                                  active ? "bg-gray-600" : "",
                                  item.danger
                                    ? "text-red-400"
                                    : "text-gray-300",
                                  "block w-full text-left px-4 py-2 text-sm"
                                )}
                              >
                                {item.name}
                              </button>
                            )}
                          </Menu.Item>
                        ))}
                      </div>
                    </Menu.Items>
                  </Menu>
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : !loading && !error ? (
        <div className="text-center py-12">
          <div className="mx-auto h-16 w-16 text-gray-400">
            <svg
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
              strokeWidth={1.5}
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M12 6.042A8.967 8.967 0 006 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 016 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 016-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0018 18a8.967 8.967 0 00-6 2.292m0-14.25v14.25"
              />
            </svg>
          </div>
          <h3 className="mt-2 text-lg font-medium text-white">没有找到作品</h3>
          <p className="mt-1 text-sm text-gray-500">
            开始创作你的第一部作品吧！
          </p>
          <div className="mt-6">
            <button
              type="button"
              onClick={handleCreateWork}
              className="inline-flex items-center px-4 py-2 border border-transparent shadow-sm text-sm font-medium rounded-md text-white bg-indigo-600 hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500"
            >
              <svg
                className="-ml-1 mr-2 h-5 w-5"
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 20 20"
                fill="currentColor"
                aria-hidden="true"
              >
                <path
                  fillRule="evenodd"
                  d="M10 3a1 1 0 00-1 1v5H4a1 1 0 100 2h5v5a1 1 0 102 0v-5h5a1 1 0 100-2h-5V4a1 1 0 00-1-1z"
                  clipRule="evenodd"
                />
              </svg>
              创建新作品
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
