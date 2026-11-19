import { create } from 'zustand'
import { devtools } from 'zustand/middleware'

// 操作类型
export type OperationType = 
  | 'create_volume'
  | 'create_chapter'
  | 'create_volumes_and_chapters'
  | 'update_chapter_content'
  | 'delete_volume'
  | 'delete_chapter'
  | 'rename_volume'
  | 'rename_chapter'

// 操作状态
export type OperationStatus = 'pending' | 'previewing' | 'confirmed' | 'applied' | 'rejected' | 'reverted'

// 操作记录
export interface Operation {
  id: string
  type: OperationType
  status: OperationStatus
  timestamp: Date
  description: string
  previewData?: any  // 预览数据
  appliedData?: any  // 应用后的数据
  revertData?: any   // 撤销所需的数据
  workId: string
  error?: string
}

// 预览对话框数据
export interface PreviewDialog {
  isOpen: boolean
  operation: Operation | null
  onConfirm: (() => void) | null
  onReject: (() => void) | null
}

interface OperationHistoryState {
  // 操作历史列表
  operations: Operation[]
  
  // 当前操作索引（用于撤销/重做）
  currentIndex: number
  
  // 预览对话框状态
  previewDialog: PreviewDialog
  
  // Actions
  addOperation: (operation: Omit<Operation, 'id' | 'timestamp' | 'status'>) => Operation
  updateOperation: (id: string, updates: Partial<Operation>) => void
  getOperation: (id: string) => Operation | undefined
  
  // 预览相关
  showPreview: (operation: Operation, onConfirm: () => void, onReject: () => void) => void
  closePreview: () => void
  confirmPreview: () => void
  rejectPreview: () => void
  
  // 撤销/重做
  canUndo: () => boolean
  canRedo: () => boolean
  undo: () => Operation | null
  redo: () => Operation | null
  
  // 历史管理
  clearHistory: () => void
  getRecentOperations: (limit?: number) => Operation[]
  getOperationsByWork: (workId: string) => Operation[]
}

export const useOperationHistoryStore = create<OperationHistoryState>()(
  devtools(
    (set, get) => ({
      operations: [],
      currentIndex: -1,
      previewDialog: {
        isOpen: false,
        operation: null,
        onConfirm: null,
        onReject: null
      },

      // 添加操作
      addOperation: (operation) => {
        const newOperation: Operation = {
          ...operation,
          id: `op_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`,
          timestamp: new Date(),
          status: 'pending'
        }

        set((state) => {
          // 如果当前不在最新位置，删除后面的历史
          const operations = state.currentIndex < state.operations.length - 1
            ? state.operations.slice(0, state.currentIndex + 1)
            : state.operations

          return {
            operations: [...operations, newOperation],
            currentIndex: operations.length
          }
        })

        return newOperation
      },

      // 更新操作
      updateOperation: (id, updates) => {
        set((state) => ({
          operations: state.operations.map((op) =>
            op.id === id ? { ...op, ...updates } : op
          )
        }))
      },

      // 获取操作
      getOperation: (id) => {
        return get().operations.find((op) => op.id === id)
      },

      // 显示预览
      showPreview: (operation, onConfirm, onReject) => {
        set({
          previewDialog: {
            isOpen: true,
            operation,
            onConfirm,
            onReject
          }
        })
      },

      // 关闭预览
      closePreview: () => {
        set({
          previewDialog: {
            isOpen: false,
            operation: null,
            onConfirm: null,
            onReject: null
          }
        })
      },

      // 确认预览
      confirmPreview: () => {
        const { previewDialog } = get()
        if (previewDialog.onConfirm) {
          previewDialog.onConfirm()
        }
        get().closePreview()
      },

      // 拒绝预览
      rejectPreview: () => {
        const { previewDialog } = get()
        if (previewDialog.onReject) {
          previewDialog.onReject()
        }
        get().closePreview()
      },

      // 是否可以撤销
      canUndo: () => {
        const { operations, currentIndex } = get()
        return currentIndex >= 0 && operations[currentIndex]?.status === 'applied'
      },

      // 是否可以重做
      canRedo: () => {
        const { operations, currentIndex } = get()
        return currentIndex < operations.length - 1 && operations[currentIndex + 1]?.status === 'reverted'
      },

      // 撤销
      undo: () => {
        const { operations, currentIndex } = get()
        
        if (!get().canUndo()) {
          return null
        }

        const operation = operations[currentIndex]
        
        set((state) => ({
          currentIndex: state.currentIndex - 1
        }))

        return operation
      },

      // 重做
      redo: () => {
        const { operations, currentIndex } = get()
        
        if (!get().canRedo()) {
          return null
        }

        const operation = operations[currentIndex + 1]
        
        set((state) => ({
          currentIndex: state.currentIndex + 1
        }))

        return operation
      },

      // 清除历史
      clearHistory: () => {
        set({
          operations: [],
          currentIndex: -1
        })
      },

      // 获取最近操作
      getRecentOperations: (limit = 10) => {
        return get().operations.slice(-limit).reverse()
      },

      // 获取指定作品的操作
      getOperationsByWork: (workId) => {
        return get().operations.filter((op) => op.workId === workId)
      }
    }),
    { name: 'OperationHistory' }
  )
)
