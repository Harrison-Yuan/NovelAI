import { HomeIcon } from '@heroicons/react/24/outline';
import { BreadcrumbItem } from './Breadcrumb';

// 基础面包屑项
export const breadcrumbItems = {
  home: {
    label: '',
    path: '/workspace',
    icon: HomeIcon,
  },
  works: {
    label: '作品管理',
    path: '/workspace/works',
  },
  createWork: {
    label: '创建新作品',
    path: '/workspace/works/create',
  },
  editWork: {
    label: '编辑作品',
    isActive: true,
  },
  genre: {
    label: '类型设定',
    isActive: true,
  },
  worldbuilding: {
    label: '世界观构建',
    isActive: true,
  },
  outline: {
    label: '大纲架构',
    isActive: true,
  },
} as const;

// 预设的面包屑配置
export const breadcrumbConfigs = {
  // 创建新作品页面
  createWork: (): BreadcrumbItem[] => [
    breadcrumbItems.home,
    breadcrumbItems.works,
    { ...breadcrumbItems.createWork, isActive: true }
  ],

  // 编辑作品页面
  editWork: (): BreadcrumbItem[] => [
    breadcrumbItems.home,
    breadcrumbItems.works,
    breadcrumbItems.editWork
  ],

  // 类型设定页面
  genre: (): BreadcrumbItem[] => [
    breadcrumbItems.home,
    breadcrumbItems.works,
    breadcrumbItems.createWork,
    breadcrumbItems.genre
  ],

  // 世界观构建页面
  worldbuilding: (): BreadcrumbItem[] => [
    breadcrumbItems.home,
    breadcrumbItems.works,
    breadcrumbItems.createWork,
    breadcrumbItems.worldbuilding
  ],

  // 大纲架构页面
  outline: (): BreadcrumbItem[] => [
    breadcrumbItems.home,
    breadcrumbItems.works,
    breadcrumbItems.createWork,
    breadcrumbItems.outline
  ],

  // 自定义配置生成器
  custom: (items: BreadcrumbItem[]): BreadcrumbItem[] => items,
} as const;

// 工具函数：生成面包屑配置
export const createBreadcrumb = (type: keyof typeof breadcrumbConfigs, customItems?: BreadcrumbItem[]) => {
  if (type === 'custom' && customItems) {
    return breadcrumbConfigs.custom(customItems);
  }
  if (type === 'custom') {
    return [];
  }
  return (breadcrumbConfigs[type] as () => BreadcrumbItem[])();
}; 