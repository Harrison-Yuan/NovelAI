import { useState } from "react";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

// 工具函数合并tailwind类
const cn = (...inputs: (string | undefined | null | false)[]) => {
  return twMerge(clsx(inputs));
};

// 示例角色数据
const characters = [
  {
    id: 1,
    name: "艾伦·沃克",
    avatar:
      "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?ixlib=rb-1.2.1&auto=format&fit=crop&w=300&q=80",
    role: "主角",
    occupation: "记忆技师",
    age: 32,
    work: "永恒的记忆",
    description:
      "一位曾经为政府工作的记忆技师，发现自己保留的记忆碎片揭示了城市黑暗的真相，踏上寻找自己身份和揭露真相的旅程。",
  },
  {
    id: 2,
    name: "莉娅·陈",
    avatar:
      "https://images.unsplash.com/photo-1494790108377-be9c29b29330?ixlib=rb-1.2.1&auto=format&fit=crop&w=300&q=80",
    role: "次要角色",
    occupation: "记忆猎人",
    age: 28,
    work: "永恒的记忆",
    description:
      "记忆猎人组织的重要成员，擅长破解加密信息。帮助艾伦恢复记忆，同时也保护记忆猎人组织的秘密行动。",
  },
  {
    id: 3,
    name: "马库斯·威尔",
    avatar:
      "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?ixlib=rb-1.2.1&auto=format&fit=crop&w=300&q=80",
    role: "反派",
    occupation: "记忆管理局局长",
    age: 55,
    work: "永恒的记忆",
    description:
      "城市记忆管理局的最高管理者，坚信定期清除公民记忆是维持社会秩序和幸福的必要措施，不惜一切代价追捕保留记忆的'异常者'。",
  },
  {
    id: 4,
    name: "卡特琳娜·克鲁兹",
    avatar:
      "https://images.unsplash.com/photo-1438761681033-6461ffad8d80?ixlib=rb-1.2.1&auto=format&fit=crop&w=300&q=80",
    role: "主角",
    occupation: "星际探险队长",
    age: 40,
    work: "星辰之海",
    description:
      "经验丰富的星际探险队长，领导一支精英团队前往遥远星系探索神秘信号的来源。坚强、果断，但对家人的思念是她内心深处的软肋。",
  },
];

// 角色标签颜色
const roleColors: Record<string, string> = {
  主角: "bg-blue-900 text-blue-300",
  次要角色: "bg-green-900 text-green-300",
  配角: "bg-purple-900 text-purple-300",
  反派: "bg-red-900 text-red-300",
  中立: "bg-gray-800 text-gray-300",
};

export default function CharactersPage() {
  const [searchQuery, setSearchQuery] = useState("");

  // 过滤角色
  const filteredCharacters = characters.filter(
    (character) =>
      character.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      character.description.toLowerCase().includes(searchQuery.toLowerCase()) ||
      character.work.toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <h1 className="text-2xl font-bold text-white">角色系统</h1>
        <button
          type="button"
          className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-md shadow focus:outline-none focus:ring-2 focus:ring-indigo-500"
        >
          创建角色
        </button>
      </div>

      {/* 搜索栏 */}
      <div className="relative">
        <input
          type="text"
          placeholder="搜索角色..."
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

      {/* 角色列表 */}
      {filteredCharacters.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {filteredCharacters.map((character) => (
            <div
              key={character.id}
              className="bg-gray-800 rounded-lg overflow-hidden shadow-md hover:shadow-lg transition-shadow duration-300 flex"
            >
              <div className="w-1/3 bg-gray-700">
                <img
                  src={character.avatar}
                  alt={character.name}
                  className="w-full h-full object-cover"
                />
              </div>

              <div className="w-2/3 p-4">
                <div className="flex justify-between items-start">
                  <div>
                    <h3 className="text-lg font-semibold text-white">
                      {character.name}
                    </h3>
                    <p className="text-sm text-gray-400">
                      {character.occupation}, {character.age}岁
                    </p>
                  </div>
                  <span
                    className={cn(
                      "inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium",
                      roleColors[character.role] || "bg-gray-800 text-gray-300"
                    )}
                  >
                    {character.role}
                  </span>
                </div>

                <div className="mt-2">
                  <span className="text-xs text-indigo-400">
                    作品: {character.work}
                  </span>
                  <p className="mt-2 text-sm text-gray-300 line-clamp-3">
                    {character.description}
                  </p>
                </div>

                <div className="mt-3 flex justify-end space-x-2">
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
                        d="M2.036 12.322a1.012 1.012 0 010-.639C3.423 7.51 7.36 4.5 12 4.5c4.638 0 8.573 3.007 9.963 7.178.07.207.07.431 0 .639C20.577 16.49 16.64 19.5 12 19.5c-4.638 0-8.573-3.007-9.963-7.178z"
                      />
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
                      />
                    </svg>
                  </button>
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
                d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z"
              />
            </svg>
          </div>
          <h3 className="mt-2 text-lg font-medium text-white">没有找到角色</h3>
          <p className="mt-1 text-sm text-gray-500">
            {searchQuery
              ? "尝试使用不同的搜索词查找角色"
              : "创建新角色以丰富你的作品世界"}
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
              创建角色
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
