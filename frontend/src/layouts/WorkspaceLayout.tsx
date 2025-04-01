import { Fragment, useState } from "react";
import { Outlet, useNavigate, useLocation } from "react-router-dom";
import { Disclosure, Menu, Transition } from "@headlessui/react";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";
import { useLogout, useAuthState } from "@/store";
import Logo from "@/components/common/Logo";

// 创建一个cn工具函数用于合并tailwind类
const cn = (...inputs: (string | undefined | null | false)[]) => {
  return twMerge(clsx(inputs));
};

// Heroicons组件替代方案
const Bars3Icon = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    fill="none"
    viewBox="0 0 24 24"
    strokeWidth={1.5}
    stroke="currentColor"
    className="w-6 h-6"
  >
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M3.75 6.75h16.5M3.75 12h16.5m-16.5 5.25h16.5"
    />
  </svg>
);

const XMarkIcon = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    fill="none"
    viewBox="0 0 24 24"
    strokeWidth={1.5}
    stroke="currentColor"
    className="w-6 h-6"
  >
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M6 18L18 6M6 6l12 12"
    />
  </svg>
);

const ChevronDownIcon = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    fill="none"
    viewBox="0 0 24 24"
    strokeWidth={1.5}
    stroke="currentColor"
    className="w-4 h-4 ml-1"
  >
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      d="M19.5 8.25l-7.5 7.5-7.5-7.5"
    />
  </svg>
);

// 导航菜单项分类
const navigation = [
  // 主要功能
  {
    name: "作品管理",
    href: "/workspace/works",
    current: false,
  },
  {
    name: "创作中心",
    href: "/workspace/create",
    current: false,
  },
  // 创作辅助工具
  {
    name: "创作辅助",
    current: false,
    isDropdown: true,
    items: [
      { name: "角色系统", href: "/workspace/characters" },
      { name: "世界观构建", href: "/workspace/worldbuilding" },
      { name: "素材库", href: "/workspace/materials" },
      { name: "大纲管理", href: "/workspace/outlines" },
    ],
  },
  // 数据分析
  {
    name: "统计分析",
    href: "/workspace/analytics",
    current: false,
  },
];

// 用户菜单项
const userNavigation = [
  { name: "个人资料", href: "/workspace/profile" },
  { name: "账号设置", href: "/workspace/settings" },
  { name: "API密钥", href: "/workspace/api-keys" },
  { name: "退出", href: "#" },
];

export default function WorkspaceLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const logout = useLogout();
  const { user } = useAuthState();
  const [openDropdown, setOpenDropdown] = useState<string | null>(null);

  // 更新当前活动路径
  const updatedNavigation = navigation.map((item) => {
    if (!item.isDropdown) {
      return {
        ...item,
        current: location.pathname === item.href,
      };
    } else if (item.isDropdown && item.items) {
      const isAnyCurrent = item.items.some(
        (subItem) => location.pathname === subItem.href
      );
      return {
        ...item,
        current: isAnyCurrent,
        items: item.items.map((subItem) => ({
          ...subItem,
          current: location.pathname === subItem.href,
        })),
      };
    }
    return item;
  });

  // 处理退出登录
  const handleLogout = async () => {
    try {
      await logout();
      navigate("/auth/login");
    } catch (error) {
      console.error("退出登录失败:", error);
    }
  };

  return (
    <div className="min-h-screen bg-gray-900 text-white">
      {/* 导航 */}
      <div className="bg-gradient-to-r from-violet-900 to-purple-800 shadow-lg">
        <Disclosure
          as="nav"
          className="border-b border-gray-700/50 bg-opacity-90 backdrop-blur-md"
        >
          {({ open }) => (
            <>
              <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
                <div className="flex h-16 justify-between">
                  <div className="flex">
                    {/* Logo */}
                    <div className="flex flex-shrink-0 items-center">
                      <Logo mode="light" />
                    </div>
                    {/* 导航菜单 - 桌面版 */}
                    <div className="hidden sm:ml-8 sm:flex sm:space-x-8">
                      {updatedNavigation.map((item) =>
                        !item.isDropdown ? (
                          <a
                            key={item.name}
                            href={item.href || "#"}
                            onClick={(e) => {
                              e.preventDefault();
                              if (item.href) navigate(item.href);
                            }}
                            className={cn(
                              item.current
                                ? "border-b-2 border-indigo-300 text-white font-medium bg-purple-900/20"
                                : "border-transparent text-gray-300 hover:border-gray-400 hover:text-white hover:bg-purple-900/10",
                              "inline-flex items-center px-3 h-16 text-sm font-medium transition-colors duration-200"
                            )}
                          >
                            {item.name}
                          </a>
                        ) : (
                          <div
                            key={item.name}
                            className="relative"
                            onMouseEnter={() => setOpenDropdown(item.name)}
                            onMouseLeave={() => setOpenDropdown(null)}
                          >
                            <button
                              className={cn(
                                item.current
                                  ? "border-b-2 border-indigo-300 text-white font-medium bg-purple-900/20"
                                  : "border-transparent text-gray-300 hover:border-gray-400 hover:text-white hover:bg-purple-900/10",
                                "inline-flex items-center px-3 h-16 text-sm font-medium transition-colors duration-200"
                              )}
                            >
                              {item.name}
                              <ChevronDownIcon />
                            </button>

                            {openDropdown === item.name && item.items && (
                              <div className="absolute left-0 z-10 mt-0 w-52 origin-top-left rounded-md bg-purple-900/20 backdrop-blur-md py-2 shadow-lg ring-1 ring-purple-900/30 focus:outline-none border border-gray-700/30 transition-all duration-200 animate-fadeIn">
                                {item.items.map((subItem) => {
                                  const isCurrentSub =
                                    location.pathname === subItem.href;
                                  return (
                                    <a
                                      key={subItem.name}
                                      href={subItem.href}
                                      onClick={(e) => {
                                        e.preventDefault();
                                        navigate(subItem.href);
                                        setOpenDropdown(null);
                                      }}
                                      className={cn(
                                        isCurrentSub
                                          ? "bg-purple-900/30 text-white font-medium border-l-2 border-indigo-300"
                                          : "text-gray-300 hover:bg-purple-800/30 hover:text-white hover:border-l-2 hover:border-gray-400",
                                        "block px-4 py-2 text-sm transition-colors duration-150 mx-1 rounded-md"
                                      )}
                                    >
                                      {subItem.name}
                                    </a>
                                  );
                                })}
                              </div>
                            )}
                          </div>
                        )
                      )}
                    </div>
                  </div>

                  {/* 右侧项目名称和用户信息 */}
                  <div className="hidden sm:ml-6 sm:flex sm:items-center">
                    {/* 用户菜单 */}
                    <Menu as="div" className="relative ml-3">
                      <div>
                        <Menu.Button className="flex rounded-full bg-gray-800 border border-gray-700 shadow-sm text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 focus:ring-offset-gray-800 transition-all duration-200 hover:ring-2 hover:ring-indigo-400">
                          <span className="sr-only">打开用户菜单</span>
                          <img
                            className="h-8 w-8 rounded-full"
                            src={
                              user?.avatar ||
                              "https://images.unsplash.com/photo-1472099645785-5658abf4ff4e?ixlib=rb-1.2.1&ixid=eyJhcHBfaWQiOjEyMDd9&auto=format&fit=facearea&facepad=2&w=256&h=256&q=80"
                            }
                            alt=""
                          />
                        </Menu.Button>
                      </div>
                      <Transition
                        as={Fragment}
                        enter="transition ease-out duration-200"
                        enterFrom="transform opacity-0 scale-95"
                        enterTo="transform opacity-100 scale-100"
                        leave="transition ease-in duration-75"
                        leaveFrom="transform opacity-100 scale-100"
                        leaveTo="transform opacity-0 scale-95"
                      >
                        <Menu.Items className="absolute right-0 z-10 mt-2 w-48 origin-top-right rounded-md bg-gray-800 backdrop-blur-sm py-1 shadow-lg ring-1 ring-black ring-opacity-5 focus:outline-none border border-gray-700/60">
                          <div className="border-b border-gray-700 px-4 py-2">
                            <p className="text-sm font-medium text-white">
                              {user?.name || "用户"}
                            </p>
                            <p className="text-xs text-gray-400 truncate">
                              {user?.email || "email@example.com"}
                            </p>
                          </div>
                          {userNavigation.map((item) => (
                            <Menu.Item key={item.name}>
                              {({ active }) => (
                                <a
                                  href={item.name === "退出" ? "#" : item.href}
                                  onClick={(e) => {
                                    e.preventDefault();
                                    if (item.name === "退出") {
                                      handleLogout();
                                    } else {
                                      navigate(item.href);
                                    }
                                  }}
                                  className={cn(
                                    active ? "bg-gray-700" : "",
                                    "block px-4 py-2 text-sm text-gray-300 hover:bg-gray-700 hover:text-white transition-colors duration-150"
                                  )}
                                >
                                  {item.name}
                                </a>
                              )}
                            </Menu.Item>
                          ))}
                        </Menu.Items>
                      </Transition>
                    </Menu>
                  </div>

                  {/* 移动版菜单按钮 */}
                  <div className="flex items-center sm:hidden">
                    <Disclosure.Button className="inline-flex items-center justify-center rounded-md p-2 text-gray-300 hover:bg-gray-700 hover:text-white focus:outline-none focus:ring-2 focus:ring-inset focus:ring-white">
                      <span className="sr-only">打开主菜单</span>
                      {open ? <XMarkIcon /> : <Bars3Icon />}
                    </Disclosure.Button>
                  </div>
                </div>
              </div>

              {/* 移动版菜单面板 */}
              <Disclosure.Panel className="sm:hidden">
                <div className="space-y-1 px-2 pb-3 pt-2">
                  {updatedNavigation.map((item) =>
                    !item.isDropdown ? (
                      <Disclosure.Button
                        key={item.name}
                        as="a"
                        href={item.href || "#"}
                        onClick={(e) => {
                          e.preventDefault();
                          if (item.href) navigate(item.href);
                        }}
                        className={cn(
                          item.current
                            ? "bg-purple-900/30 text-white font-medium border-l-2 border-indigo-300"
                            : "text-gray-300 hover:bg-purple-800/30 hover:text-white hover:border-l-2 hover:border-gray-400",
                          "block rounded-md px-3 py-2 text-base font-medium transition-colors duration-150"
                        )}
                      >
                        {item.name}
                      </Disclosure.Button>
                    ) : (
                      <div key={item.name}>
                        <Disclosure>
                          {({ open: subOpen }) => (
                            <>
                              <Disclosure.Button
                                className={cn(
                                  item.current
                                    ? "bg-purple-900/30 text-white font-medium border-l-2 border-indigo-300"
                                    : "text-gray-300 hover:bg-purple-800/30 hover:text-white hover:border-l-2 hover:border-gray-400",
                                  "flex w-full justify-between rounded-md px-3 py-2 text-base font-medium transition-colors duration-150"
                                )}
                              >
                                <span>{item.name}</span>
                                <ChevronDownIcon />
                              </Disclosure.Button>
                              <Disclosure.Panel className="pl-4 pt-1 pb-2 space-y-1 animate-fadeIn bg-purple-900/10 rounded-md mx-2 mt-1">
                                {item.items?.map((subItem) => {
                                  const isCurrentSub =
                                    location.pathname === subItem.href;
                                  return (
                                    <a
                                      key={subItem.name}
                                      href={subItem.href}
                                      onClick={(e) => {
                                        e.preventDefault();
                                        navigate(subItem.href);
                                      }}
                                      className={cn(
                                        isCurrentSub
                                          ? "bg-purple-900/30 text-white font-medium border-l-2 border-indigo-300"
                                          : "text-gray-300 hover:bg-purple-800/30 hover:text-white hover:border-l-2 hover:border-gray-400",
                                        "block rounded-md px-3 py-2 text-sm font-medium transition-colors duration-150 mx-1"
                                      )}
                                    >
                                      {subItem.name}
                                    </a>
                                  );
                                })}
                              </Disclosure.Panel>
                            </>
                          )}
                        </Disclosure>
                      </div>
                    )
                  )}
                </div>

                {/* 移动版用户信息 */}
                <div className="border-t border-gray-700 pb-3 pt-4">
                  <div className="flex items-center px-5">
                    <div className="flex-shrink-0">
                      <img
                        className="h-10 w-10 rounded-full border border-gray-700 shadow-sm"
                        src={
                          user?.avatar ||
                          "https://images.unsplash.com/photo-1472099645785-5658abf4ff4e?ixlib=rb-1.2.1&ixid=eyJhcHBfaWQiOjEyMDd9&auto=format&fit=facearea&facepad=2&w=256&h=256&q=80"
                        }
                        alt=""
                      />
                    </div>
                    <div className="ml-3">
                      <div className="text-base font-medium text-white">
                        {user?.name || "用户"}
                      </div>
                      <div className="text-sm font-medium text-gray-400">
                        {user?.email || "email@example.com"}
                      </div>
                    </div>
                  </div>
                  <div className="mt-3 space-y-1 px-2">
                    {userNavigation.map((item) => (
                      <Disclosure.Button
                        key={item.name}
                        as="a"
                        href={item.name === "退出" ? "#" : item.href}
                        onClick={(e) => {
                          e.preventDefault();
                          if (item.name === "退出") {
                            handleLogout();
                          } else {
                            navigate(item.href);
                          }
                        }}
                        className="block rounded-md px-3 py-2 text-base font-medium text-gray-300 hover:bg-gray-700 hover:text-white transition-colors duration-150"
                      >
                        {item.name}
                      </Disclosure.Button>
                    ))}
                  </div>
                </div>
              </Disclosure.Panel>
            </>
          )}
        </Disclosure>
      </div>

      {/* 主内容区域 */}
      <main className="max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
        <Outlet />
      </main>
    </div>
  );
}
