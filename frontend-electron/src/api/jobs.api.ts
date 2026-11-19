/**
 * Jobs API - 任务队列（对齐 harness jobs 机制）
 *
 * 提供：任务列表/详情/提交/取消/已注册类型
 */

import apiClient from './client'

// ==================== 类型定义 ====================

export type JobStatus = 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'

export interface Job {
  task_id: string
  task_name: string
  job_type: string
  user_id: number
  status: JobStatus
  progress: number // 0-100
  message: string
  result?: any
  error?: string | null
  created_at: string | null
  started_at: string | null
  completed_at: string | null
}

export interface JobListResponse {
  jobs: Job[]
  total: number
}

export interface SubmitJobParams {
  job_type: string
  payload?: Record<string, any>
  task_name?: string
}

// ==================== API ====================

export const jobsApi = {
  /**
   * 列出当前用户的任务（含磁盘历史），按创建时间倒序
   */
  async listJobs(status?: JobStatus, limit = 50): Promise<JobListResponse> {
    const response = await apiClient.get('/api/jobs', {
      params: { status, limit },
    })
    return response.data
  },

  /**
   * 获取任务详情（内存 + 磁盘恢复）
   */
  async getJob(jobId: string): Promise<Job> {
    const response = await apiClient.get(`/api/jobs/${jobId}`)
    return response.data
  },

  /**
   * 提交任务（job_type 需已注册 handler）
   */
  async submitJob(params: SubmitJobParams): Promise<Job> {
    const response = await apiClient.post('/api/jobs', params)
    return response.data
  },

  /**
   * 取消任务（协同取消）
   */
  async cancelJob(jobId: string): Promise<{ job_id: string; cancelled: boolean; status: string }> {
    const response = await apiClient.post(`/api/jobs/${jobId}/cancel`)
    return response.data
  },

  /**
   * 列出已注册的任务类型
   */
  async listJobTypes(): Promise<{ job_types: string[] }> {
    const response = await apiClient.get('/api/jobs/types/list')
    return response.data
  },
}
