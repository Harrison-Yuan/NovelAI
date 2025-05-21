import request from '@/utils/request';

// 获取作品列表
export function fetchWorks(params?: { skip?: number; limit?: number; title?: string; genre?: string }) {
  // 修改API路径为'/works/list'，符合后端API设计
  return request.get('/works/list', { params });
}

// 创建作品
export function createWork(data: any) {
  // 更新路径为'/works/create'，匹配后端API路由
  return request.post('/works/create', data);
}

// 删除作品
export function deleteWork(id: string) {
  // 确保id是有效的哈希ID
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的作品ID',
      code: 400
    });
  }
  
  // 添加请求配置以确保正确处理参数
  return request.delete(`/works/${id}`, {
    // 避免请求体为空导致的潜在问题
    headers: {
      'Content-Type': 'application/json'
    }
  });
}

// 获取作品详情
export function getWork(id: string) {
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的作品ID',
      code: 400
    });
  }
  return request.get(`/works/${id}`);
}

// 更新作品
export function updateWork(id: string, data: any) {
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的作品ID',
      code: 400
    });
  }
  return request.put(`/works/${id}`, data);
} 