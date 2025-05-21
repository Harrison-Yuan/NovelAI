import request from '@/utils/request';

// 获取角色列表
export function fetchCharacters(params?: { skip?: number; limit?: number; work_id?: string }) {
  return request.get('/characters/list', { params });
}

// 创建角色
export function createCharacter(data: any) {
  return request.post('/characters/create', data);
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
  return request.get(`/characters/${id}`);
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
  return request.put(`/characters/${id}`, data);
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

  return request.delete(`/characters/${id}`, {
    headers: {
      'Content-Type': 'application/json'
    }
  });
} 