/**
 * 世界设定管理面板（全新模块 - 使用世界圣经 API）
 * 
 * 功能：
 * 1. 力量体系管理
 * 2. 地点管理
 * 3. 组织管理
 * 4. 概念管理
 */

import { useState, useEffect } from 'react'
import { Plus, Zap, MapPin, Users, BookOpen } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { worldbuildingApi } from '@/api/world-bible.api'

interface WorldbuildingPanelProps {
  projectPath: string
}

export function WorldbuildingPanel({ projectPath }: WorldbuildingPanelProps) {
  const [worldbuilding, setWorldbuilding] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [activeTab, setActiveTab] = useState('power-systems')

  // 加载世界设定
  const loadWorldbuilding = async () => {
    try {
      setLoading(true)
      const response = await worldbuildingApi.getWorldbuilding(projectPath)
      setWorldbuilding(response.data)
      console.log('✅ 加载世界设定成功')
    } catch (error) {
      console.error('❌ 加载世界设定失败:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectPath) {
      loadWorldbuilding()
    }
  }, [projectPath])

  if (loading) {
    return (
      <div className="w-[500px] bg-white border-l border-gray-200 flex items-center justify-center h-full">
        <div className="text-sm text-gray-500">加载中...</div>
      </div>
    )
  }

  return (
    <div className="w-[500px] bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none p-4 border-b border-gray-200">
        <h2 className="text-lg font-semibold mb-3">世界设定</h2>
        
        {/* 标签页 */}
        <Tabs value={activeTab} onValueChange={setActiveTab}>
          <TabsList className="grid w-full grid-cols-4">
            <TabsTrigger value="power-systems" className="text-xs">
              <Zap className="h-3 w-3 mr-1" />
              力量
            </TabsTrigger>
            <TabsTrigger value="locations" className="text-xs">
              <MapPin className="h-3 w-3 mr-1" />
              地点
            </TabsTrigger>
            <TabsTrigger value="organizations" className="text-xs">
              <Users className="h-3 w-3 mr-1" />
              组织
            </TabsTrigger>
            <TabsTrigger value="concepts" className="text-xs">
              <BookOpen className="h-3 w-3 mr-1" />
              概念
            </TabsTrigger>
          </TabsList>
        </Tabs>
      </div>

      {/* 内容区域 */}
      <ScrollArea className="flex-1 p-4">
        {/* 力量体系 */}
        {activeTab === 'power-systems' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-semibold">力量体系</h3>
              <Button size="sm">
                <Plus className="h-3 w-3 mr-1" />
                新建
              </Button>
            </div>
            
            {!worldbuilding?.power_systems || worldbuilding.power_systems.length === 0 ? (
              <div className="text-center text-sm text-gray-500 py-8">
                暂无力量体系
              </div>
            ) : (
              <div className="space-y-3">
                {worldbuilding.power_systems.map((ps: any) => (
                  <div key={ps.id} className="p-4 border rounded-lg">
                    <div className="flex items-start justify-between mb-2">
                      <div>
                        <h4 className="font-medium">{ps.name}</h4>
                        <p className="text-xs text-gray-500">{ps.type}</p>
                      </div>
                    </div>
                    <p className="text-sm text-gray-600 mb-3">{ps.description}</p>
                    
                    {ps.levels && ps.levels.length > 0 && (
                      <div className="space-y-1">
                        <div className="text-xs font-medium text-gray-700">等级：</div>
                        {ps.levels.map((level: any, index: number) => (
                          <div key={index} className="text-xs pl-3 border-l-2 border-blue-200">
                            <span className="font-medium">{level.name}</span>
                            {level.description && (
                              <span className="text-gray-500"> - {level.description}</span>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* 地点 */}
        {activeTab === 'locations' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-semibold">地点</h3>
              <Button size="sm">
                <Plus className="h-3 w-3 mr-1" />
                新建
              </Button>
            </div>
            
            {!worldbuilding?.locations || worldbuilding.locations.length === 0 ? (
              <div className="text-center text-sm text-gray-500 py-8">
                暂无地点
              </div>
            ) : (
              <div className="space-y-3">
                {worldbuilding.locations.map((loc: any) => (
                  <div key={loc.id} className="p-4 border rounded-lg">
                    <div className="flex items-start justify-between mb-2">
                      <div>
                        <h4 className="font-medium">{loc.name}</h4>
                        <p className="text-xs text-gray-500">{loc.type}</p>
                      </div>
                    </div>
                    <p className="text-sm text-gray-600">{loc.description}</p>
                    {loc.parent && (
                      <p className="text-xs text-gray-500 mt-2">
                        位于: {loc.parent}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* 组织 */}
        {activeTab === 'organizations' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-semibold">组织</h3>
              <Button size="sm">
                <Plus className="h-3 w-3 mr-1" />
                新建
              </Button>
            </div>
            
            {!worldbuilding?.organizations || worldbuilding.organizations.length === 0 ? (
              <div className="text-center text-sm text-gray-500 py-8">
                暂无组织
              </div>
            ) : (
              <div className="space-y-3">
                {worldbuilding.organizations.map((org: any) => (
                  <div key={org.id} className="p-4 border rounded-lg">
                    <div className="flex items-start justify-between mb-2">
                      <div>
                        <h4 className="font-medium">{org.name}</h4>
                        <p className="text-xs text-gray-500">{org.type}</p>
                      </div>
                    </div>
                    <p className="text-sm text-gray-600">{org.description}</p>
                    {org.leader && (
                      <p className="text-xs text-gray-500 mt-2">
                        领导者: {org.leader}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* 概念 */}
        {activeTab === 'concepts' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-semibold">概念</h3>
              <Button size="sm">
                <Plus className="h-3 w-3 mr-1" />
                新建
              </Button>
            </div>
            
            {!worldbuilding?.concepts || worldbuilding.concepts.length === 0 ? (
              <div className="text-center text-sm text-gray-500 py-8">
                暂无概念
              </div>
            ) : (
              <div className="space-y-3">
                {worldbuilding.concepts.map((concept: any) => (
                  <div key={concept.id} className="p-4 border rounded-lg">
                    <div className="flex items-start justify-between mb-2">
                      <div>
                        <h4 className="font-medium">{concept.name}</h4>
                        <p className="text-xs text-gray-500">{concept.category}</p>
                      </div>
                    </div>
                    <p className="text-sm text-gray-600">{concept.description}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </ScrollArea>
    </div>
  )
}
