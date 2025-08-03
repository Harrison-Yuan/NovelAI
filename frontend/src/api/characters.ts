import fetchApi from '@/utils/fetchClient';

// 获取角色列表
export function fetchCharacters(params?: { skip?: number; limit?: number; work_id?: string }) {
  return fetchApi.get('/characters/list', { params });
}

// 创建角色
export function createCharacter(data: any) {
  return fetchApi.post('/characters/create', data);
}

// 获取角色详情
export function getCharacter(id: string) {
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的角色ID',
      code: 400
    });
  }
  return fetchApi.get(`/characters/${id}`);
}

// 更新角色
export function updateCharacter(id: string, data: any) {
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的角色ID',
      code: 400
    });
  }
  return fetchApi.put(`/characters/${id}`, data);
}

// 删除角色
export function deleteCharacter(id: string) {
  // 确保id是有效的哈希ID
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的角色ID',
      code: 400
    });
  }

  return fetchApi.delete(`/characters/${id}`, {
    headers: {
      'Content-Type': 'application/json'
    }
  });
}

// 保存人物塑造配置
export function saveCharacterProfile(workId: string, characterProfile: any) {
  if (!workId || typeof workId !== 'string' || workId.trim() === '') {
    return Promise.reject({
      success: false,
      message: '无效的作品ID',
      code: 400
    });
  }

  return fetchApi.post('/characters/create', {
    name: characterProfile.identity?.name || '未命名角色',
    work_id: workId,
    description: characterProfile.identity?.occupation || '',
    character_profile: characterProfile
  });
}

// 更新人物塑造配置
export function updateCharacterProfile(characterId: string, characterProfile: any) {
  if (!characterId || typeof characterId !== 'string' || characterId.length !== 6) {
    return Promise.reject({
      success: false,
      message: '无效的角色ID',
      code: 400
    });
  }

  return fetchApi.put(`/characters/${characterId}`, {
    name: characterProfile.identity?.name || '未命名角色',
    description: characterProfile.identity?.occupation || '',
    character_profile: characterProfile
  });
}

// 更新角色特定section的数据
export function updateCharacterSection(characterId: string, section: string, sectionData: any) {
  if (!characterId || typeof characterId !== 'string' || characterId.length !== 6) {
    return Promise.reject({
      success: false,
      message: '无效的角色ID',
      code: 400
    });
  }

  if (!section || typeof section !== 'string') {
    return Promise.reject({
      success: false,
      message: '无效的section参数',
      code: 400
    });
  }

  return fetchApi.patch(`/characters/${characterId}/section/${section}`, {
    section_data: sectionData
  });
}