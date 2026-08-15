import { Outlet } from "react-router-dom";

export default function MainLayout() {
  return (
    <div className="min-h-screen bg-black text-ink-primary flex flex-col">
      {/* 主内容区域，为HeaderBar留出空间 */}
      <main className="flex-1 pt-16">
        <Outlet />
      </main>

      {/* Footer */}
      <footer className="border-t border-line-1 py-8">
        <div className="container mx-auto px-4">
          <p className="text-center text-sm text-ink-secondary">
            © 2024-2028 星图无疆{" "}
            <a href="/privacy" className="text-ink-secondary hover:text-white transition-colors duration-200">
              隐私政策
            </a>
            {" · "}
            <a href="/terms" className="text-ink-secondary hover:text-white transition-colors duration-200">
              服务条款
            </a>
            {" · "}
            <a
              href="https://beian.miit.gov.cn/"
              target="_blank"
              rel="noopener noreferrer"
              className="text-ink-secondary hover:text-white transition-colors duration-200"
            >
              蜀ICP备2024080778号-1
            </a>
          </p>
        </div>
      </footer>
    </div>
  );
}
