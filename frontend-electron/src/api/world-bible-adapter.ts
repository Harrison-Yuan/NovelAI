/**
 * 前端适配层
 * 
 * 将新的世界圣经 API 数据格式转换为旧的前端格式
 * 这样前端组件可以保持不变
 */

import { characterApi, conflictApi, foreshadowingApi } from './world-bible.api';

// ==================== 类型定义 ====================

// 旧格式（前端使用）
export interface OldCharacter {
  id: string;
  name: string;
  category_id: string;
  description?: string;
  personality?: string;
  background?: string;
  appearance?: string;
  other?: string;
  character_relationship?: string;
  character_status?: string;
  chapter_ids?: string[];
}

// 新格式（世界圣经）
interface NewCharacter {
  id: string;
  name: string;
  aliases: string[];
  basic_info: {
    age?: number;
    gender?: string;
    occupation?: string;
  };
  personality: {
    traits: string[];
    description: string;
  };
  background: {
    birthplace?: string;
    family?: string;
    education?: string;
  };
  current_state: {
    power_level?: string;
    location?: string;
    status: string;
  };
}

// ==================== 数据转换函数 ====================

/**
 * 新格式 → 旧格式（角色）
 */
function newToOldCharacter(newChar: NewCharacter): OldCharacter {
  return {
    id: newChar.id,
    name: newChar.name,
    category_id: 'default', // 世界圣经没有分类，使用默认分类
    description: newChar.personality.description,
    personality: newChar.personality.traits.join(', '),
    background: newChar.background.family || '',
    appearance: newChar.basic_info.occupation || '',
    other: '',
    character_relationship: '',
    character_status: newChar.current_state.status,
    chapter_ids: []
  };
}

/**
 * 旧格式 → 新格式（角色）
 */
function oldToNewCharacter(oldChar: Partial<OldCharacter>): any {
  return {
    name: oldChar.name,
    aliases: [],
    age: undefined,
    gender: undefined,
    occupation: oldChar.appearance || undefined,
    personality_traits: oldChar.personality ? oldChar.personality.split(',').map(t => t.trim()) : [],
    personality_description: oldChar.description || '',
    birthplace: undefined,
    family: oldChar.background || undefined,
    education: undefined
  };
}

// ==================== 适配层 API ====================

export const adaptedCharacterApi = {
  /**
   * 获取角色列表（适配）
   */
  async getCharacters(projectPath: string): Promise<{ items: OldCharacter[]; total: number }> {
    const response = await characterApi.getCharacters(projectPath);
    
    // 转换为旧格式
    const items = response.data.characters.map(newToOldCharacter);
    
    return {
      items,
      total: items.length
    };
  },

  /**
   * 获取角色详情（适配）
   */
  async getCharacter(projectPath: string, characterId: string): Promise<OldCharacter> {
    const response = await characterApi.getCharacter(projectPath, characterId);
    return newToOldCharacter(response.data);
  },

  /**
   * 创建角色（适配）
   */
  async createCharacter(projectPath: string, data: Partial<OldCharacter>): Promise<OldCharacter> {
    const newData = oldToNewCharacter(data);
    const response = await characterApi.createCharacter(projectPath, newData);
    return newToOldCharacter(response.data);
  },

  /**
   * 更新角色（适配）
   */
  async updateCharacter(projectPath: string, characterId: string, data: Partial<OldCharacter>): Promise<void> {
    const newData = oldToNewCharacter(data);
    await characterApi.updateCharacter(projectPath, characterId, newData);
  },

  /**
   * 删除角色（适配）
   */
  async deleteCharacter(projectPath: string, characterId: string): Promise<void> {
    await characterApi.deleteCharacter(projectPath, characterId);
  },

  /**
   * 更新角色字段（适配）
   */
  async updateCharacterField(projectPath: string, characterId: string, field: string, value: string): Promise<void> {
    // 字段映射
    const fieldMapping: Record<string, any> = {
      'description': { personality_description: value },
      'personality': { personality_traits: value.split(',').map(t => t.trim()) },
      'background': { family: value },
      'appearance': { occupation: value },
      'character_status': { status: value }
    };

    const updateData = fieldMapping[field] || { [field]: value };
    await characterApi.updateCharacter(projectPath, characterId, updateData);
  }
};

// ==================== 分类适配（模拟） ====================

/**
 * 模拟分类 API
 * 世界圣经没有分类功能，前端模拟一个默认分类
 */
export const adaptedCategoryApi = {
  /**
   * 获取分类列表
   */
  async getCategories(projectPath: string): Promise<any[]> {
    // 返回默认分类
    return [
      {
        id: 'default',
        name: '所有角色',
        order: 1
      }
    ];
  },

  /**
   * 创建分类（模拟）
   */
  async createCategory(projectPath: string, data: any): Promise<any> {
    // 不实际创建，返回模拟数据
    return {
      id: 'default',
      name: data.name,
      order: data.order
    };
  }
};

// ==================== 导出 ====================

export default {
  character: adaptedCharacterApi,
  category: adaptedCategoryApi
};
