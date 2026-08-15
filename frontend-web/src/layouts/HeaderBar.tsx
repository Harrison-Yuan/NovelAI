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
import { useAtom } from 'jotai';
import { languageAtom } from '@/store';

export default function HeaderBar() {
  const location = useLocation();
  const { user, isAuthenticated } = useAuthState();
  const logout = useLogout();
  const [lang, setLang] = useAtom(languageAtom);
  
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
      return cn(baseClass, "bg-black/60 backdrop-blur-xl border-b border-line-1 shadow-apple");
    }
    
    return cn(baseClass, "bg-transparent");
  };

  // 移动端菜单项
  const mobileMenuItems = [
    { title: "功能", href: "/features", isActive: location.pathname === "/features" },
    { title: "定价", href: "/pricing", isActive: location.pathname === "/pricing" },
    { title: "下载", href: "/download", isActive: location.pathname === "/download" },
    ...(isAuthenticated 
      ? [{ title: "退出", href: "#", onClick: handleLogout, isActive: false }]
      : [
          { title: "登录", href: "/auth/login", isActive: location.pathname === "/auth/login" },
          { title: "免费注册", href: "/auth/register", isActive: location.pathname === "/auth/register" },
        ]
    )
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
                location.pathname === "/features" && "text-white font-medium"
              )}
            >
              <Link to="/features">功能</Link>
            </Button>
            <Button 
              asChild
              variant="ghost" 
              className={cn(
                "text-ink-secondary hover:text-white hover:bg-surface-3",
                location.pathname === "/pricing" && "text-white font-medium"
              )}
            >
              <Link to="/pricing">定价</Link>
            </Button>
            <Button 
              asChild
              variant="ghost" 
              className={cn(
                "text-ink-secondary hover:text-white hover:bg-surface-3",
                location.pathname === "/download" && "text-white font-medium"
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
                <Button variant="ghost" size="icon" className="rounded-full" title={lang === 'zh' ? '切换语言' : 'Switch Language'}>
                  <Globe className="h-5 w-5 text-ink-secondary hover:text-brand-400 transition-colors" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onClick={() => setLang('zh')}>
                  <span className={lang === 'zh' ? 'font-bold text-brand-400' : ''}>中文</span>
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => setLang('en')}>
                  <span className={lang === 'en' ? 'font-bold text-brand-400' : ''}>English</span>
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
            {isAuthenticated ? (
              <>
                {/* 用户头像下拉菜单 */}
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button variant="ghost" size="icon" className="rounded-full">
                      {user?.avatar ? (
                        <Avatar>
                          <AvatarImage src={user.avatar} alt={user?.name || "用户"} />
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
                  <DropdownMenuContent align="end" className="bg-surface-2 border-line-2 text-ink-primary">
                    <DropdownMenuSeparator className="bg-line-2" />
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
    </header>
  );
}