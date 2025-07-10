import React, { useState, useRef } from 'react';
import { UploadCloud, X, CheckCircle, AlertCircle, Loader2 } from 'lucide-react';
import { uploadFile } from '@/api/storage';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';

export interface FileUploaderProps {
  /** 是否允许多文件上传 */
  multiple?: boolean;
  /** 接受的文件类型 */
  accept?: string;
  /** 上传文件夹 */
  folder?: string;
  /** 是否公开访问 */
  isPublic?: boolean;
  /** 上传成功回调 */
  onSuccess?: (file: any) => void;
  /** 上传失败回调 */
  onError?: (error: Error) => void;
  /** 文件大小限制(MB) */
  maxSize?: number;
  /** 自定义按钮文字 */
  buttonText?: string;
  /** 自定义类名 */
  className?: string;
  /** 自定义按钮变体 */
  variant?: 'default' | 'secondary' | 'outline' | 'ghost' | 'link' | 'destructive';
}

/**
 * 文件上传组件
 */
function FileUploader({
  multiple = false,
  accept = 'image/*',
  folder = 'general',
  isPublic = true,
  onSuccess,
  onError,
  maxSize = 5,
  buttonText = '上传文件',
  className,
  variant = 'default',
}: FileUploaderProps) {
  const [isUploading, setIsUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState<'idle' | 'uploading' | 'success' | 'error'>('idle');
  const [errorMessage, setErrorMessage] = useState<string>('');
  const [uploadProgress, setUploadProgress] = useState(0);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // 处理文件选择
  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    // 检查文件大小
    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      const fileSizeMB = file.size / (1024 * 1024);
      if (fileSizeMB > maxSize) {
        setErrorMessage(`文件大小超过限制 (${maxSize}MB)`);
        setUploadStatus('error');
        if (onError) onError(new Error(`文件大小超过限制: ${fileSizeMB.toFixed(2)}MB > ${maxSize}MB`));
        return;
      }
    }

    setIsUploading(true);
    setUploadStatus('uploading');
    setUploadProgress(0);
    
    try {
      // 模拟进度更新
      const progressInterval = setInterval(() => {
        setUploadProgress(prev => {
          const newProgress = prev + Math.random() * 10;
          return newProgress >= 90 ? 90 : newProgress;
        });
      }, 200);

      // 单文件上传
      const file = files[0];
      const result = await uploadFile(file, folder, isPublic);

      clearInterval(progressInterval);
      setUploadProgress(100);
      setUploadStatus('success');

      if (onSuccess) onSuccess(result.data);
      
      // 重置文件输入，以便可以重新选择相同的文件
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    } catch (error) {
      console.error('文件上传失败:', error);
      setUploadStatus('error');
      setErrorMessage(error instanceof Error ? error.message : '上传失败');
      if (onError) onError(error instanceof Error ? error : new Error('上传失败'));
    } finally {
      setIsUploading(false);
    }
  };

  // 重置状态
  const resetStatus = () => {
    setUploadStatus('idle');
    setErrorMessage('');
    setUploadProgress(0);
  };

  // 触发文件选择
  const triggerFileInput = () => {
    if (fileInputRef.current) {
      fileInputRef.current.click();
    }
  };

  return (
    <div className={cn("flex flex-col items-center", className)}>
      <input
        type="file"
        ref={fileInputRef}
        onChange={handleFileChange}
        className="hidden"
        accept={accept}
        multiple={multiple}
      />
      
      {uploadStatus === 'idle' && (
        <Button 
          onClick={triggerFileInput}
          variant={variant}
          disabled={isUploading}
          className="flex items-center gap-2"
        >
          <UploadCloud className="w-4 h-4" />
          {buttonText}
        </Button>
      )}

      {uploadStatus === 'uploading' && (
        <div className="w-full max-w-xs">
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm text-gray-400">上传中...</span>
            <span className="text-sm text-gray-400">{Math.round(uploadProgress)}%</span>
          </div>
          <div className="w-full bg-gray-700 rounded-full h-2">
            <div 
              className="bg-indigo-600 h-2 rounded-full transition-all duration-300 ease-out"
              style={{ width: `${uploadProgress}%` }}
            ></div>
          </div>
          <div className="flex justify-center mt-2">
            <Loader2 className="w-5 h-5 animate-spin text-indigo-500" />
          </div>
        </div>
      )}

      {uploadStatus === 'success' && (
        <div className="flex flex-col items-center">
          <CheckCircle className="w-8 h-8 text-green-500 mb-2" />
          <p className="text-sm text-gray-300">上传成功</p>
          <Button onClick={resetStatus} variant="ghost" size="sm" className="mt-2">
            再次上传
          </Button>
        </div>
      )}

      {uploadStatus === 'error' && (
        <div className="flex flex-col items-center">
          <AlertCircle className="w-8 h-8 text-red-500 mb-2" />
          <p className="text-sm text-red-400">{errorMessage || '上传失败'}</p>
          <Button onClick={resetStatus} variant="ghost" size="sm" className="mt-2">
            重试
          </Button>
        </div>
      )}
    </div>
  );
}

export default FileUploader;