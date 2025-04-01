import { useState } from "react";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";
import { Tab } from "@headlessui/react";

// 工具函数合并tailwind类
const cn = (...inputs: (string | undefined | null | false)[]) => {
  return twMerge(clsx(inputs));
};

// 示例世界观分类和数据
const worldCategories = [
  { id: "all", name: "全部" },
  { id: "geography", name: "地理环境" },
  { id: "culture", name: "文化历史" },
  { id: "politics", name: "政治体系" },
  { id: "magic", name: "魔法科技" },
  { id: "races", name: "种族生物" },
];

const worldItems = [
  {
    id: 1,
    title: "遗忘之城",
    category: "geography",
    content:
      "一座由高墙环绕的未来城市，内部按照社会功能分为五个区域。中央区是记忆管理局所在地，负责定期进行全民记忆清除。城市建筑多为高耸的金属结构，采用极简设计，几乎没有个性化装饰。",
    work: "永恒的记忆",
    createdDate: "2023-10-12",
    tags: ["城市", "未来", "极权"],
  },
  {
    id: 2,
    title: "记忆清除制度",
    category: "politics",
    content:
      "城市统治者建立的社会控制体系，每月对所有公民进行一次记忆筛选和部分清除。表面上是为了'减轻心理负担'和'维持社会和谐'，实际是消除集体记忆中的历史真相和反抗意识。",
    work: "永恒的记忆",
    createdDate: "2023-10-15",
    tags: ["制度", "控制", "记忆"],
  },
  {
    id: 3,
    title: "星辰帝国",
    category: "politics",
    content:
      "横跨三个恒星系的人类政体，拥有高度发达的星际航行技术。帝国采用中央集权与各星球自治相结合的治理模式，帝国议会负责协调星系间关系。科研与探索是帝国的核心价值观。",
    work: "星辰之海",
    createdDate: "2023-09-22",
    tags: ["帝国", "政治", "星际"],
  },
  {
    id: 4,
    title: "古代能量科技",
    category: "magic",
    content:
      "被探索队发现的外星文明遗留技术，能够直接将恒星能量转化为可控引力场，从而实现空间弯曲和超光速航行。这种技术没有明显的机械结构，而是通过特殊材料的原子排列实现能量转换。",
    work: "星辰之海",
    createdDate: "2023-09-30",
    tags: ["科技", "外星", "能量"],
  },
  {
    id: 5,
    title: "遗迹守护者",
    category: "races",
    content:
      "一种半机械半有机的实体，被编程保护外星文明的遗迹和技术。它们似乎没有独立意识，但能够分析入侵者意图并作出相应反应。形态可以根据需要在固态和类液态之间转换。",
    work: "星辰之海",
    createdDate: "2023-10-05",
    tags: ["生物", "守护者", "机械"],
  },
];

export default function WorldbuildingPage() {
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState("all");

  // 过滤世界观元素
  const filteredItems = worldItems.filter((item) => {
    const matchesCategory =
      selectedCategory === "all" || item.category === selectedCategory;
    const matchesSearch =
      item.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      item.content.toLowerCase().includes(searchQuery.toLowerCase()) ||
      item.tags.some((tag) =>
        tag.toLowerCase().includes(searchQuery.toLowerCase())
      );

    return matchesCategory && matchesSearch;
  });

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h1 className="text-2xl font-bold text-white">世界观构建</h1>
        <button
          type="button"
          className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-md shadow focus:outline-none focus:ring-2 focus:ring-indigo-500"
        >
          创建世界元素
        </button>
      </div>

      {/* 搜索栏 */}
      <div className="relative">
        <input
          type="text"
          placeholder="搜索世界观元素..."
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

      {/* 分类标签 */}
      <div className="border-b border-gray-700">
        <Tab.Group
          onChange={(index) => setSelectedCategory(worldCategories[index].id)}
        >
          <Tab.List className="flex space-x-4 overflow-x-auto pb-2">
            {worldCategories.map((category) => (
              <Tab
                key={category.id}
                className={({ selected }) =>
                  cn(
                    "px-3 py-1.5 text-sm font-medium rounded-md whitespace-nowrap focus:outline-none",
                    selected
                      ? "bg-indigo-600 text-white"
                      : "text-gray-400 hover:text-white hover:bg-gray-700"
                  )
                }
              >
                {category.name}
              </Tab>
            ))}
          </Tab.List>
        </Tab.Group>
      </div>

      {/* 世界观元素列表 */}
      {filteredItems.length > 0 ? (
        <div className="grid gap-4">
          {filteredItems.map((item) => (
            <div
              key={item.id}
              className="bg-gray-800 rounded-lg p-4 hover:bg-gray-750 transition-colors duration-200"
            >
              <div className="flex justify-between">
                <h3 className="text-lg font-medium text-white">{item.title}</h3>
                <div className="flex space-x-2">
                  <button className="p-1 rounded hover:bg-gray-700 text-gray-400 hover:text-white">
                    <svg
                      xmlns="http://www.w3.org/2000/svg"
                      fill="none"
                      viewBox="0 0 24 24"
                      strokeWidth={1.5}
                      stroke="currentColor"
                      className="w-5 h-5"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931zm0 0L19.5 7.125M18 14v4.75A2.25 2.25 0 0115.75 21H5.25A2.25 2.25 0 013 18.75V8.25A2.25 2.25 0 015.25 6H10"
                      />
                    </svg>
                  </button>
                  <button className="p-1 rounded hover:bg-gray-700 text-gray-400 hover:text-red-400">
                    <svg
                      xmlns="http://www.w3.org/2000/svg"
                      fill="none"
                      viewBox="0 0 24 24"
                      strokeWidth={1.5}
                      stroke="currentColor"
                      className="w-5 h-5"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        d="M14.74 9l-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 01-2.244 2.077H8.084a2.25 2.25 0 01-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 00-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 013.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 00-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 00-7.5 0"
                      />
                    </svg>
                  </button>
                </div>
              </div>

              <div className="flex items-center mt-1 space-x-2 text-sm text-gray-400">
                <span>作品: {item.work}</span>
                <span>•</span>
                <span>
                  分类:{" "}
                  {worldCategories.find((cat) => cat.id === item.category)
                    ?.name || item.category}
                </span>
                <span>•</span>
                <span>{item.createdDate}</span>
              </div>

              <p className="mt-3 text-gray-300">{item.content}</p>

              <div className="mt-3 flex flex-wrap gap-1">
                {item.tags.map((tag, index) => (
                  <span
                    key={index}
                    className="px-2 py-0.5 text-xs rounded-full bg-gray-700 text-gray-300"
                  >
                    {tag}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      ) : (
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
                d="M12 21a9.004 9.004 0 008.716-6.747M12 21a9.004 9.004 0 01-8.716-6.747M12 21c2.485 0 4.5-4.03 4.5-9S14.485 3 12 3m0 18c-2.485 0-4.5-4.03-4.5-9S9.515 3 12 3m0 0a8.997 8.997 0 017.843 4.582M12 3a8.997 8.997 0 00-7.843 4.582m15.686 0A11.953 11.953 0 0112 10.5c-2.998 0-5.74-1.1-7.843-2.918m15.686 0A8.959 8.959 0 0121 12c0 .778-.099 1.533-.284 2.253m0 0A17.919 17.919 0 0112 16.5c-3.162 0-6.133-.815-8.716-2.247m0 0A9.015 9.015 0 013 12c0-1.605.42-3.113 1.157-4.418"
              />
            </svg>
          </div>
          <h3 className="mt-2 text-lg font-medium text-white">
            没有找到世界观元素
          </h3>
          <p className="mt-1 text-sm text-gray-500">
            {searchQuery || selectedCategory !== "all"
              ? "尝试使用不同的搜索词或清除筛选条件"
              : "创建世界观元素，丰富你的作品世界"}
          </p>
          <div className="mt-6">
            <button
              type="button"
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
              创建世界元素
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
