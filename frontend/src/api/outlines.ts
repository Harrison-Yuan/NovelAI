import request from '@/utils/request';

// 获取大纲列表
export function fetchOutlines(params?: { skip?: number; limit?: number; work_id?: string }) {
  return request.get('/outlines/list', { params });
}

// 创建大纲
export function createOutline(data: any) {
  return request.post('/outlines/create', data);
}

// 获取大纲详情
export function getOutline(id: string) {
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的大纲ID',
      code: 400
    });
  }
  return request.get(`/outlines/${id}`);
}

// 更新大纲
export function updateOutline(id: string, data: any) {
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的大纲ID',
      code: 400
    });
  }
  return request.put(`/outlines/${id}`, data);
}

// 删除大纲
export function deleteOutline(id: string) {
  // 确保id是有效的哈希ID
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的大纲ID',
      code: 400
    });
  }

  return request.delete(`/outlines/${id}`, {
    headers: {
      'Content-Type': 'application/json'
    }
  });
} 