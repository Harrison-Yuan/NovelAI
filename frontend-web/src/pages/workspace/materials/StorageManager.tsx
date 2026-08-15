import React, { useState } from 'react';
import { Helmet } from 'react-helmet-async';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import FileBrowser from '@/components/common/FileBrowser';
import { Folder, Image, FileText, Music, Video } from 'lucide-react';
import { message } from '@/components/ui';

/**
 * 存储管理器页面
 * 用于管理用户上传的文件，包括公开和私有文件
 */
export default function StorageManager() {
  const [selectedTab, setSelectedTab] = useState('images');
  const [selectedVisibility, setSelectedVisibility] = useState('public');
  
  // 文件夹映射
  const folderMap = {
    images: 'images',
    documents: 'documents',
    audio: 'audio',
    video: 'video',
    other: 'other',
  };
  
  // 文件类型映射
  const acceptMap = {
    images: 'image/*',
    documents: '.pdf,.doc,.docx,.txt,.rtf,.md',
    audio: 'audio/*',
    video: 'video/*',
    other: '*',
  };
  
  // 图标映射
  const iconMap = {
    images: <Image className="w-4 h-4" />,
    documents: <FileText className="w-4 h-4" />,
    audio: <Music className="w-4 h-4" />,
    video: <Video className="w-4 h-4" />,
    other: <Folder className="w-4 h-4" />,
  };

  return (
    <>
      <Helmet>
        <title>文件存储 | AINovel</title>
      </Helmet>
      
      <div className="p-6">
        <div className="max-w-7xl mx-auto">
          <h1 className="text-3xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-blue-400 to-indigo-600 mb-6">
            文件存储
          </h1>
          
          <div className="bg-gray-800 border border-gray-700 rounded-lg p-4 mb-6">
            <div className="flex justify-between items-center flex-wrap gap-4 mb-4">
              <Tabs value={selectedTab} onValueChange={setSelectedTab} className="w-full">
                <TabsList className="bg-gray-900">
                  <TabsTrigger value="images" className="flex items-center gap-2">
                    {iconMap.images} 图片
                  </TabsTrigger>
                  <TabsTrigger value="documents" className="flex items-center gap-2">
                    {iconMap.documents} 文档
                  </TabsTrigger>
                  <TabsTrigger value="audio" className="flex items-center gap-2">
                    {iconMap.audio} 音频
                  </TabsTrigger>
                  <TabsTrigger value="video" className="flex items-center gap-2">
                    {iconMap.video} 视频
                  </TabsTrigger>
                  <TabsTrigger value="other" className="flex items-center gap-2">
                    {iconMap.other} 其他
                  </TabsTrigger>
                </TabsList>
              </Tabs>
              
              <Tabs value={selectedVisibility} onValueChange={setSelectedVisibility} className="w-full md:w-auto">
                <TabsList className="bg-gray-900">
                  <TabsTrigger value="public">公开文件</TabsTrigger>
                  <TabsTrigger value="private">私有文件</TabsTrigger>
                </TabsList>
              </Tabs>
            </div>
            
            {/* 文件浏览器 */}
            <FileBrowser 
              folder={folderMap[selectedTab as keyof typeof folderMap]} 
              isPublic={selectedVisibility === 'public'}
              accept={acceptMap[selectedTab as keyof typeof acceptMap]}
              onSelect={(url) => {
                // 复制URL到剪贴板
                navigator.clipboard.writeText(url)
                  .then(() => {
                    message.success('文件URL已复制到剪贴板');
                  })
                  .catch(err => {
                    console.error('无法复制URL:', err);
                    // 降级方案：显示URL
                    message.info(`文件URL: ${url}`);
                  });
              }}
            />
          </div>
          
          <div className="bg-indigo-900/20 border border-indigo-800 rounded-lg p-4">
            <h3 className="text-lg font-semibold text-indigo-300 mb-2">文件存储说明</h3>
            <ul className="list-disc list-inside text-gray-300 space-y-2">
              <li>公开文件可以直接通过URL访问，适合需要分享的素材</li>
              <li>私有文件需要登录后才能访问，URL有时效性</li>
              <li>图片文件支持JPG、PNG、GIF、WebP等格式</li>
              <li>单个文件大小限制为5MB</li>
              <li>上传的文件将关联到您的账户，可随时管理</li>
            </ul>
          </div>
        </div>
      </div>
    </>
  );
}