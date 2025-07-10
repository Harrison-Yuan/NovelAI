import { useState, useEffect, useCallback, useRef } from 'react'
import { 
  getWorkCompleteConfig, 
  updateWorkConfig, 
  WorkCompleteConfig, 
  WorkConfigUpdate,
  WorkStepStatus 
} from '@/api/works'
import { useAtom } from 'jotai'
import { 
  currentStepAtom, 
  genreAtom, 
  workNameAtom, 
  writingStyleAtom,
  worldbuildingAtom 
} from '@/pages/workspace-new/WorksPage/createWorkAtoms'

export interface UseWorkConfigOptions {
  workId?: string
  autoSave?: boolean
  autoSaveDelay?: number
}

export interface UseWorkConfigReturn {
  // 数据状态
  config: WorkCompleteConfig | null
  loading: boolean
  error: string | null
  
  // 操作方法
  loadConfig: () => Promise<void>
  saveConfig: (updates?: WorkConfigUpdate) => Promise<void>
  updateStepStatus: (stepStatus: Partial<WorkStepStatus>) => Promise<void>
  
  // 状态恢复方法
  restoreToAtoms: () => void
  
  // 元数据
  isConfigLoaded: boolean
  lastSaved: string | null
  configVersion: string
}

/**
 * 作品配置管理Hook
 * 
 * 提供作品配置的获取、更新、状态恢复等功能
 * 支持自动保存、状态同步、向后兼容等特性
 * 
 * @param options 配置选项
 * @returns 配置管理接口
 */
export function useWorkConfig(options: UseWorkConfigOptions = {}): UseWorkConfigReturn {
  const { workId, autoSave = false, autoSaveDelay = 2000 } = options
  
  // 状态管理
  const [config, setConfig] = useState<WorkCompleteConfig | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [lastSaved, setLastSaved] = useState<string | null>(null)
  
  // Atoms状态
  const [currentStep, setCurrentStep] = useAtom(currentStepAtom)
  const [genre, setGenre] = useAtom(genreAtom)
  const [workName, setWorkName] = useAtom(workNameAtom)
  const [writingStyle, setWritingStyle] = useAtom(writingStyleAtom)
  const [worldbuilding, setWorldbuilding] = useAtom(worldbuildingAtom)
  
  // 自动保存定时器
  const autoSaveTimerRef = useRef<NodeJS.Timeout>()
  
  /**
   * 加载配置数据
   */
  const loadConfig = useCallback(async () => {
    if (!workId) return
    
    setLoading(true)
    setError(null)
    
    try {
      const response = await getWorkCompleteConfig(workId)
      
      if (response.success && response.data) {
        setConfig(response.data)
        setLastSaved(response.data.last_updated)
        console.log('📥 配置加载成功:', response.data)
      } else {
        throw new Error(response.message || '获取配置失败')
      }
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : '获取配置时发生错误'
      setError(errorMessage)
      console.error('❌ 配置加载失败:', err)
    } finally {
      setLoading(false)
    }
  }, [workId])
  
  /**
   * 保存配置更新
   */
  const saveConfig = useCallback(async (updates?: WorkConfigUpdate) => {
    if (!workId) return
    
    try {
      // 如果没有提供更新数据，从当前atoms构建更新数据
      const updateData = updates || {
        basic_info: {
          work_name: workName,
          novel_genre: genre,
          writing_style: writingStyle,
          worldbuilding: worldbuilding
        },
        step_status: {
          current_step: currentStep,
          step_configs: {
            genre: !!genre && genre !== '其他',
            worldbuilding: !!worldbuilding && (
              !!worldbuilding.environment_setting ||
              !!worldbuilding.social_structure ||
              !!worldbuilding.rule_system ||
              !!worldbuilding.historical_background
            ),
            characters: false, // TODO: 未来实现
            conflicts: false,  // TODO: 未来实现
            outline: false,    // TODO: 未来实现
            chapters: false,   // TODO: 未来实现
            draft: false,      // TODO: 未来实现
            logic: false,      // TODO: 未来实现
            style: false       // TODO: 未来实现
          },
          steps_completed: [
            currentStep >= 1, // Step 1 完成
            currentStep >= 2, // Step 2 完成
            currentStep >= 3, // Step 3 完成
            currentStep >= 4  // Step 4 完成
          ]
        }
      }
      
      const response = await updateWorkConfig(workId, updateData)
      
      if (response.success) {
        setLastSaved(response.data?.updated_at || new Date().toISOString())
        console.log('💾 配置保存成功')
        
        // 重新加载配置以获取最新状态
        await loadConfig()
      } else {
        throw new Error(response.message || '保存配置失败')
      }
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : '保存配置时发生错误'
      setError(errorMessage)
      console.error('❌ 配置保存失败:', err)
    }
  }, [workId, workName, genre, writingStyle, worldbuilding, currentStep, loadConfig])
  
  /**
   * 更新步骤状态
   */
  const updateStepStatus = useCallback(async (stepStatus: Partial<WorkStepStatus>) => {
    if (!workId || !config) return
    
    const updateData: WorkConfigUpdate = {
      step_status: {
        ...config.step_status,
        ...stepStatus
      }
    }
    
    await saveConfig(updateData)
  }, [workId, config, saveConfig])
  
  /**
   * 将配置恢复到atoms状态
   */
  const restoreToAtoms = useCallback(() => {
    if (!config) return
    
    const { basic_info, step_status } = config
    
    console.log('🔄 恢复配置到状态管理:')
    
    // 恢复基础信息
    if (basic_info.work_name) {
      setWorkName(basic_info.work_name)
      console.log(`  - 作品名称: ${basic_info.work_name}`)
    }
    
    if (basic_info.novel_genre) {
      setGenre(basic_info.novel_genre)
      console.log(`  - 作品类型: ${basic_info.novel_genre}`)
    }
    
    if (basic_info.writing_style) {
      setWritingStyle(basic_info.writing_style)
      console.log(`  - 写作风格: ${basic_info.writing_style}`)
    }
    
    // 恢复世界观设定
    if (basic_info.worldbuilding) {
      setWorldbuilding(basic_info.worldbuilding)
      console.log(`  - 世界观设定: 已恢复`)
    }
    
    // 恢复步骤状态
    if (step_status.current_step !== undefined) {
      setCurrentStep(step_status.current_step)
      console.log(`  - 当前步骤: Step ${step_status.current_step + 1}`)
    }
    
    console.log('✅ 配置恢复完成')
  }, [config, setWorkName, setGenre, setWritingStyle, setWorldbuilding, setCurrentStep])
  
  /**
   * 自动保存逻辑
   */
  const scheduleAutoSave = useCallback(() => {
    if (!autoSave || !workId) return
    
    // 清除现有定时器
    if (autoSaveTimerRef.current) {
      clearTimeout(autoSaveTimerRef.current)
    }
    
    // 设置新的定时器
    autoSaveTimerRef.current = setTimeout(() => {
      saveConfig()
    }, autoSaveDelay)
  }, [autoSave, workId, autoSaveDelay, saveConfig])
  
  // 自动加载配置（当workId变化时）
  useEffect(() => {
    if (workId) {
      loadConfig()
    }
  }, [workId, loadConfig])
  
  // 监听atoms变化，触发自动保存
  useEffect(() => {
    if (config && autoSave) {
      scheduleAutoSave()
    }
  }, [workName, genre, writingStyle, worldbuilding, currentStep, config, autoSave, scheduleAutoSave])
  
  // 清理定时器
  useEffect(() => {
    return () => {
      if (autoSaveTimerRef.current) {
        clearTimeout(autoSaveTimerRef.current)
      }
    }
  }, [])
  
  return {
    // 数据状态
    config,
    loading,
    error,
    
    // 操作方法
    loadConfig,
    saveConfig,
    updateStepStatus,
    
    // 状态恢复
    restoreToAtoms,
    
    // 元数据
    isConfigLoaded: !!config,
    lastSaved,
    configVersion: config?.config_version || '1.0'
  }
} 