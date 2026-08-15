import { useState, useEffect } from 'react';
import { getFileList, deleteFile } from '@/api/storage';
import FileUploader from './FileUploader';
import { Folder, Image, File, Trash2, ExternalLink, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { Card, Alert } from '@/components/ui';

interface FileBrowserProps {
  /** 文件夹路径 */
  folder?: string;
  /** 是否公开访问 */
  isPublic?: boolean;
  /** 接受的文件类型 */
  accept?: string;
  /** 是否允许上传 */
  allowUpload?: boolean;
  /** 是否允许删除 */
  allowDelete?: boolean;
  /** 选择文件回调 */
  onSelect?: (fileUrl: string) => void;
  /** 自定义类名 */
  className?: string;
}

interface FileItem {
  name: string;
  path: string;
  size: number;
  last_modified: string;
  url: string;
  is_public: boolean;
}

/**
 * 文件浏览器组件
 */
function FileBrowser({
  folder = 'general',
  isPublic = true,
  accept = 'image/*',
  allowUpload = true,
  allowDelete = true,
  onSelect,
  className,
}: FileBrowserProps) {
  const [files, setFiles] = useState<FileItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refreshTrigger, setRefreshTrigger] = useState(0);

  // 加载文件列表
  useEffect(() => {
    const loadFiles = async () => {
      setLoading(true);
      setError(null);
      
      try {
        const response = await getFileList(folder, isPublic);
        if (response.success) {
          setFiles(response.data.items);
        } else {
          setError(response.message || '获取文件列表失败');
        }
      } catch (err) {
        console.error('获取文件列表错误:', err);
        setError(err instanceof Error ? err.message : '获取文件列表失败');
      } finally {
        setLoading(false);
      }
    };
    
    loadFiles();
  }, [folder, isPublic, refreshTrigger]);

  // 刷新文件列表
  const refreshFiles = () => {
    setRefreshTrigger(prev => prev + 1);
  };

  // 处理文件上传成功
  const handleUploadSuccess = () => {
    refreshFiles();
  };

  // 处理文件删除
  const handleDeleteFile = async (filePath: string) => {
    if (!window.confirm('确定要删除此文件吗？')) return;
    
    try {
      const response = await deleteFile(filePath, isPublic);
      if (response.success) {
        refreshFiles();
      } else {
        setError(response.message || '删除文件失败');
      }
    } catch (err) {
      console.error('删除文件错误:', err);
      setError(err instanceof Error ? err.message : '删除文件失败');
    }
  };

  // 格式化文件大小
  const formatFileSize = (bytes: number): string => {
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(2) + ' KB';
    return (bytes / (1024 * 1024)).toFixed(2) + ' MB';
  };

  // 获取文件图标
  const getFileIcon = (fileName: string) => {
    const ext = fileName.split('.').pop()?.toLowerCase();
    
    if (['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg'].includes(ext || '')) {
      return <Image className="w-5 h-5 text-indigo-400" />;
    }
    
    return <File className="w-5 h-5 text-gray-400" />;
  };

  // 判断是否是图片
  const isImage = (fileName: string) => {
    const ext = fileName.split('.').pop()?.toLowerCase();
    return ['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg'].includes(ext || '');
  };

  return (
    <div className={cn("w-full", className)}>
      {allowUpload && (
        <div className="mb-4">
          <FileUploader
            accept={accept}
            folder={folder}
            isPublic={isPublic}
            onSuccess={handleUploadSuccess}
            buttonText="上传文件"
          />
        </div>
      )}
      
      {loading ? (
        <div className="flex justify-center items-center py-8">
          <Loader2 className="w-8 h-8 animate-spin text-indigo-500" />
        </div>
      ) : error ? (
        <Card className="my-4 p-4">
          <Alert variant="destructive">
            <p className="font-medium">加载失败</p>
            <p>{error}</p>
          </Alert>
          <div className="mt-4 flex justify-center">
            <Button onClick={refreshFiles} variant="outline" size="sm">
              重试
            </Button>
          </div>
        </Card>
      ) : files.length === 0 ? (
        <div className="border border-gray-700 rounded-md p-8 text-center">
          <Folder className="w-12 h-12 text-gray-600 mx-auto mb-3" />
          <p className="text-gray-400">此文件夹中没有文件</p>
        </div>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
          {files.map((file) => (
            <div 
              key={file.path}
              className="border border-gray-700 bg-gray-800 rounded-md overflow-hidden flex flex-col group hover:border-indigo-600 transition-colors"
            >
              {/* 文件预览 */}
              <div 
                className="h-32 bg-gray-900 flex items-center justify-center cursor-pointer relative"
                onClick={() => onSelect && onSelect(file.url)}
              >
                {isImage(file.name) ? (
                  <img 
                    src={file.url} 
                    alt={file.name}
                    className="max-w-full max-h-full object-contain"
                    onError={(e) => {
                      // 图片加载失败时显示默认图标
                      (e.target as HTMLImageElement).style.display = 'none';
                      e.currentTarget.parentElement?.querySelector('svg')?.classList.remove('hidden');
                    }}
                  />
                ) : (
                  <File className="w-12 h-12 text-gray-500" />
                )}
                
                {/* 悬停操作按钮 */}
                <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center gap-2">
                  <Button 
                    size="icon"
                    variant="ghost" 
                    className="h-8 w-8 text-white bg-black/30 hover:bg-black/50"
                    onClick={(e) => {
                      e.stopPropagation();
                      window.open(file.url, '_blank');
                    }}
                  >
                    <ExternalLink className="w-4 h-4" />
                  </Button>
                  
                  {allowDelete && (
                    <Button 
                      size="icon"
                      variant="ghost" 
                      className="h-8 w-8 text-white bg-black/30 hover:bg-red-900/80"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDeleteFile(file.path);
                      }}
                    >
                      <Trash2 className="w-4 h-4" />
                    </Button>
                  )}
                </div>
              </div>
              
              {/* 文件信息 */}
              <div className="p-2 flex-1 flex flex-col">
                <div className="flex items-center gap-1 mb-1">
                  {getFileIcon(file.name)}
                  <h3 className="text-sm font-medium text-gray-200 truncate flex-1" title={file.name}>
                    {file.name}
                  </h3>
                </div>
                <div className="text-xs text-gray-400">
                  {formatFileSize(file.size)}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default FileBrowser;