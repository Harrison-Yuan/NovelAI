import apiClient from './client'

export interface NameGenerateRequest {
  category: string
  location: string
  gender?: string
  word_count?: string
  surname?: string
  suffix?: string  // 地点/招式/装备/怪物/道具后缀
  skill_type?: string  // 招式类型：武功、修真、魔法
  equipment_type?: string  // 装备类型：冷兵器、热武器、护具、法宝
  monster_type?: string  // 怪物类型：东方妖兽、西方怪物
  item_type?: string  // 道具类型：天材地宝、丹药、西方宝物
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
