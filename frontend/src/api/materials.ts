import request from '@/utils/request';

// 获取素材列表
export function fetchMaterials(params?: { skip?: number; limit?: number; type?: string }) {
  return request.get('/materials/list', { params });
}

// 创建素材
export function createMaterial(data: any) {
  return request.post('/materials/create', data);
}

// 获取素材详情
export function getMaterial(id: string) {
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的素材ID',
      code: 400
    });
  }
  return request.get(`/materials/${id}`);
}

// 更新素材
export function updateMaterial(id: string, data: any) {
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的素材ID',
      code: 400
    });
  }
  return request.put(`/materials/${id}`, data);
}

// 删除素材
export function deleteMaterial(id: string) {
  // 确保id是有效的哈希ID
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的素材ID',
      code: 400
    });
  }

  return request.delete(`/materials/${id}`, {
    headers: {
      'Content-Type': 'application/json'
    }
  });
} 