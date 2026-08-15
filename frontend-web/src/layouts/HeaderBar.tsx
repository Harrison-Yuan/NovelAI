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
      return cn(baseClass, "bg-gray-900/90 backdrop-blur-md shadow-md");
    }
    
    return cn(baseClass, "bg-transparent");
  };

  // 移动端菜单项
  const mobileMenuItems = [
    { title: "功能", href: "/features", isActive: location.pathname === "/features" },
    { title: "定价", href: "/pricing", isActive: location.pathname === "/pricing" },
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
                "text-gray-300 hover:text-white hover:bg-gray-800/50",
                location.pathname === "/features" && "text-white font-medium"
              )}
            >
              <Link to="/features">功能</Link>
            </Button>
            <Button 
              asChild
              variant="ghost" 
              className={cn(
                "text-gray-300 hover:text-white hover:bg-gray-800/50",
                location.pathname === "/pricing" && "text-white font-medium"
              )}
            >
              <Link to="/pricing">定价</Link>
            </Button>
          </nav>

          {/* 用户区域 */}
          <div className="hidden md:flex items-center space-x-4">
            {/* 语言切换按钮，头像左侧 */}
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" className="rounded-full" title={lang === 'zh' ? '切换语言' : 'Switch Language'}>
                  <Globe className="h-5 w-5 text-gray-300 hover:text-indigo-500 transition-colors" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onClick={() => setLang('zh')}>
                  <span className={lang === 'zh' ? 'font-bold text-indigo-600' : ''}>中文</span>
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => setLang('en')}>
                  <span className={lang === 'en' ? 'font-bold text-indigo-600' : ''}>English</span>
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
                          <AvatarFallback className="bg-indigo-600 text-white">
                            {user?.name?.[0] || <User className="h-4 w-4" />}
                          </AvatarFallback>
                        </Avatar>
                      ) : (
                        <Avatar className="bg-indigo-600 text-white">
                          <AvatarFallback>
                            {user?.name?.[0] || <User className="h-4 w-4" />}
                          </AvatarFallback>
                        </Avatar>
                      )}
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end" className="bg-gray-800 border-gray-700 text-gray-200">
                    <DropdownMenuSeparator className="bg-gray-700" />
                    <DropdownMenuItem 
                      onClick={handleLogout}
                      className="hover:bg-gray-700 hover:text-white focus:bg-gray-700 focus:text-white"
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
                  className="text-gray-300 hover:text-white hover:bg-gray-800/50"
                >
                  <Link to="/auth/login">登录</Link>
                </Button>
                <Button 
                  asChild
                  className="bg-indigo-600 hover:bg-indigo-700 text-white"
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