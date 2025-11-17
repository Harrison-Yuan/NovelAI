import { useState, useEffect } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { X, Sparkles } from 'lucide-react'
import { CreateWorkDialog } from '@/components/dialogs/CreateWorkDialog'
import { UserMenu } from '@/components/layout/UserMenu'
import { outlineTemplates } from '@/data/outlineTemplates'

// 标签配置：定义每个标签对应的视图
const TAB_CONFIG = [
  {
    id: 'dashboard',
    title: 'AI作家助手',
    closable: false,
    views: ['dashboard'],  // 对应的视图
    targetView: 'dashboard',  // 点击时跳转的视图
  },
  {
    id: 'list',
    title: '作品列表',
    closable: true,
    views: ['list'],
    targetView: 'list',
  },
  {
    id: 'templates',
    title: '模版中心',
    closable: true,
    views: ['outline-templates'],  // 只对应模版列表页
    targetView: 'outline-templates',
  },
]

export function TabBar() {
  const { currentView, setCurrentView, openedNovels, currentNovel, setCurrentNovel, closeNovel, loadVolumesAndChapters, currentTemplateId } = useNovelStore()
  const [createDialogOpen, setCreateDialogOpen] = useState(false)
  const [openedTabs, setOpenedTabs] = useState<Set<string>>(new Set())
  const [openedTemplates, setOpenedTemplates] = useState<Set<string>>(new Set())

  // 自动识别当前视图并添加对应标签
  useEffect(() => {
    TAB_CONFIG.forEach(config => {
      if (config.closable && config.views.includes(currentView) && !openedTabs.has(config.id)) {
        setOpenedTabs(prev => new Set(prev).add(config.id))
      }
    })
    
    // 模版详情页：记录打开的模版
    if (currentView === 'outline-detail' && currentTemplateId && !openedTemplates.has(currentTemplateId)) {
      setOpenedTemplates(prev => new Set(prev).add(currentTemplateId))
    }
  }, [currentView, openedTabs, currentTemplateId, openedTemplates])

  // 构建标签列表
  const tabs: Array<{ id: string; title: string; closable: boolean }> = []

  // 添加配置的标签
  TAB_CONFIG.forEach(config => {
    const shouldShow = !config.closable || config.views.includes(currentView) || openedTabs.has(config.id)
    if (shouldShow) {
      tabs.push({
        id: config.id,
        title: config.title,
        closable: config.closable,
      })
    }
  })

  // 添加模版详情标签
  openedTemplates.forEach(templateId => {
    const template = outlineTemplates.find(t => t.id === templateId)
    if (template) {
      tabs.push({ id: `template-${templateId}`, title: template.name, closable: true })
    }
  })

  // 添加作品标签
  openedNovels.forEach(novel => {
    tabs.push({ id: novel.id, title: novel.title, closable: true })
  })

  // 当前激活的标签：自动识别
  const getActiveTabId = () => {
    // 检查配置的标签
    for (const config of TAB_CONFIG) {
      if (config.views.includes(currentView)) {
        return config.id
      }
    }
    // 检查模版详情标签
    if (currentView === 'outline-detail' && currentTemplateId) {
      return `template-${currentTemplateId}`
    }
    // 检查作品标签
    if (currentNovel) return currentNovel.id
    return 'dashboard'
  }

  const activeTabId = getActiveTabId()

  // 点击标签
  const handleTabClick = async (tabId: string) => {
    // 检查是否是配置的标签
    const config = TAB_CONFIG.find(c => c.id === tabId)
    if (config) {
      setCurrentNovel(null)
      setCurrentView(config.targetView as any)
    } else if (tabId.startsWith('template-')) {
      // 模版详情标签
      const templateId = tabId.replace('template-', '')
      setCurrentNovel(null)
      setCurrentView('outline-detail', templateId)
    } else {
      // 作品标签
      const novel = openedNovels.find(n => n.id === tabId)
      if (novel) {
        setCurrentNovel(novel)
        await loadVolumesAndChapters(novel.id)
      }
    }
  }

  // 关闭标签
  const handleCloseTab = (tabId: string, e: React.MouseEvent) => {
    e.stopPropagation()
    
    // 检查是否是配置的标签
    const config = TAB_CONFIG.find(c => c.id === tabId)
    if (config && config.closable) {
      setOpenedTabs(prev => {
        const newSet = new Set(prev)
        newSet.delete(tabId)
        return newSet
      })
      setCurrentView('dashboard')
    } else if (tabId.startsWith('template-')) {
      // 模版详情标签
      const templateId = tabId.replace('template-', '')
      setOpenedTemplates(prev => {
        const newSet = new Set(prev)
        newSet.delete(templateId)
        return newSet
      })
      setCurrentView('dashboard')
    } else {
      // 作品标签
      closeNovel(tabId)
    }
  }

  return (
    <>
      <div 
        className="h-10 bg-[#e5e5e5] border-b border-gray-300 flex items-center justify-between px-2"
        style={{ 
          WebkitAppRegion: 'drag',
          paddingLeft: '70px'
        } as any}
      >
        {/* 标签列表 */}
        <div className="flex items-center gap-1">
          {tabs.map((tab) => {
            const isActive = activeTabId === tab.id
            return (
              <div
                key={tab.id}
                onClick={() => handleTabClick(tab.id)}
                className={`
                  flex items-center gap-2 px-3 h-7 rounded-md cursor-pointer text-xs
                  ${isActive 
                    ? 'bg-white text-gray-900 shadow-sm' 
                    : 'bg-transparent text-gray-600 hover:bg-gray-200'
                  }
                `}
                style={{ WebkitAppRegion: 'no-drag' } as any}
              >
                {tab.id === 'dashboard' && <Sparkles className="w-3.5 h-3.5" />}
                <span className="font-medium">{tab.title}</span>
                {tab.closable && (
                  <button
                    onClick={(e) => handleCloseTab(tab.id, e)}
                    className="ml-1 hover:bg-gray-300 rounded p-0.5"
                  >
                    <X className="w-3 h-3" />
                  </button>
                )}
              </div>
            )
          })}
        </div>

        {/* 用户菜单 */}
        <div style={{ WebkitAppRegion: 'no-drag' } as any}>
          <UserMenu />
        </div>
      </div>

      <CreateWorkDialog open={createDialogOpen} onOpenChange={setCreateDialogOpen} />
    </>
  )
}
