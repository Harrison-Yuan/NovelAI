import { apiClient } from './client'

export interface ImportOptions {
  target_chapter_length?: number
  min_chapter_length?: number
  auto_extract_characters?: boolean
  auto_extract_conflicts?: boolean
  build_index?: boolean
}

export interface ImportResult {
  success: boolean
  work_id: string
  project_type: string
  import_stats: {
    total_chapters: number
    total_words: number
    characters_found: number
    conflicts_found: number
  }
  index_status: string
}

export interface SupportedFormat {
  extension: string
  description: string
  features: string[]
}

export interface SupportedFormatsResponse {
  file_formats: SupportedFormat[]
  project_types: Array<{
    type: string
    description: string
    features: string[]
  }>
  import_options: Record<string, {
    type: string
    default: any
    description: string
  }>
}

export const novelImportApi = {
  /**
   * 上传文件导入小说
   */
  async importFile(
    file: File, 
    workName: string, 
    options: ImportOptions = {}
  ): Promise<ImportResult> {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('work_name', workName)
    formData.append('import_options', JSON.stringify(options))

    const response = await apiClient.post('/api/import/import-file', formData)

    return response.data?.data
  },

  /**
   * 导入本地项目目录
   */
  async importProject(
    projectPath: string, 
    options: ImportOptions = {}
  ): Promise<ImportResult> {
    const response = await apiClient.post('/api/import/import-project', {
      project_path: projectPath,
      import_options: options
    })

    return response.data?.data
  },

  /**
   * 获取支持的导入格式
   */
  async getSupportedFormats(): Promise<SupportedFormatsResponse> {
    const response = await apiClient.get('/api/import/import-formats')
    return response.data?.data
  }
}
