import { useState, Fragment } from "react";
import { Dialog, Transition, Disclosure } from "@headlessui/react";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

// 工具函数合并tailwind类
const cn = (...inputs: (string | undefined | null | false)[]) => {
  return twMerge(clsx(inputs));
};

// 示例数据 - 大纲
const outlines = [
  {
    id: 1,
    title: "永恒的记忆",
    lastUpdated: "2023-10-15",
    sections: [
      {
        id: 101,
        title: "第一部分：遗忘之城",
        content:
          "主角在一个所有人都会定期被强制清除记忆的城市醒来，发现自己保留了被删除的记忆碎片。",
        children: [
          {
            id: 1011,
            title: "第1章：醒来",
            content:
              "主角发现自己在记忆清除中心醒来，却记得自己的名字和部分过去。",
          },
          {
            id: 1012,
            title: "第2章：记忆猎人",
            content:
              "主角遇到一个秘密组织，他们保存被删除的记忆，并寻找城市的真相。",
          },
          {
            id: 1013,
            title: "第3章：初次追捕",
            content: "城市的记忆警察发现主角没有按时清除记忆，开始追捕他。",
          },
        ],
      },
      {
        id: 102,
        title: "第二部分：真相之路",
        content: "主角与记忆猎人组织一起，开始收集被城市统治者删除的集体记忆。",
        children: [
          {
            id: 1021,
            title: "第4章：档案馆",
            content: "主角潜入城市中央档案馆，寻找被删除的历史记录。",
          },
          {
            id: 1022,
            title: "第5章：记忆拼图",
            content: "通过收集的记忆碎片，主角开始拼凑城市的真实历史。",
          },
        ],
      },
      {
        id: 103,
        title: "第三部分：记忆革命",
        content: "主角领导记忆猎人发动反抗，试图推翻强制记忆清除的制度。",
        children: [
          {
            id: 1031,
            title: "第6章：觉醒者",
            content: "越来越多的市民开始秘密保留自己的记忆，加入反抗军。",
          },
          {
            id: 1032,
            title: "第7章：广播",
            content: "主角黑入城市广播系统，向所有人传播被删除的历史真相。",
          },
          {
            id: 1033,
            title: "第8章：最后对决",
            content: "主角与城市统治者在记忆中心的最终对决。",
          },
        ],
      },
    ],
  },
  {
    id: 2,
    title: "星辰之海",
    lastUpdated: "2023-09-28",
    sections: [
      {
        id: 201,
        title: "第一部分：发现",
        content: "人类探索队在遥远星系发现一个古代外星文明的遗迹。",
        children: [
          {
            id: 2011,
            title: "第1章：信号",
            content: "探索队接收到来自遥远星系的奇怪信号。",
          },
          {
            id: 2012,
            title: "第2章：启程",
            content: "组建特别探索队，开始星际旅行。",
          },
        ],
      },
      {
        id: 202,
        title: "第二部分：接触",
        content: "探索队开始解读外星文明留下的信息和技术。",
        children: [
          {
            id: 2021,
            title: "第3章：遗迹",
            content: "抵达目标星系，发现巨大的轨道空间站遗迹。",
          },
          {
            id: 2022,
            title: "第4章：解密",
            content: "团队开始破译外星文明的语言和科技。",
          },
        ],
      },
    ],
  },
];

export default function OutlinesPage() {
  const [searchQuery, setSearchQuery] = useState("");
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);

  // 过滤大纲
  const filteredOutlines = outlines.filter((outline) =>
    outline.title.toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h1 className="text-2xl font-bold text-white">大纲管理</h1>
        <button
          type="button"
          onClick={() => setIsCreateModalOpen(true)}
          className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-md shadow focus:outline-none focus:ring-2 focus:ring-indigo-500"
        >
          创建大纲
        </button>
      </div>

      {/* 搜索栏 */}
      <div className="relative">
        <input
          type="text"
          placeholder="搜索大纲..."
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

      {/* 大纲列表 */}
      {filteredOutlines.length > 0 ? (
        <div className="space-y-4">
          {filteredOutlines.map((outline) => (
            <div
              key={outline.id}
              className="bg-gray-800 rounded-lg overflow-hidden shadow-md"
            >
              <div className="p-4 border-b border-gray-700">
                <div className="flex justify-between items-center">
                  <h2 className="text-xl font-semibold text-white">
                    {outline.title}
                  </h2>
                  <div className="flex gap-2">
                    <button className="p-1.5 rounded-md bg-gray-700 hover:bg-gray-600 text-gray-300">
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
                    <button className="p-1.5 rounded-md bg-gray-700 hover:bg-gray-600 text-gray-300">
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
                          d="M7.217 10.907a2.25 2.25 0 100 2.186m0-2.186c.18.324.283.696.283 1.093s-.103.77-.283 1.093m0-2.186l9.566-5.314m-9.566 7.5l9.566 5.314m0 0a2.25 2.25 0 103.935 2.186 2.25 2.25 0 00-3.935-2.186zm0-12.814a2.25 2.25 0 103.933-2.185 2.25 2.25 0 00-3.933 2.185z"
                        />
                      </svg>
                    </button>
                    <button className="p-1.5 rounded-md bg-gray-700 hover:bg-red-700 text-gray-300 hover:text-red-100">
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
                <p className="text-sm text-gray-400 mt-1">
                  上次更新: {outline.lastUpdated}
                </p>
              </div>

              <div className="divide-y divide-gray-700">
                {outline.sections.map((section) => (
                  <Disclosure key={section.id} defaultOpen={outline.id === 1}>
                    {({ open }) => (
                      <>
                        <Disclosure.Button className="flex w-full justify-between items-center p-4 text-left hover:bg-gray-700">
                          <span className="text-md font-medium text-indigo-300">
                            {section.title}
                          </span>
                          <svg
                            xmlns="http://www.w3.org/2000/svg"
                            className={cn(
                              "h-5 w-5 text-gray-400",
                              open ? "transform rotate-180" : ""
                            )}
                            fill="none"
                            viewBox="0 0 24 24"
                            stroke="currentColor"
                          >
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth={2}
                              d="M19 9l-7 7-7-7"
                            />
                          </svg>
                        </Disclosure.Button>
                        <Disclosure.Panel className="px-4 pt-2 pb-4 text-sm text-gray-400 bg-gray-750 bg-opacity-50">
                          <p className="mb-3">{section.content}</p>

                          {section.children && section.children.length > 0 && (
                            <ul className="space-y-2 mt-4 pl-4 border-l-2 border-gray-700">
                              {section.children.map((child) => (
                                <li key={child.id} className="ml-2">
                                  <div className="text-indigo-200 font-medium">
                                    {child.title}
                                  </div>
                                  <p className="text-gray-400 mt-1">
                                    {child.content}
                                  </p>
                                </li>
                              ))}
                            </ul>
                          )}

                          <div className="flex gap-2 mt-4">
                            <button className="text-xs py-1 px-2 rounded border border-gray-600 text-gray-300 hover:bg-gray-700">
                              添加章节
                            </button>
                            <button className="text-xs py-1 px-2 rounded border border-gray-600 text-gray-300 hover:bg-gray-700">
                              编辑部分
                            </button>
                          </div>
                        </Disclosure.Panel>
                      </>
                    )}
                  </Disclosure>
                ))}
              </div>

              <div className="p-3 bg-gray-750">
                <button className="w-full py-2 px-3 flex justify-center items-center gap-1 text-sm text-gray-300 rounded border border-dashed border-gray-600 hover:bg-gray-700">
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    fill="none"
                    viewBox="0 0 24 24"
                    strokeWidth={1.5}
                    stroke="currentColor"
                    className="w-4 h-4"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      d="M12 4.5v15m7.5-7.5h-15"
                    />
                  </svg>
                  添加新部分
                </button>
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
                d="M9 12h3.75M9 15h3.75M9 18h3.75m3 .75H18a2.25 2.25 0 002.25-2.25V6.108c0-1.135-.845-2.098-1.976-2.192a48.424 48.424 0 00-1.123-.08m-5.801 0c-.065.21-.1.433-.1.664 0 .414.336.75.75.75h4.5a.75.75 0 00.75-.75 2.25 2.25 0 00-.1-.664m-5.8 0A2.251 2.251 0 0113.5 2.25H15c1.012 0 1.867.668 2.15 1.586m-5.8 0c-.376.023-.75.05-1.124.08C9.095 4.01 8.25 4.973 8.25 6.108V8.25m0 0H4.875c-.621 0-1.125.504-1.125 1.125v11.25c0 .621.504 1.125 1.125 1.125h9.75c.621 0 1.125-.504 1.125-1.125V9.375c0-.621-.504-1.125-1.125-1.125H8.25zM6.75 12h.008v.008H6.75V12zm0 3h.008v.008H6.75V15zm0 3h.008v.008H6.75V18z"
              />
            </svg>
          </div>
          <h3 className="mt-2 text-lg font-medium text-white">没有找到大纲</h3>
          <p className="mt-1 text-sm text-gray-500">
            创建你的第一个大纲，开始组织你的创作结构
          </p>
          <div className="mt-6">
            <button
              type="button"
              onClick={() => setIsCreateModalOpen(true)}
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
              创建大纲
            </button>
          </div>
        </div>
      )}

      {/* 创建大纲弹窗 */}
      <Transition appear show={isCreateModalOpen} as={Fragment}>
        <Dialog
          as="div"
          className="relative z-10"
          onClose={() => setIsCreateModalOpen(false)}
        >
          <Transition.Child
            as={Fragment}
            enter="ease-out duration-300"
            enterFrom="opacity-0"
            enterTo="opacity-100"
            leave="ease-in duration-200"
            leaveFrom="opacity-100"
            leaveTo="opacity-0"
          >
            <div className="fixed inset-0 bg-black bg-opacity-75" />
          </Transition.Child>

          <div className="fixed inset-0 overflow-y-auto">
            <div className="flex min-h-full items-center justify-center p-4 text-center">
              <Transition.Child
                as={Fragment}
                enter="ease-out duration-300"
                enterFrom="opacity-0 scale-95"
                enterTo="opacity-100 scale-100"
                leave="ease-in duration-200"
                leaveFrom="opacity-100 scale-100"
                leaveTo="opacity-0 scale-95"
              >
                <Dialog.Panel className="w-full max-w-md transform overflow-hidden rounded-lg bg-gray-800 p-6 text-left align-middle shadow-xl transition-all">
                  <Dialog.Title
                    as="h3"
                    className="text-lg font-medium leading-6 text-white"
                  >
                    创建新大纲
                  </Dialog.Title>
                  <div className="mt-4">
                    <div className="mb-4">
                      <label
                        htmlFor="outline-title"
                        className="block text-sm font-medium text-gray-300"
                      >
                        大纲标题
                      </label>
                      <input
                        type="text"
                        id="outline-title"
                        className="mt-1 block w-full rounded-md bg-gray-700 border-gray-600 text-white shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm"
                        placeholder="输入大纲标题..."
                      />
                    </div>

                    <div className="mb-4">
                      <label
                        htmlFor="associated-work"
                        className="block text-sm font-medium text-gray-300"
                      >
                        关联作品 (可选)
                      </label>
                      <select
                        id="associated-work"
                        className="mt-1 block w-full rounded-md bg-gray-700 border-gray-600 text-white shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm"
                      >
                        <option value="">-- 不关联作品 --</option>
                        <option value="1">永恒的记忆</option>
                        <option value="2">星辰之海</option>
                        <option value="3">雨季的城市</option>
                      </select>
                    </div>

                    <div className="mb-4">
                      <label
                        htmlFor="outline-template"
                        className="block text-sm font-medium text-gray-300"
                      >
                        大纲模板
                      </label>
                      <select
                        id="outline-template"
                        className="mt-1 block w-full rounded-md bg-gray-700 border-gray-600 text-white shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm"
                      >
                        <option value="blank">空白大纲</option>
                        <option value="three-act">三幕剧结构</option>
                        <option value="hero">英雄之旅</option>
                        <option value="snowflake">雪花法</option>
                      </select>
                    </div>
                  </div>

                  <div className="mt-6 flex justify-end space-x-3">
                    <button
                      type="button"
                      className="inline-flex justify-center rounded-md border border-transparent bg-gray-600 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-gray-500 focus-visible:ring-offset-2"
                      onClick={() => setIsCreateModalOpen(false)}
                    >
                      取消
                    </button>
                    <button
                      type="button"
                      className="inline-flex justify-center rounded-md border border-transparent bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
                      onClick={() => setIsCreateModalOpen(false)}
                    >
                      创建
                    </button>
                  </div>
                </Dialog.Panel>
              </Transition.Child>
            </div>
          </div>
        </Dialog>
      </Transition>
    </div>
  );
}
