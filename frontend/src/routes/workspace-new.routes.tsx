import { lazy, Suspense } from "react";
import { RouteObject } from "react-router-dom";

// 懒加载组件
const WorkspaceLayout = lazy(() => import("@/layouts/WorkspaceLayout"));
const WorksPage = lazy(() => import("@/pages/workspace-new/WorksPage"));
const MaterialsPage = lazy(() => import("@/pages/workspace-new/MaterialsPage"));
const OutlinesPage = lazy(() => import("@/pages/workspace-new/OutlinesPage"));
const CharactersPage = lazy(
  () => import("@/pages/workspace-new/CharactersPage")
);
const WorldbuildingPage = lazy(
  () => import("@/pages/workspace-new/WorldbuildingPage")
);

// 用于包装懒加载路由的组件
const SuspenseWrapper = ({ children }: { children: React.ReactNode }) => (
  <Suspense fallback={<div className="p-4 text-center">加载中...</div>}>
    {children}
  </Suspense>
);

// 定义工作台路由
export const workspaceNewRoutes: RouteObject[] = [
  {
    path: "/workspace-new",
    element: (
      <SuspenseWrapper>
        <WorkspaceLayout />
      </SuspenseWrapper>
    ),
    children: [
      {
        index: true,
        element: (
          <SuspenseWrapper>
            <WorksPage />
          </SuspenseWrapper>
        ),
      },
      {
        path: "works",
        element: (
          <SuspenseWrapper>
            <WorksPage />
          </SuspenseWrapper>
        ),
      },
      {
        path: "materials",
        element: (
          <SuspenseWrapper>
            <MaterialsPage />
          </SuspenseWrapper>
        ),
      },
      {
        path: "outlines",
        element: (
          <SuspenseWrapper>
            <OutlinesPage />
          </SuspenseWrapper>
        ),
      },
      {
        path: "characters",
        element: (
          <SuspenseWrapper>
            <CharactersPage />
          </SuspenseWrapper>
        ),
      },
      {
        path: "worldbuilding",
        element: (
          <SuspenseWrapper>
            <WorldbuildingPage />
          </SuspenseWrapper>
        ),
      },
    ],
  },
];

export default workspaceNewRoutes;
