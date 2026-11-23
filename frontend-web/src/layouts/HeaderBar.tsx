import { useState, useEffect } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuthState, useLogout } from "@/store";
import Logo from "@/components/common/Logo";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { NavbarMenu } from "@/components/ui/navbar-menu";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Menu, User, Globe } from "lucide-react";
import { useAtom, useSetAtom } from "jotai";
import { languageAtom } from "@/store";
import { userAtom } from "@/store/authStore";
import { isWechatBound } from "@/lib/authIdentity";
import { WeChatLoginDialog } from "@/components/auth/WeChatLoginDialog";

export default function HeaderBar() {
  const location = useLocation();
  const { user, isAuthenticated } = useAuthState();
  const logout = useLogout();
  const [lang, setLang] = useAtom(languageAtom);
  const setUser = useSetAtom(userAtom);
  const [showWechatBind, setShowWechatBind] = useState(false);

  // 已绑定微信（含扫码登录的账号）不再给「绑定微信」入口
  const wechatBound = isWechatBound(user);

  // 绑定成功：本地直接认定已绑定，入口立即消失
  // （服务端 `/auth/me` 之后带回 wechat_bound 时也是同一结论）
  const handleWechatBound = () => {
    setShowWechatBind(false);
    if (user) setUser({ ...user, wechat_bound: true });
  };

  const [scrolled, setScrolled] = useState(false);

  // 监听滚动事件
  useEffect(() => {
    const handleScroll = () => {
      setScrolled(window.scrollY > 10);
    };

    window.addEventListener("scroll", handleScroll);
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  // 处理登出
  const handleLogout = async () => {
    try {
      await logout();
      window.location.href = "/auth/login";
    } catch (error) {
      console.error("登出失败", error);
    }
  };

  // 动态设置HeaderBar样式
  const getHeaderClass = () => {
    const baseClass = "fixed top-0 w-full z-50 transition-all duration-300";

    if (scrolled) {
      return cn(
        baseClass,
        "bg-black/60 backdrop-blur-xl border-b border-line-1 shadow-apple",
      );
    }

    return cn(baseClass, "bg-transparent");
  };

  // 移动端菜单项
  const mobileMenuItems = [
    {
      title: "功能",
      href: "/features",
      isActive: location.pathname === "/features",
    },
    {
      title: "定价",
      href: "/pricing",
      isActive: location.pathname === "/pricing",
    },
    {
      title: "下载",
      href: "/download",
      isActive: location.pathname === "/download",
    },
    ...(isAuthenticated
      ? [{ title: "退出", href: "#", onClick: handleLogout, isActive: false }]
      : [
          {
            title: "登录",
            href: "/auth/login",
            isActive: location.pathname === "/auth/login",
          },
          {
            title: "免费注册",
            href: "/auth/register",
            isActive: location.pathname === "/auth/register",
          },
        ]),
  ];

  return (
    <header className={getHeaderClass()}>
      <div className="container mx-auto px-4">
        <div className="flex h-16 items-center justify-between">
          {/* Logo */}
          <div className="flex items-center">
            <Link to="/" className="mr-4">
              <Logo mode="light" size="md" />
            </Link>
          </div>

          {/* 移动端菜单按钮 */}
          <div className="md:hidden">
            <NavbarMenu
              title="菜单"
              items={mobileMenuItems}
              trigger={
                <Button variant="ghost" size="icon" className="text-white">
                  <Menu className="h-5 w-5" />
                </Button>
              }
            />
          </div>

          {/* 桌面端导航 */}
          <nav className="hidden md:flex items-center space-x-1">
            <Button
              asChild
              variant="ghost"
              className={cn(
                "text-ink-secondary hover:text-white hover:bg-surface-3",
                location.pathname === "/features" && "text-white font-medium",
              )}
            >
              <Link to="/features">功能</Link>
            </Button>
            <Button
              asChild
              variant="ghost"
              className={cn(
                "text-ink-secondary hover:text-white hover:bg-surface-3",
                location.pathname === "/pricing" && "text-white font-medium",
              )}
            >
              <Link to="/pricing">定价</Link>
            </Button>
            <Button
              asChild
              variant="ghost"
              className={cn(
                "text-ink-secondary hover:text-white hover:bg-surface-3",
                location.pathname === "/download" && "text-white font-medium",
              )}
            >
              <Link to="/download">下载</Link>
            </Button>
          </nav>

          {/* 用户区域 */}
          <div className="hidden md:flex items-center space-x-4">
            {/* 语言切换按钮，头像左侧 */}
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="rounded-full"
                  title={lang === "zh" ? "切换语言" : "Switch Language"}
                >
                  <Globe className="h-5 w-5 text-ink-secondary hover:text-brand-400 transition-colors" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onClick={() => setLang("zh")}>
                  <span
                    className={lang === "zh" ? "font-bold text-brand-400" : ""}
                  >
                    中文
                  </span>
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => setLang("en")}>
                  <span
                    className={lang === "en" ? "font-bold text-brand-400" : ""}
                  >
                    English
                  </span>
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
            {isAuthenticated ? (
              <>
                {/* 用户头像下拉菜单 */}
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="rounded-full"
                    >
                      {user?.avatar ? (
                        <Avatar>
                          <AvatarImage
                            src={user.avatar}
                            alt={user?.name || "用户"}
                          />
                          <AvatarFallback className="bg-brand-500 text-white">
                            {user?.name?.[0] || <User className="h-4 w-4" />}
                          </AvatarFallback>
                        </Avatar>
                      ) : (
                        <Avatar className="bg-brand-500 text-white">
                          <AvatarFallback>
                            {user?.name?.[0] || <User className="h-4 w-4" />}
                          </AvatarFallback>
                        </Avatar>
                      )}
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent
                    align="end"
                    className="bg-surface-2 border-line-2 text-ink-primary"
                  >
                    {/* 已绑定微信（含扫码登录的账号）不再显示这一项：再点一次只会被
                        后端拒绝「该账号已绑定微信」，入口本身没有意义 */}
                    {!wechatBound && (
                      <>
                        <DropdownMenuItem
                          onClick={() => setShowWechatBind(true)}
                          className="hover:bg-surface-3 hover:text-white focus:bg-surface-3 focus:text-white"
                        >
                          <svg
                            viewBox="0 0 24 24"
                            className="mr-2 h-4 w-4"
                            fill="#07C160"
                            aria-hidden="true"
                          >
                            <path d="M8.691 2.188C3.891 2.188 0 5.476 0 9.53c0 2.212 1.17 4.203 3.002 5.55a.59.59 0 0 1 .213.665l-.39 1.48c-.019.07-.048.141-.048.213 0 .163.13.295.29.295a.326.326 0 0 0 .167-.054l1.903-1.114a.864.864 0 0 1 .717-.098 10.16 10.16 0 0 0 2.837.403c.276 0 .543-.027.811-.05a6.127 6.127 0 0 1-.24-1.704c0-3.572 3.354-6.47 7.49-6.47.322 0 .638.026.949.055C17.552 4.906 13.506 2.188 8.691 2.188zm-2.63 4.826c.562 0 1.018.462 1.018 1.032 0 .57-.456 1.032-1.018 1.032-.563 0-1.019-.462-1.019-1.032 0-.57.456-1.032 1.019-1.032zm6.281 0c.563 0 1.019.462 1.019 1.032 0 .57-.456 1.032-1.019 1.032-.562 0-1.018-.462-1.018-1.032 0-.57.456-1.032 1.018-1.032zM23.99 14.869c0-3.126-3.056-5.661-6.827-5.661-3.77 0-6.826 2.535-6.826 5.661 0 3.127 3.056 5.662 6.826 5.662a7.89 7.89 0 0 0 2.408-.37.72.72 0 0 1 .597.083l1.619.948a.28.28 0 0 0 .362-.04.285.285 0 0 0 .066-.197l-.003-.048-.334-1.243a.504.504 0 0 1 .187-.562A5.4 5.4 0 0 0 23.99 14.87zm-9.225-.966c-.464 0-.84-.38-.84-.85 0-.468.376-.849.84-.849.464 0 .84.381.84.85 0 .469-.376.849-.84.849zm4.797 0c-.464 0-.84-.38-.84-.85 0-.468.376-.849.84-.849.464 0 .84.381.84.85 0 .469-.376.849-.84.849z" />
                          </svg>
                          绑定微信
                        </DropdownMenuItem>
                        <DropdownMenuSeparator className="bg-line-2" />
                      </>
                    )}
                    <DropdownMenuItem
                      onClick={handleLogout}
                      className="hover:bg-surface-3 hover:text-white focus:bg-surface-3 focus:text-white"
                    >
                      退出
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </>
            ) : (
              <>
                <Button
                  asChild
                  variant="ghost"
                  className="text-ink-secondary hover:text-white hover:bg-surface-3"
                >
                  <Link to="/auth/login">登录</Link>
                </Button>
                <Button
                  asChild
                  className="bg-brand-500 hover:bg-brand-600 text-white"
                >
                  <Link to="/auth/register">免费注册</Link>
                </Button>
              </>
            )}
          </div>
        </div>
      </div>
      {/* 微信绑定对话框（已登录用户） */}
      <WeChatLoginDialog
        open={showWechatBind}
        onOpenChange={setShowWechatBind}
        mode="bind"
        onSuccess={handleWechatBound}
      />
    </header>
  );
}
