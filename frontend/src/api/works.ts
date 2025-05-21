import request from '@/utils/request';

// 获取作品列表
export function fetchWorks(params?: { skip?: number; limit?: number; title?: string; genre?: string }) {
  return request.get('/api/works', { params });
}

// 创建作品
export function createWork(data: any) {
  return request.post('/api/works', data);
}

// 删除作品
export function deleteWork(id: number) {
  return request.delete(`/api/works/${id}`);
} 