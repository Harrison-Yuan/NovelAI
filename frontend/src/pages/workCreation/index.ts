// 导出创作作品相关页面和路由
export { default as GenrePage } from './genre/GenrePage';
export { default as WorldbuildingPage } from './worldbuilding/WorldbuildingPage';

// 导出配置选项页面路由
export const workCreationRoutes = [
  {
    path: '/workspace/works/create/genre',
    component: 'GenrePage',
    title: '选择小说类型与风格'
  },
  {
    path: '/workspace/works/create/worldbuilding',
    component: 'WorldbuildingPage',
    title: '构建世界观'
  }
];

// 步骤配置
export const workCreationSteps = [
  {
    id: 'genre',
    title: '类型与主题',
    description: '填写作品名称，选择小说类型和写作风格',
    path: '/workspace/works/create/genre'
  },
  {
    id: 'worldbuilding',
    title: '世界观构建',
    description: '基于创作概念，构建故事发生的世界和规则',
    path: '/workspace/works/create/worldbuilding'
  }
]; 