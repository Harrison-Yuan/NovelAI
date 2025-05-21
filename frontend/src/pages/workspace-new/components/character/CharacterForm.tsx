import { useState, Fragment } from "react";
import { Dialog, Transition } from "@headlessui/react";

type CharacterFormProps = {
  isOpen: boolean;
  onClose: () => void;
  onSave: (character: CharacterData) => void;
  initialData?: CharacterData;
  worldElements?: WorldElement[];
};

export type CharacterData = {
  id?: number;
  name: string;
  avatar: string;
  role: string;
  occupation: string;
  age: number;
  work: string;
  description: string;
  worldElements: number[];
};

type WorldElement = {
  id: number;
  title: string;
  category: string;
};

// 示例作品数据 - 实际应用中应从API获取
const works = [
  { id: 1, title: "永恒的记忆" },
  { id: 2, title: "星辰之海" },
  { id: 3, title: "荒漠之花" },
];

// 角色角色类型
const roles = [
  { id: "主角", name: "主角" },
  { id: "次要角色", name: "次要角色" },
  { id: "配角", name: "配角" },
  { id: "反派", name: "反派" },
  { id: "中立", name: "中立" },
];

export default function CharacterForm({
  isOpen,
  onClose,
  onSave,
  initialData,
  worldElements = [],
}: CharacterFormProps) {
  const [formData, setFormData] = useState<CharacterData>(
    initialData || {
      name: "",
      avatar: "",
      role: "主角",
      occupation: "",
      age: 30,
      work: "",
      description: "",
      worldElements: [],
    }
  );

  const handleInputChange = (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>
  ) => {
    const { name, value } = e.target;
    setFormData({ 
      ...formData, 
      [name]: name === "age" ? parseInt(value) || 0 : value 
    });
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSave(formData);
  };

  const handleWorldElementToggle = (elementId: number) => {
    setFormData((prev) => {
      const worldElements = prev.worldElements.includes(elementId)
        ? prev.worldElements.filter((id) => id !== elementId)
        : [...prev.worldElements, elementId];
      return { ...prev, worldElements };
    });
  };

  // 示例世界元素数据 - 实际应用中应从props获取
  const availableWorldElements = worldElements.length > 0 ? 
    worldElements : 
    [
      { id: 1, title: "遗忘之城", category: "geography" },
      { id: 2, title: "记忆清除制度", category: "politics" },
      { id: 3, title: "星辰帝国", category: "politics" },
      { id: 4, title: "古代能量科技", category: "magic" },
      { id: 5, title: "遗迹守护者", category: "races" },
    ];

  return (
    <Transition appear show={isOpen} as={Fragment}>
      <Dialog as="div" className="relative z-10" onClose={onClose}>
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
              <Dialog.Panel className="w-full max-w-2xl transform overflow-hidden rounded-lg bg-gray-800 p-6 text-left align-middle shadow-xl transition-all">
                <Dialog.Title
                  as="h3"
                  className="text-lg font-medium leading-6 text-white mb-4"
                >
                  {initialData ? "编辑角色" : "创建角色"}
                </Dialog.Title>

                <form onSubmit={handleSubmit} className="space-y-4">
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label
                        htmlFor="name"
                        className="block text-sm font-medium text-gray-300"
                      >
                        角色名称
                      </label>
                      <input
                        type="text"
                        name="name"
                        id="name"
                        value={formData.name}
                        onChange={handleInputChange}
                        className="mt-1 block w-full rounded-md bg-gray-700 border-gray-600 text-white shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm"
                        placeholder="输入角色名称"
                        required
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="role"
                        className="block text-sm font-medium text-gray-300"
                      >
                        角色类型
                      </label>
                      <select
                        id="role"
                        name="role"
                        value={formData.role}
                        onChange={handleInputChange}
                        className="mt-1 block w-full rounded-md bg-gray-700 border-gray-600 text-white shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm"
                      >
                        {roles.map((role) => (
                          <option key={role.id} value={role.id}>
                            {role.name}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label
                        htmlFor="occupation"
                        className="block text-sm font-medium text-gray-300"
                      >
                        职业
                      </label>
                      <input
                        type="text"
                        name="occupation"
                        id="occupation"
                        value={formData.occupation}
                        onChange={handleInputChange}
                        className="mt-1 block w-full rounded-md bg-gray-700 border-gray-600 text-white shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm"
                        placeholder="输入角色职业"
                        required
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="age"
                        className="block text-sm font-medium text-gray-300"
                      >
                        年龄
                      </label>
                      <input
                        type="number"
                        name="age"
                        id="age"
                        min="0"
                        max="1000"
                        value={formData.age}
                        onChange={handleInputChange}
                        className="mt-1 block w-full rounded-md bg-gray-700 border-gray-600 text-white shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm"
                        required
                      />
                    </div>
                  </div>

                  <div>
                    <label
                      htmlFor="avatar"
                      className="block text-sm font-medium text-gray-300"
                    >
                      头像URL
                    </label>
                    <input
                      type="url"
                      name="avatar"
                      id="avatar"
                      value={formData.avatar}
                      onChange={handleInputChange}
                      className="mt-1 block w-full rounded-md bg-gray-700 border-gray-600 text-white shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm"
                      placeholder="https://example.com/image.jpg"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="work"
                      className="block text-sm font-medium text-gray-300"
                    >
                      关联作品
                    </label>
                    <select
                      id="work"
                      name="work"
                      value={formData.work}
                      onChange={handleInputChange}
                      className="mt-1 block w-full rounded-md bg-gray-700 border-gray-600 text-white shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm"
                      required
                    >
                      <option value="" disabled>
                        请选择关联作品
                      </option>
                      {works.map((work) => (
                        <option key={work.id} value={work.title}>
                          {work.title}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label
                      htmlFor="description"
                      className="block text-sm font-medium text-gray-300"
                    >
                      角色描述
                    </label>
                    <textarea
                      name="description"
                      id="description"
                      rows={5}
                      value={formData.description}
                      onChange={handleInputChange}
                      className="mt-1 block w-full rounded-md bg-gray-700 border-gray-600 text-white shadow-sm focus:border-indigo-500 focus:ring-indigo-500 sm:text-sm"
                      placeholder="详细描述这个角色..."
                      required
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-300 mb-2">
                      关联世界元素
                    </label>
                    <div className="bg-gray-700 rounded-md p-3 max-h-48 overflow-y-auto grid grid-cols-2 gap-2">
                      {availableWorldElements.map((element) => (
                        <div
                          key={element.id}
                          className="flex items-center"
                        >
                          <input
                            id={`element-${element.id}`}
                            type="checkbox"
                            checked={formData.worldElements.includes(element.id)}
                            onChange={() => handleWorldElementToggle(element.id)}
                            className="h-4 w-4 rounded border-gray-600 text-indigo-600 focus:ring-indigo-500 bg-gray-800"
                          />
                          <label
                            htmlFor={`element-${element.id}`}
                            className="ml-2 text-sm text-gray-300"
                          >
                            {element.title}
                          </label>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="mt-6 flex justify-between">
                    <button
                      type="button"
                      className="px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white text-sm font-medium rounded-md focus:outline-none focus:ring-2 focus:ring-purple-500"
                      title="使用AI生成角色描述"
                    >
                      AI辅助创建
                    </button>
                    
                    <div className="flex space-x-3">
                      <button
                        type="button"
                        onClick={onClose}
                        className="px-4 py-2 bg-gray-700 text-white text-sm font-medium rounded-md hover:bg-gray-600 focus:outline-none focus:ring-2 focus:ring-gray-500"
                      >
                        取消
                      </button>
                      <button
                        type="submit"
                        className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-md shadow focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      >
                        保存
                      </button>
                    </div>
                  </div>
                </form>
              </Dialog.Panel>
            </Transition.Child>
          </div>
        </div>
      </Dialog>
    </Transition>
  );
}