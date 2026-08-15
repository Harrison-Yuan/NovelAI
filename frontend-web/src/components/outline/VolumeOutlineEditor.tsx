import React, { useState, useEffect } from 'react';
import {
  PlusIcon,
  PencilIcon,
  TrashIcon,
  ChevronUpIcon,
  ChevronDownIcon,
  DocumentArrowDownIcon,
  Bars3Icon
} from '@heroicons/react/24/outline';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { message } from '@/components/ui';

// 事件节点数据结构
export interface EventNode {
  id: string;
  title: string;
  description: string;
  order: number;
}

// 卷数据结构
export interface Volume {
  id: string;
  title: string;
  description: string;
  events: EventNode[];
  order: number;
}

// 大纲数据结构
export interface OutlineData {
  id: string;
  title: string;
  mainPlot: string;
  volumes: Volume[];
  createdAt: string;
  updatedAt: string;
}

// 组件属性
export interface VolumeOutlineEditorProps {
  outline: OutlineData;
  onSave: (outline: OutlineData) => void;
  onGenerate?: () => void;
  className?: string;
}

// 创建空的大纲数据
export const createEmptyOutline = (): OutlineData => ({
  id: `outline_${Date.now()}`,
  title: '新建大纲',
  mainPlot: '主线：主角从废柴到仙帝的逆袭。',
  volumes: [
    {
      id: `volume_${Date.now()}_1`,
      title: '第一卷',
      description: '开端阶段',
      order: 1,
      events: [
        {
          id: `event_${Date.now()}_1_1`,
          title: '家族测试受辱',
          description: '主角在家族测试中表现不佳，受到族人嘲笑',
          order: 1
        },
        {
          id: `event_${Date.now()}_1_2`,
          title: '觉醒系统',
          description: '意外觉醒神秘系统，获得逆天能力',
          order: 2
        },
        {
          id: `event_${Date.now()}_1_3`,
          title: '击杀仇敌',
          description: '利用新获得的力量击败曾经的敌人',
          order: 3
        },
        {
          id: `event_${Date.now()}_1_4`,
          title: '离开新手村',
          description: '告别家族，踏上更广阔的修炼之路',
          order: 4
        }
      ]
    },
    {
      id: `volume_${Date.now()}_2`,
      title: '第二卷',
      description: '发展阶段',
      order: 2,
      events: [
        {
          id: `event_${Date.now()}_2_1`,
          title: '加入宗门',
          description: '通过考核加入强大的修炼宗门',
          order: 1
        },
        {
          id: `event_${Date.now()}_2_2`,
          title: '秘境夺宝',
          description: '在秘境中获得珍贵的修炼资源',
          order: 2
        },
        {
          id: `event_${Date.now()}_2_3`,
          title: '结识女主',
          description: '遇到命中注定的伴侣，开启感情线',
          order: 3
        },
        {
          id: `event_${Date.now()}_2_4`,
          title: '揭露宗门阴谋',
          description: '发现宗门内部的黑暗秘密',
          order: 4
        }
      ]
    }
  ],
  createdAt: new Date().toISOString(),
  updatedAt: new Date().toISOString()
});

const VolumeOutlineEditor: React.FC<VolumeOutlineEditorProps> = ({
  outline,
  onSave,
  onGenerate,
  className = ''
}) => {
  const [currentOutline, setCurrentOutline] = useState<OutlineData>(outline);
  const [editingVolume, setEditingVolume] = useState<string | null>(null);
  const [editingEvent, setEditingEvent] = useState<string | null>(null);
  const [expandedVolumes, setExpandedVolumes] = useState<Set<string>>(new Set());

  useEffect(() => {
    setCurrentOutline(outline);
  }, [outline]);

  // 保存大纲
  const handleSave = () => {
    const updatedOutline = {
      ...currentOutline,
      updatedAt: new Date().toISOString()
    };
    setCurrentOutline(updatedOutline);
    onSave(updatedOutline);
    message.success('大纲保存成功');
  };

  // 移除添加新卷功能

  // 删除卷
  const deleteVolume = (volumeId: string) => {
    setCurrentOutline(prev => ({
      ...prev,
      volumes: prev.volumes.filter(v => v.id !== volumeId)
        .map((v, index) => ({ ...v, order: index + 1, title: `第${index + 1}卷` }))
    }));
  };

  // 添加事件节点
  const addEvent = (volumeId: string) => {
    const volume = currentOutline.volumes.find(v => v.id === volumeId);
    if (!volume) return;

    const newEvent: EventNode = {
      id: `event_${Date.now()}`,
      title: '新事件',
      description: '事件描述',
      order: volume.events.length + 1
    };

    setCurrentOutline(prev => ({
      ...prev,
      volumes: prev.volumes.map(v => 
        v.id === volumeId 
          ? { ...v, events: [...v.events, newEvent] }
          : v
      )
    }));
  };

  // 删除事件节点
  const deleteEvent = (volumeId: string, eventId: string) => {
    setCurrentOutline(prev => ({
      ...prev,
      volumes: prev.volumes.map(v => 
        v.id === volumeId 
          ? { 
              ...v, 
              events: v.events.filter(e => e.id !== eventId)
                .map((e, index) => ({ ...e, order: index + 1 }))
            }
          : v
      )
    }));
  };

  // 更新卷信息
  const updateVolume = (volumeId: string, field: keyof Volume, value: string) => {
    setCurrentOutline(prev => ({
      ...prev,
      volumes: prev.volumes.map(v => 
        v.id === volumeId ? { ...v, [field]: value } : v
      )
    }));
  };

  // 更新事件信息
  const updateEvent = (volumeId: string, eventId: string, field: keyof EventNode, value: string) => {
    setCurrentOutline(prev => ({
      ...prev,
      volumes: prev.volumes.map(v => 
        v.id === volumeId 
          ? {
              ...v,
              events: v.events.map(e => 
                e.id === eventId ? { ...e, [field]: value } : e
              )
            }
          : v
      )
    }));
  };

  // 移动卷的位置
  const moveVolume = (fromIndex: number, toIndex: number) => {
    const newVolumes = Array.from(currentOutline.volumes);
    const [movedVolume] = newVolumes.splice(fromIndex, 1);
    newVolumes.splice(toIndex, 0, movedVolume);
    
    // 重新排序
    const reorderedVolumes = newVolumes.map((v, index) => ({
      ...v,
      order: index + 1,
      title: v.title.replace(/第\d+卷/, `第${index + 1}卷`)
    }));

    setCurrentOutline(prev => ({
      ...prev,
      volumes: reorderedVolumes
    }));
  };

  // 移动事件的位置
  const moveEvent = (volumeId: string, fromIndex: number, toIndex: number) => {
    const volume = currentOutline.volumes.find(v => v.id === volumeId);
    if (!volume) return;

    const newEvents = Array.from(volume.events);
    const [movedEvent] = newEvents.splice(fromIndex, 1);
    newEvents.splice(toIndex, 0, movedEvent);
    
    // 重新排序
    const reorderedEvents = newEvents.map((e, index) => ({
      ...e,
      order: index + 1
    }));

    setCurrentOutline(prev => ({
      ...prev,
      volumes: prev.volumes.map(v => 
        v.id === volumeId ? { ...v, events: reorderedEvents } : v
      )
    }));
  };

  // 切换卷的展开状态
  const toggleVolumeExpanded = (volumeId: string) => {
    setExpandedVolumes(prev => {
      const newSet = new Set(prev);
      if (newSet.has(volumeId)) {
        newSet.delete(volumeId);
      } else {
        newSet.add(volumeId);
      }
      return newSet;
    });
  };

  return (
    <div className={`bg-gradient-to-br from-white to-gray-50 rounded-xl shadow-lg border border-gray-200 overflow-hidden ${className}`}>
      {/* 头部 */}
      <div className="bg-gradient-to-r from-indigo-600 to-purple-600 p-6">
        <div className="flex items-center justify-between">
          <div className="flex-1">
            <Input
              value={currentOutline.title}
              onChange={(e) => setCurrentOutline(prev => ({ ...prev, title: e.target.value }))}
              className="text-2xl font-bold border-none p-0 focus:ring-0 bg-transparent text-white placeholder-indigo-200"
              placeholder="大纲标题"
            />
            <Input
              value={currentOutline.mainPlot}
              onChange={(e) => setCurrentOutline(prev => ({ ...prev, mainPlot: e.target.value }))}
              className="mt-3 text-indigo-100 border-none p-0 focus:ring-0 bg-transparent placeholder-indigo-300"
              placeholder="主线剧情描述"
            />
          </div>
          <div className="flex items-center space-x-3">
            {onGenerate && (
              <Button
                onClick={onGenerate}
                className="bg-white/20 hover:bg-white/30 text-white border-white/30 backdrop-blur-sm transition-all duration-200"
              >
                <PlusIcon className="w-4 h-4 mr-2" />
                <span>AI生成</span>
              </Button>
            )}
            <Button
              onClick={handleSave}
              className="bg-white text-indigo-600 hover:bg-gray-50 font-medium transition-all duration-200 shadow-lg"
            >
              <DocumentArrowDownIcon className="w-4 h-4 mr-2" />
              <span>保存大纲</span>
            </Button>
          </div>
        </div>
      </div>

      {/* 大纲内容 */}
      <div className="p-8">
        <div className="space-y-8">
          {currentOutline.volumes.map((volume, volumeIndex) => (
            <div
              key={volume.id}
              className="bg-white rounded-2xl shadow-md border border-gray-100 overflow-hidden hover:shadow-lg transition-all duration-300"
            >
              {/* 卷标题栏 */}
              <div className="bg-gradient-to-r from-gray-50 to-white p-6 border-b border-gray-100">
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-4 flex-1">
                    <div className="flex items-center space-x-2 bg-white rounded-lg p-2 shadow-sm">
                      <Button
                        onClick={() => volumeIndex > 0 && moveVolume(volumeIndex, volumeIndex - 1)}
                        disabled={volumeIndex === 0}
                        variant="ghost"
                        size="sm"
                        className="p-1.5 h-auto hover:bg-indigo-50 disabled:opacity-30"
                      >
                        <ChevronUpIcon className="w-4 h-4 text-indigo-600" />
                      </Button>
                      <div className="w-px h-4 bg-gray-200"></div>
                      <Button
                        onClick={() => volumeIndex < currentOutline.volumes.length - 1 && moveVolume(volumeIndex, volumeIndex + 1)}
                        disabled={volumeIndex === currentOutline.volumes.length - 1}
                        variant="ghost"
                        size="sm"
                        className="p-1.5 h-auto hover:bg-indigo-50 disabled:opacity-30"
                      >
                        <ChevronDownIcon className="w-4 h-4 text-indigo-600" />
                      </Button>
                    </div>
                              
                    {editingVolume === volume.id ? (
                      <div className="flex-1 space-y-3">
                        <Input
                          value={volume.title}
                          onChange={(e) => updateVolume(volume.id, 'title', e.target.value)}
                          onBlur={() => setEditingVolume(null)}
                          onKeyPress={(e) => e.key === 'Enter' && setEditingVolume(null)}
                          className="text-xl font-bold border-2 border-indigo-200 focus:border-indigo-400 rounded-lg"
                          autoFocus
                        />
                        <Input
                          value={volume.description}
                          onChange={(e) => updateVolume(volume.id, 'description', e.target.value)}
                          placeholder="卷描述"
                          className="text-gray-600 border-2 border-gray-200 focus:border-indigo-400 rounded-lg"
                        />
                      </div>
                    ) : (
                      <div className="flex-1 group" onClick={() => setEditingVolume(volume.id)}>
                        <div className="flex items-center space-x-3">
                          <div className="w-3 h-3 bg-gradient-to-r from-indigo-500 to-purple-500 rounded-full"></div>
                          <h3 className="text-xl font-bold text-gray-800 cursor-pointer group-hover:text-indigo-600 transition-colors duration-200">
                            {volume.title}
                          </h3>
                        </div>
                        <p className="text-gray-600 cursor-pointer group-hover:text-gray-800 transition-colors duration-200 mt-2 ml-6">
                          {volume.description}
                        </p>
                      </div>
                    )}
                  </div>
                  
                  <div className="flex items-center space-x-3">
                    <Button
                      onClick={() => addEvent(volume.id)}
                      className="bg-gradient-to-r from-green-500 to-emerald-500 hover:from-green-600 hover:to-emerald-600 text-white shadow-md hover:shadow-lg transition-all duration-200 rounded-lg px-4 py-2"
                      size="sm"
                    >
                      <PlusIcon className="w-4 h-4 mr-2" />
                      <span>添加事件</span>
                    </Button>
                    
                    <div className="flex items-center bg-white rounded-lg shadow-sm border border-gray-200">
                      <Button
                        onClick={() => toggleVolumeExpanded(volume.id)}
                        variant="ghost"
                        size="sm"
                        className="hover:bg-gray-50 rounded-l-lg"
                      >
                        {expandedVolumes.has(volume.id) ? (
                          <ChevronUpIcon className="w-4 h-4 text-gray-600" />
                        ) : (
                          <ChevronDownIcon className="w-4 h-4 text-gray-600" />
                        )}
                      </Button>
                      
                      <div className="w-px h-6 bg-gray-200"></div>
                      
                      <Button
                        onClick={() => setEditingVolume(volume.id)}
                        variant="ghost"
                        size="sm"
                        className="hover:bg-blue-50 text-blue-600"
                      >
                        <PencilIcon className="w-4 h-4" />
                      </Button>
                      
                      <div className="w-px h-6 bg-gray-200"></div>
                      
                      <Button
                        onClick={() => deleteVolume(volume.id)}
                        variant="ghost"
                        size="sm"
                        className="text-red-500 hover:text-red-700 hover:bg-red-50 rounded-r-lg"
                      >
                        <TrashIcon className="w-4 h-4" />
                      </Button>
                    </div>
                  </div>
                </div>
              </div>

              {/* 事件节点区域 */}
              {(!expandedVolumes.has(volume.id) || expandedVolumes.size === 0) && (
                <div className="p-6 bg-gradient-to-r from-gray-50 to-white">
                  <div className="flex space-x-6 overflow-x-auto pb-4 scrollbar-thin scrollbar-thumb-gray-300 scrollbar-track-gray-100">
                    {volume.events.map((event, eventIndex) => (
                      <div
                        key={event.id}
                        className="min-w-[280px] max-w-[320px] bg-white border border-gray-200 rounded-xl cursor-pointer transition-all duration-300 shadow-md hover:shadow-xl hover:-translate-y-1 relative group overflow-hidden"
                      >
                        {/* 渐变顶部条 */}
                        <div className="h-1 bg-gradient-to-r from-indigo-500 via-purple-500 to-pink-500"></div>
                        
                        {/* 事件移动按钮 */}
                        <div className="absolute -top-3 left-1/2 transform -translate-x-1/2 opacity-0 group-hover:opacity-100 transition-all duration-200 flex space-x-2 z-10">
                          <Button
                            onClick={() => eventIndex > 0 && moveEvent(volume.id, eventIndex, eventIndex - 1)}
                            disabled={eventIndex === 0}
                            variant="ghost"
                            size="sm"
                            className="p-2 h-auto bg-white border border-gray-200 shadow-lg rounded-full hover:bg-indigo-50 disabled:opacity-30"
                          >
                            <ChevronUpIcon className="w-3 h-3 rotate-[-90deg] text-indigo-600" />
                          </Button>
                          <Button
                            onClick={() => eventIndex < volume.events.length - 1 && moveEvent(volume.id, eventIndex, eventIndex + 1)}
                            disabled={eventIndex === volume.events.length - 1}
                            variant="ghost"
                            size="sm"
                            className="p-2 h-auto bg-white border border-gray-200 shadow-lg rounded-full hover:bg-indigo-50 disabled:opacity-30"
                          >
                            <ChevronDownIcon className="w-3 h-3 rotate-90 text-indigo-600" />
                          </Button>
                        </div>
                        
                        {/* 事件内容 */}
                        <div className="p-5">
                          {editingEvent === event.id ? (
                            <div className="space-y-3">
                              <Input
                                value={event.title}
                                onChange={(e) => updateEvent(volume.id, event.id, 'title', e.target.value)}
                                onBlur={() => setEditingEvent(null)}
                                onKeyPress={(e) => e.key === 'Enter' && setEditingEvent(null)}
                                className="font-semibold text-lg border-2 border-indigo-200 focus:border-indigo-400 rounded-lg"
                                autoFocus
                              />
                              <textarea
                                value={event.description}
                                onChange={(e) => updateEvent(volume.id, event.id, 'description', e.target.value)}
                                className="w-full text-gray-600 border-2 border-gray-200 focus:border-indigo-400 rounded-lg p-3 resize-none"
                                rows={4}
                                placeholder="事件描述"
                              />
                            </div>
                          ) : (
                            <div onClick={() => setEditingEvent(event.id)} className="group/event">
                              <div className="flex items-start justify-between mb-3">
                                <div className="flex items-center space-x-2 flex-1">
                                  <div className="w-2 h-2 bg-gradient-to-r from-indigo-400 to-purple-400 rounded-full flex-shrink-0 mt-1"></div>
                                  <h4 className="font-semibold text-gray-800 group-hover/event:text-indigo-600 transition-colors duration-200 leading-tight">
                                    {event.title}
                                  </h4>
                                </div>
                                <Button
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    deleteEvent(volume.id, event.id);
                                  }}
                                  variant="ghost"
                                  size="sm"
                                  className="text-red-400 hover:text-red-600 hover:bg-red-50 p-1.5 h-auto rounded-full opacity-0 group-hover:opacity-100 transition-all duration-200"
                                >
                                  <TrashIcon className="w-4 h-4" />
                                </Button>
                              </div>
                              <p className="text-sm text-gray-600 group-hover/event:text-gray-800 transition-colors duration-200 leading-relaxed">
                                {event.description}
                              </p>
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ))}
          
          {/* 移除添加新卷按钮 */}
        </div>
      </div>
    </div>
  );
};

export default VolumeOutlineEditor;