import apiClient from './client'

export interface NameGenerateRequest {
  category: string
  location: string
  gender?: string
  word_count?: string
  surname?: string
  requirement?: string
}

export interface NameGenerateResponse {
  names: string[]
}

export interface RandomSurnameRequest {
  location: string
  surname_type: string  // 'single' | 'double' | 'all'
}

export interface RandomSurnameResponse {
  surname: string
}

export const nameApi = {
  // 生成名字
  async generateNames(data: NameGenerateRequest): Promise<string[]> {
    const response = await apiClient.post<NameGenerateResponse>(
      '/api/name-generator/generate',
      data
    )
    return response.data.names
  },

  // 获取随机姓氏
  async getRandomSurname(data: RandomSurnameRequest): Promise<string> {
    const response = await apiClient.post<RandomSurnameResponse>(
      '/api/name-generator/random-surname',
      data
    )
    return response.data.surname
  }
}
