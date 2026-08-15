import React, { useState, useRef } from 'react';
import {
  PlusIcon,
  PencilIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  EllipsisVerticalIcon,
  TrashIcon,
  DocumentDuplicateIcon,
  FolderIcon,
  FolderOpenIcon,
  ArrowUpIcon,
  ArrowDownIcon,
  ArrowRightIcon
} from '@heroicons/react/24/outline';
import { CheckIcon, XMarkIcon } from '@heroicons/react/24/solid';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';

// 节点数据类型
interface OutlineNode {
  id: string;
  title: string;
  content: string;
  timestamp: number; // 时间戳，用于排序
  groupId?: string; // 所属分组ID
  order: number; // 在分组内的顺序
}

// 分组数据类型
interface OutlineGroup {
  id: string;
  name: string;
  color: string;
  collapsed: boolean;
  nodeIds: string[];
}

// 组件属性
interface OutlineTimelineProps {
  nodes?: OutlineNode[];
  groups?: OutlineGroup[];
  onNodesChange?: (nodes: OutlineNode[]) => void;
  onGroupsChange?: (groups: OutlineGroup[]) => void;
  className?: string;
}

const OutlineTimeline: React.FC<OutlineTimelineProps> = ({
  nodes = [],
  groups = [],
  onNodesChange,
  onGroupsChange,
  className = ''
}) => {
  const [editingNodeId, setEditingNodeId] = useState<string | null>(null);
  const [editingGroupId, setEditingGroupId] = useState<string | null>(null);
  const [showNodeMenu, setShowNodeMenu] = useState<string | null>(null);
  const [showMoveMenu, setShowMoveMenu] = useState<string | null>(null);
  const [draggedNodeId, setDraggedNodeId] = useState<string | null>(null);
  const [newNodeTitle, setNewNodeTitle] = useState('');
  const [newNodeContent, setNewNodeContent] = useState('');
  const [newGroupName, setNewGroupName] = useState('');
  const editInputRef = useRef<HTMLInputElement>(null);
  const contentTextareaRef = useRef<HTMLTextAreaElement>(null);

  // 按时间排序节点（时间晚的在上面）
  const sortedNodes = [...nodes].sort((a, b) => b.timestamp - a.timestamp);

  // 获取分组的节点
  const getGroupNodes = (groupId: string) => {
    const group = groups.find(g => g.id === groupId);
    if (!group) return [];
    return group.nodeIds
      .map(nodeId => nodes.find(n => n.id === nodeId))
      .filter(Boolean) as OutlineNode[];
  };

  // 获取未分组的节点
  const ungroupedNodes = sortedNodes.filter(node => !node.groupId);

  // 创建新节点
  const createNode = (insertAfterNodeId?: string, groupId?: string, insertBefore = false) => {
    let order = 0;
    
    if (insertAfterNodeId) {
      order = getInsertOrder(insertAfterNodeId, insertBefore);
    } else if (groupId) {
      // 在分组中创建节点，获取该分组中最大的order值
      const groupNodes = nodes.filter(n => n.groupId === groupId);
      order = groupNodes.length > 0 ? Math.max(...groupNodes.map(n => n.order)) + 1 : 0;
    } else {
      // 在未分组中创建节点，获取所有未分组节点的最大order值
      const ungroupedNodes = nodes.filter(n => !n.groupId);
      order = ungroupedNodes.length > 0 ? Math.max(...ungroupedNodes.map(n => n.order)) + 1 : 0;
    }

    const newNode: OutlineNode = {
      id: `node_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`,
      title: '新章节',
      content: '章节内容描述...',
      timestamp: Date.now(),
      groupId,
      order
    };

    const updatedNodes = [...nodes, newNode];
    onNodesChange?.(updatedNodes);
    
    // 如果是在分组中创建节点，需要更新分组的nodeIds
    if (groupId) {
      const updatedGroups = groups.map(g => 
        g.id === groupId ? { ...g, nodeIds: [...g.nodeIds, newNode.id] } : g
      );
      onGroupsChange?.(updatedGroups);
    }
    
    setEditingNodeId(newNode.id);
    setNewNodeTitle(newNode.title);
    setNewNodeContent(newNode.content);
  };

  // 获取插入位置的顺序
  const getInsertOrder = (targetNodeId: string, insertBefore = false): number => {
    const targetNode = nodes.find(n => n.id === targetNodeId);
    if (!targetNode) return 0;
    
    const sameGroupNodes = nodes.filter(n => n.groupId === targetNode.groupId);
    const targetIndex = sameGroupNodes.findIndex(n => n.id === targetNodeId);
    
    if (insertBefore) {
      if (targetIndex === 0) {
        return targetNode.order - 1;
      } else {
        const prevNode = sameGroupNodes[targetIndex - 1];
        return (prevNode.order + targetNode.order) / 2;
      }
    } else {
      if (targetIndex === sameGroupNodes.length - 1) {
        return targetNode.order + 1;
      } else {
        const nextNode = sameGroupNodes[targetIndex + 1];
        return (targetNode.order + nextNode.order) / 2;
      }
    }
  };

  // 更新节点
  const updateNode = (nodeId: string, updates: Partial<OutlineNode>) => {
    const updatedNodes = nodes.map(node => 
      node.id === nodeId ? { ...node, ...updates } : node
    );
    onNodesChange?.(updatedNodes);
  };

  // 删除节点
  const deleteNode = (nodeId: string) => {
    const updatedNodes = nodes.filter(node => node.id !== nodeId);
    onNodesChange?.(updatedNodes);
  };

  // 创建分组
  const createGroup = () => {
    const colors = ['blue', 'green', 'purple', 'orange', 'pink', 'indigo'];
    const newGroup: OutlineGroup = {
      id: `group_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`,
      name: '新分组',
      color: colors[Math.floor(Math.random() * colors.length)],
      collapsed: false,
      nodeIds: []
    };

    const updatedGroups = [...groups, newGroup];
    onGroupsChange?.(updatedGroups);
    setEditingGroupId(newGroup.id);
  };

  // 更新分组
  const updateGroup = (groupId: string, updates: Partial<OutlineGroup>) => {
    const updatedGroups = groups.map(group => 
      group.id === groupId ? { ...group, ...updates } : group
    );
    onGroupsChange?.(updatedGroups);
  };

  // 删除分组
  const deleteGroup = (groupId: string) => {
    // 将分组内的节点移出分组
    const updatedNodes = nodes.map(node => 
      node.groupId === groupId ? { ...node, groupId: undefined } : node
    );
    const updatedGroups = groups.filter(group => group.id !== groupId);
    
    onNodesChange?.(updatedNodes);
    onGroupsChange?.(updatedGroups);
  };

  // 将节点移动到分组
  const moveNodeToGroup = (nodeId: string, targetGroupId?: string) => {
    const node = nodes.find(n => n.id === nodeId);
    if (!node) return;

    // 获取目标分组中节点的最大order值
    const targetGroupNodes = nodes.filter(n => n.groupId === targetGroupId);
    const maxOrder = targetGroupNodes.length > 0 ? Math.max(...targetGroupNodes.map(n => n.order)) : 0;

    // 更新节点的分组和order
    const updatedNodes = nodes.map(n => 
      n.id === nodeId ? { ...n, groupId: targetGroupId, order: maxOrder + 1 } : n
    );
    
    // 更新分组的nodeIds
    let updatedGroups = [...groups];
    
    // 从原分组中移除
    if (node.groupId) {
      updatedGroups = updatedGroups.map(g => 
        g.id === node.groupId ? { ...g, nodeIds: g.nodeIds.filter(id => id !== nodeId) } : g
      );
    }
    
    // 添加到新分组
    if (targetGroupId) {
      updatedGroups = updatedGroups.map(g => 
        g.id === targetGroupId ? { ...g, nodeIds: [...g.nodeIds.filter(id => id !== nodeId), nodeId] } : g
      );
    }
    
    onNodesChange?.(updatedNodes);
    onGroupsChange?.(updatedGroups);
    setShowMoveMenu(null);
    setShowNodeMenu(null);
  };

  // 拖拽处理
  const handleDragStart = (e: React.DragEvent, nodeId: string) => {
    setDraggedNodeId(nodeId);
    e.dataTransfer.effectAllowed = 'move';
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
  };

  const handleDrop = (e: React.DragEvent, targetNodeId: string) => {
    e.preventDefault();
    if (!draggedNodeId || draggedNodeId === targetNodeId) return;

    const draggedNode = nodes.find(n => n.id === draggedNodeId);
    const targetNode = nodes.find(n => n.id === targetNodeId);
    
    if (!draggedNode || !targetNode) return;

    // 只允许在同一分组内拖拽排序
    if (draggedNode.groupId !== targetNode.groupId) return;

    // 获取同一分组的所有节点并按order排序
    const sameGroupNodes = nodes.filter(n => n.groupId === targetNode.groupId).sort((a, b) => a.order - b.order);
    const draggedIndex = sameGroupNodes.findIndex(n => n.id === draggedNodeId);
    const targetIndex = sameGroupNodes.findIndex(n => n.id === targetNodeId);
    
    if (draggedIndex === -1 || targetIndex === -1 || draggedIndex === targetIndex) return;

    // 创建新的排序数组
    const reorderedNodes = [...sameGroupNodes];
    const [draggedItem] = reorderedNodes.splice(draggedIndex, 1);
    reorderedNodes.splice(targetIndex, 0, draggedItem);
    
    // 重新分配order值
    const updatedNodes = nodes.map(node => {
      const reorderedIndex = reorderedNodes.findIndex(n => n.id === node.id);
      if (reorderedIndex !== -1) {
        return { ...node, order: reorderedIndex };
      }
      return node;
    });

    onNodesChange?.(updatedNodes);
    setDraggedNodeId(null);
  };

  // 保存节点编辑
  const saveNodeEdit = () => {
    if (editingNodeId && newNodeTitle.trim()) {
      updateNode(editingNodeId, {
        title: newNodeTitle.trim(),
        content: newNodeContent.trim()
      });
    }
    setEditingNodeId(null);
    setNewNodeTitle('');
    setNewNodeContent('');
  };

  // 取消节点编辑
  const cancelNodeEdit = () => {
    setEditingNodeId(null);
    setNewNodeTitle('');
    setNewNodeContent('');
  };

  // 开始编辑节点
  const startEditNode = (node: OutlineNode) => {
    setEditingNodeId(node.id);
    setNewNodeTitle(node.title);
    setNewNodeContent(node.content);
    setTimeout(() => {
      editInputRef.current?.focus();
    }, 0);
  };

  // 保存分组编辑
  const saveGroupEdit = () => {
    if (editingGroupId && newGroupName.trim()) {
      updateGroup(editingGroupId, { name: newGroupName.trim() });
    }
    setEditingGroupId(null);
    setNewGroupName('');
  };

  // 开始编辑分组
  const startEditGroup = (group: OutlineGroup) => {
    setEditingGroupId(group.id);
    setNewGroupName(group.name);
  };

  // 渲染节点
  const renderNode = (node: OutlineNode, isInGroup = false) => {
    const isEditing = editingNodeId === node.id;
    
    return (
      <div 
        key={node.id} 
        className={`relative ${isInGroup ? 'ml-6' : ''} ${draggedNodeId === node.id ? 'opacity-50' : ''}`}
        draggable={!isEditing}
        onDragStart={(e) => handleDragStart(e, node.id)}
        onDragOver={handleDragOver}
        onDrop={(e) => handleDrop(e, node.id)}
      >
        {/* 时间轴线条 */}
        {!isInGroup && (
          <div className="absolute left-4 top-12 bottom-0 w-0.5 bg-gray-200"></div>
        )}
        
        {/* 节点内容 */}
        <div className="relative flex items-start space-x-4 pb-6">
          {/* 时间轴节点 */}
          {!isInGroup && (
            <div className="flex-shrink-0 w-8 h-8 bg-blue-500 rounded-full flex items-center justify-center z-10">
              <div className="w-3 h-3 bg-white rounded-full"></div>
            </div>
          )}
          
          {/* 节点卡片 */}
          <div className="flex-1 bg-white rounded-lg border border-gray-200 shadow-sm hover:shadow-md transition-shadow">
            {isEditing ? (
              // 编辑模式
              <div className="p-4 space-y-3">
                <Input
                  ref={editInputRef}
                  type="text"
                  value={newNodeTitle}
                  onChange={(e) => setNewNodeTitle(e.target.value)}
                  className="text-sm font-medium"
                  placeholder="章节标题"
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      contentTextareaRef.current?.focus();
                    } else if (e.key === 'Escape') {
                      cancelNodeEdit();
                    }
                  }}
                />
                <Textarea
                  ref={contentTextareaRef}
                  value={newNodeContent}
                  onChange={(e) => setNewNodeContent(e.target.value)}
                  className="text-sm resize-none"
                  placeholder="章节内容描述"
                  rows={3}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && e.ctrlKey) {
                      saveNodeEdit();
                    } else if (e.key === 'Escape') {
                      cancelNodeEdit();
                    }
                  }}
                />
                <div className="flex items-center justify-end space-x-2">
                  <button
                    onClick={cancelNodeEdit}
                    className="px-3 py-1.5 text-sm text-gray-600 hover:text-gray-800 transition-colors"
                  >
                    <XMarkIcon className="w-4 h-4" />
                  </button>
                  <button
                    onClick={saveNodeEdit}
                    className="px-3 py-1.5 text-sm bg-blue-500 text-white rounded-md hover:bg-blue-600 transition-colors"
                  >
                    <CheckIcon className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ) : (
              // 显示模式
              <div className="p-4">
                <div className="flex items-start justify-between">
                  <div className="flex-1 cursor-pointer" onClick={() => startEditNode(node)}>
                    <h3 className="text-sm font-medium text-gray-900 mb-2">{node.title}</h3>
                    <p className="text-sm text-gray-600 leading-relaxed">{node.content}</p>
                    <div className="mt-2 text-xs text-gray-400">
                      {new Date(node.timestamp).toLocaleString()}
                    </div>
                  </div>
                  
                  {/* 操作菜单 */}
                  <div className="relative">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        setShowNodeMenu(showNodeMenu === node.id ? null : node.id);
                      }}
                      className="p-1 text-gray-400 hover:text-gray-600 transition-colors"
                    >
                      <EllipsisVerticalIcon className="w-4 h-4" />
                    </button>
                    
                    {showNodeMenu === node.id && (
                      <div className="absolute right-0 top-6 w-48 bg-white rounded-md shadow-lg border border-gray-200 py-1 z-20">
                        <button
                          onClick={() => {
                            startEditNode(node);
                            setShowNodeMenu(null);
                          }}
                          className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-gray-50 flex items-center space-x-2"
                        >
                          <PencilIcon className="w-4 h-4" />
                          <span>编辑本节点</span>
                        </button>
                        <button
                          onClick={() => {
                            createNode(node.id, node.groupId, true);
                            setShowNodeMenu(null);
                          }}
                          className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-gray-50 flex items-center space-x-2"
                        >
                          <ArrowUpIcon className="w-4 h-4" />
                          <span>向前插入节点</span>
                        </button>
                        <button
                          onClick={() => {
                            createNode(node.id, node.groupId, false);
                            setShowNodeMenu(null);
                          }}
                          className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-gray-50 flex items-center space-x-2"
                        >
                          <ArrowDownIcon className="w-4 h-4" />
                          <span>向后插入节点</span>
                        </button>
                        <div className="relative">
                          <button
                            onClick={() => setShowMoveMenu(showMoveMenu === node.id ? null : node.id)}
                            className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-gray-50 flex items-center space-x-2"
                          >
                            <ArrowRightIcon className="w-4 h-4" />
                            <span>移动到分组</span>
                          </button>
                          
                          {/* 移动分组子菜单 */}
                          {showMoveMenu === node.id && (
                            <div className="absolute left-full top-0 ml-1 bg-white border border-gray-200 rounded-lg shadow-lg py-1 z-30 min-w-[120px]">
                              <button
                                onClick={() => moveNodeToGroup(node.id, undefined)}
                                className="w-full px-3 py-2 text-left text-sm text-gray-700 hover:bg-gray-100"
                              >
                                无分组
                              </button>
                              {groups.map(group => (
                                <button
                                  key={group.id}
                                  onClick={() => moveNodeToGroup(node.id, group.id)}
                                  className="w-full px-3 py-2 text-left text-sm text-gray-700 hover:bg-gray-100"
                                >
                                  {group.name}
                                </button>
                              ))}
                            </div>
                          )}
                        </div>
                        <button
                          onClick={() => {
                            // 复制节点逻辑
                            const newNode = {
                              ...node,
                              id: `node_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`,
                              title: `${node.title} (副本)`,
                              timestamp: Date.now()
                            };
                            onNodesChange?.([...nodes, newNode]);
                            setShowNodeMenu(null);
                          }}
                          className="w-full px-4 py-2 text-left text-sm text-gray-700 hover:bg-gray-50 flex items-center space-x-2"
                        >
                          <DocumentDuplicateIcon className="w-4 h-4" />
                          <span>复制</span>
                        </button>
                        <hr className="my-1" />
                        <button
                          onClick={() => {
                            deleteNode(node.id);
                            setShowNodeMenu(null);
                          }}
                          className="w-full px-4 py-2 text-left text-sm text-red-600 hover:bg-red-50 flex items-center space-x-2"
                        >
                          <TrashIcon className="w-4 h-4" />
                          <span>删除</span>
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
        

      </div>
    );
  };

  // 渲染分组
  const renderGroup = (group: OutlineGroup) => {
    const groupNodes = getGroupNodes(group.id);
    const isEditing = editingGroupId === group.id;
    
    return (
      <div key={group.id} className="relative">
        {/* 时间轴线条 */}
        <div className="absolute left-4 top-12 bottom-0 w-0.5 bg-gray-200"></div>
        
        {/* 分组头部 */}
        <div className="relative flex items-start space-x-4 pb-4">
          {/* 时间轴节点 */}
          <div className={`flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center z-10 ${
            group.color === 'blue' ? 'bg-blue-500' :
            group.color === 'green' ? 'bg-green-500' :
            group.color === 'purple' ? 'bg-purple-500' :
            group.color === 'orange' ? 'bg-orange-500' :
            group.color === 'pink' ? 'bg-pink-500' :
            group.color === 'indigo' ? 'bg-indigo-500' :
            'bg-gray-500'
          }`}>
            {group.collapsed ? (
              <FolderIcon className="w-4 h-4 text-white" />
            ) : (
              <FolderOpenIcon className="w-4 h-4 text-white" />
            )}
          </div>
          
          {/* 分组卡片 */}
          <div className={`flex-1 rounded-lg ${
            group.color === 'blue' ? 'bg-blue-50 border border-blue-200' :
            group.color === 'green' ? 'bg-green-50 border border-green-200' :
            group.color === 'purple' ? 'bg-purple-50 border border-purple-200' :
            group.color === 'orange' ? 'bg-orange-50 border border-orange-200' :
            group.color === 'pink' ? 'bg-pink-50 border border-pink-200' :
            group.color === 'indigo' ? 'bg-indigo-50 border border-indigo-200' :
            'bg-gray-50 border border-gray-200'
          }`}>
            {isEditing ? (
              <div className="p-4">
                <Input
                  type="text"
                  value={newGroupName}
                  onChange={(e) => setNewGroupName(e.target.value)}
                  className="text-sm font-medium"
                  placeholder="分组名称"
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      saveGroupEdit();
                    } else if (e.key === 'Escape') {
                      setEditingGroupId(null);
                      setNewGroupName('');
                    }
                  }}
                  autoFocus
                />
                <div className="flex items-center justify-end space-x-2 mt-3">
                  <button
                    onClick={() => {
                      setEditingGroupId(null);
                      setNewGroupName('');
                    }}
                    className="px-3 py-1.5 text-sm text-gray-600 hover:text-gray-800 transition-colors"
                  >
                    <XMarkIcon className="w-4 h-4" />
                  </button>
                  <button
                    onClick={saveGroupEdit}
                    className="px-3 py-1.5 text-sm bg-blue-500 text-white rounded-md hover:bg-blue-600 transition-colors"
                  >
                    <CheckIcon className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ) : (
              <div className="p-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-3">
                    <button
                      onClick={() => updateGroup(group.id, { collapsed: !group.collapsed })}
                      className="p-1 hover:bg-white hover:bg-opacity-50 rounded transition-colors"
                    >
                      {group.collapsed ? (
                        <ChevronRightIcon className="w-4 h-4 text-gray-600" />
                      ) : (
                        <ChevronDownIcon className="w-4 h-4 text-gray-600" />
                      )}
                    </button>
                    <h3 
                      className="text-sm font-medium text-gray-900 cursor-pointer"
                      onClick={() => startEditGroup(group)}
                    >
                      {group.name} ({groupNodes.length})
                    </h3>
                  </div>
                  
                  <div className="flex items-center space-x-2">
                    <button
                      onClick={() => createNode(undefined, group.id)}
                      className="p-1 text-gray-500 hover:text-gray-700 transition-colors"
                      title="添加节点"
                    >
                      <PlusIcon className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => deleteGroup(group.id)}
                      className="p-1 text-red-500 hover:text-red-700 transition-colors"
                      title="删除分组"
                    >
                      <TrashIcon className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
        
        {/* 分组内的节点 */}
        {!group.collapsed && (
          <div className="ml-8 space-y-0">
            {groupNodes.map(node => renderNode(node, true))}
          </div>
        )}
      </div>
    );
  };

  return (
    <div className={`outline-timeline ${className}`}>
      {/* 头部操作栏 */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h3 className="text-lg font-medium text-gray-900">大纲时间轴</h3>
          <p className="text-sm text-gray-500 mt-1">按时间顺序展示章节大纲，支持编辑和分组管理</p>
        </div>
        <div className="flex items-center space-x-3">
          <button
            onClick={createGroup}
            className="px-4 py-2 text-sm bg-gray-100 text-gray-700 rounded-md hover:bg-gray-200 transition-colors flex items-center space-x-2"
          >
            <FolderIcon className="w-4 h-4" />
            <span>新建分组</span>
          </button>
          <button
            onClick={() => createNode()}
            className="px-4 py-2 text-sm bg-blue-500 text-white rounded-md hover:bg-blue-600 transition-colors flex items-center space-x-2"
          >
            <PlusIcon className="w-4 h-4" />
            <span>新建节点</span>
          </button>
        </div>
      </div>
      
      {/* 时间轴内容 */}
      <div className="relative">
        {/* 主时间轴线 */}
        <div className="absolute left-4 top-0 bottom-0 w-0.5 bg-gray-200"></div>
        
        {/* 分组和节点 */}
        <div className="space-y-0">
          {/* 渲染分组 */}
          {groups.map(group => renderGroup(group))}
          
          {/* 渲染未分组的节点 */}
          {ungroupedNodes.map(node => renderNode(node))}
          
          {/* 空状态 */}
          {nodes.length === 0 && (
            <div className="text-center py-12">
              <div className="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
                <DocumentDuplicateIcon className="w-8 h-8 text-gray-400" />
              </div>
              <h3 className="text-sm font-medium text-gray-900 mb-2">暂无大纲节点</h3>
              <p className="text-sm text-gray-500 mb-4">开始创建您的第一个章节节点</p>
              <button
                onClick={() => createNode()}
                className="px-4 py-2 text-sm bg-blue-500 text-white rounded-md hover:bg-blue-600 transition-colors"
              >
                创建节点
              </button>
            </div>
          )}
        </div>
      </div>
      
      {/* 点击外部关闭菜单 */}
      {(showNodeMenu || showMoveMenu) && (
        <div 
          className="fixed inset-0 z-10" 
          onClick={() => {
            setShowNodeMenu(null);
            setShowMoveMenu(null);
          }}
        />
      )}
    </div>
  );
};

export default OutlineTimeline;