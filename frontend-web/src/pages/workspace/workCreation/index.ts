// 导出创作作品相关页面和路由
export { default as WorldbuildingPage } from './worldbuilding/WorldbuildingPage';
export { default as LogicCheckPage } from './logic-check/LogicCheckPage';
export { default as OptionalConfigPage } from './optional-config/OptionalConfigPage';

// 导出配置选项页面路由
export const workCreationRoutes = [
  {
    path: '/workspace/works/create/worldbuilding',
    component: 'WorldbuildingPage',
    title: '构建世界观'
  }
];

// 步骤配置
export const workCreationSteps = [
  {
    id: 'basic',
    title: '基础配置',
    description: '填写作品名称，选择小说类型和写作风格',
    path: '/workspace/works/create/basic'
  },
  {
    id: 'worldbuilding',
    title: '世界观构建',
    description: '基于创作概念，构建故事发生的世界和规则',
    path: '/workspace/works/create/worldbuilding'
  },
  {
    id: 'characters',
    title: '人物塑造',
    description: '创建主要角色设定和人物关系',
    path: '/workspace/works/create/characters'
  },
  {
    id: 'conflicts',
    title: '矛盾体系',
    description: '构建故事冲突框架和矛盾关系',
    path: '/workspace/works/create/conflicts'
  },
  {
    id: 'outline',
    title: '大纲架构',
    description: '设计故事结构框架和元大纲',
    path: '/workspace/works/create/outline'
  },
  {
    id: 'summary',
    title: '章节摘要',
    description: '基于元大纲生成各章节摘要',
    path: '/workspace/works/create/summary'
  },
  {
    id: 'detailed-outline',
    title: '章节细纲',
    description: '基于章节摘要生成详细场景细纲',
    path: '/workspace/works/create/detailed-outline'
  },
  {
    id: 'content',
    title: '正文内容',
    description: '基于章节细纲生成最终正文内容',
    path: '/workspace/works/create/content'
  },
  {
    id: 'logic-check',
    title: '逻辑检查',
    description: '检查故事逻辑完整性',
    path: '/workspace/works/create/logic-check'
  },
  {
    id: 'optional-config',
    title: '可选配置',
    description: '完善作品细节外设置',
    path: '/workspace/works/create/optional-config'
  }
];