/**
 * 存储服务API
 * 用于文件上传、获取和管理
 */
import fetchApi from '@/utils/fetchClient';
import type { ApiResponse } from '@/types/api';

/**
 * 上传文件
 * @param file 文件对象
 * @param folder 文件夹路径，默认为general
 * @param isPublic 是否公开访问，默认为true
 * @returns 上传结果
 */
export async function uploadFile(file: File, folder: string = 'general', isPublic: boolean = true): Promise<ApiResponse<any>> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('folder', folder);
  formData.append('is_public', isPublic.toString());
  
  return fetchApi.post('/storage/upload', formData, {
    headers: {
      // 不设置Content-Type，让浏览器自动设置multipart/form-data边界
    },
    timeout: 30000, // 30秒超时
  });
}

/**
 * 获取文件列表
 * @param folder 文件夹路径，默认为general
 * @param isPublic 是否查询公开文件，默认为true
 * @param recursive 是否递归查询子文件夹，默认为true
 * @returns 文件列表
 */
export async function getFileList(folder: string = 'general', isPublic: boolean = true, recursive: boolean = true): Promise<ApiResponse<any>> {
  return fetchApi.get('/storage/files', {
    params: {
      folder,
      is_public: isPublic,
      recursive,
    },
  });
}

/**
 * 删除文件
 * @param filePath 文件路径
 * @param isPublic 是否是公开文件，默认为true
 * @returns 删除结果
 */
export async function deleteFile(filePath: string, isPublic: boolean = true): Promise<ApiResponse<any>> {
  return fetchApi.delete(`/storage/files/${encodeURIComponent(filePath)}`, {
    params: {
      is_public: isPublic,
    },
  });
}

/**
 * 获取文件访问URL
 * @param filePath 文件路径
 * @param isPublic 是否是公开文件，默认为false
 * @param expires 预签名URL的过期时间(秒)，默认3600秒(1小时)
 * @returns 文件访问URL
 */
export async function getFileUrl(filePath: string, isPublic: boolean = false, expires: number = 3600): Promise<ApiResponse<any>> {
  return fetchApi.get(`/storage/files/${encodeURIComponent(filePath)}/url`, {
    params: {
      is_public: isPublic,
      expires,
    },
  });
}