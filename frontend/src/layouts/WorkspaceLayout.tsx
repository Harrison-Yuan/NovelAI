import { Fragment } from "react";
import { Outlet, useNavigate } from "react-router-dom";
import { useAuthState } from "@/store";

export default function WorkspaceLayout() {
  const navigate = useNavigate();
  const { user } = useAuthState();

  return (
    <div className="min-h-screen bg-gray-900 text-white">
      {/* 主内容区域 */}
      <div className="flex-1 overflow-y-auto pt-16">
        <main className="container mx-auto px-4 py-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}