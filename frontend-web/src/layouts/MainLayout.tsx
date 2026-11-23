import { Outlet } from "react-router-dom";
import { Link } from "react-router-dom";
import { LEGAL_ENTITY, LEGAL_ROUTES } from "@/legal/siteLegal";

export default function MainLayout() {
  return (
    <div className="min-h-screen text-ink-primary flex flex-col">
      {/* 主内容区域，为HeaderBar留出空间 */}
      <main className="flex-1 pt-16">
        <Outlet />
      </main>

      {/* Footer */}
      <footer className="border-t border-line-1 py-8">
        <div className="container mx-auto px-4">
          <p className="text-center text-sm text-ink-secondary">
            © {LEGAL_ENTITY.copyrightYears} {LEGAL_ENTITY.name}{" "}
            <Link to={LEGAL_ROUTES.privacy} className="text-ink-secondary hover:text-white transition-colors duration-200">
              隐私政策
            </Link>
            {" · "}
            <Link to={LEGAL_ROUTES.terms} className="text-ink-secondary hover:text-white transition-colors duration-200">
              服务条款
            </Link>
            {" · "}
            <a
              href={LEGAL_ENTITY.icp.queryUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="text-ink-secondary hover:text-white transition-colors duration-200"
            >
              {LEGAL_ENTITY.icp.number}
            </a>
          </p>
        </div>
      </footer>
    </div>
  );
}
