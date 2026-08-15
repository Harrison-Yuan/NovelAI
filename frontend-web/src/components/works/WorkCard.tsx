import React from "react";
import { motion } from "framer-motion";
import { FileText, Clock, MoreVertical, Edit, Share2, Trash2 } from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { zhCN } from "date-fns/locale";
import { useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";

export interface WorkCardProps {
  id: string;
  title: string;
  description: string;
  coverUrl?: string;
  updatedAt: string;
  wordCount: number;
  index?: number;
  onDelete?: (id: string) => void;
  onShare?: (id: string) => void;
}

export function WorkCard({
  id,
  title,
  description,
  coverUrl,
  updatedAt,
  wordCount,
  index = 0,
  onDelete,
  onShare,
}: WorkCardProps) {
  const navigate = useNavigate();
  
  const handleEdit = () => {
    navigate(`/workspace/works/${id}`);
  };
  
  const formattedDate = formatDistanceToNow(new Date(updatedAt), {
    addSuffix: true,
    locale: zhCN,
  });

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, delay: index * 0.05 }}
      className="group"
    >
      <div className="h-full rounded-xl border border-gray-800 bg-gray-900/50 backdrop-blur-sm overflow-hidden transition-all duration-300 hover:border-gray-700 hover:shadow-lg hover:shadow-indigo-900/10">
        {/* 封面图 */}
        <div 
          className="relative h-40 bg-gradient-to-br from-gray-800 to-gray-900 overflow-hidden"
          onClick={handleEdit}
        >
          {coverUrl ? (
            <img 
              src={coverUrl} 
              alt={title} 
              className="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
            />
          ) : (
            <div className="w-full h-full flex items-center justify-center">
              <FileText className="w-16 h-16 text-gray-700" />
            </div>
          )}
          
          {/* 字数统计 */}
          <div className="absolute bottom-2 left-2 text-xs bg-black/50 text-white px-2 py-1 rounded-full backdrop-blur-sm">
            {wordCount.toLocaleString()} 字
          </div>
          
          {/* 操作菜单 */}
          <div className="absolute top-2 right-2">
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  className="h-8 w-8 p-0 bg-black/50 backdrop-blur-sm text-white hover:bg-black/70 rounded-full"
                >
                  <MoreVertical className="h-4 w-4" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent className="w-40 bg-gray-900 border-gray-800 text-gray-300">
                <DropdownMenuItem 
                  onClick={handleEdit}
                  className="cursor-pointer hover:bg-gray-800 hover:text-white"
                >
                  <Edit className="mr-2 h-4 w-4" />
                  <span>编辑</span>
                </DropdownMenuItem>
                <DropdownMenuItem 
                  onClick={() => onShare?.(id)}
                  className="cursor-pointer hover:bg-gray-800 hover:text-white"
                >
                  <Share2 className="mr-2 h-4 w-4" />
                  <span>分享</span>
                </DropdownMenuItem>
                <DropdownMenuSeparator className="bg-gray-800" />
                <DropdownMenuItem 
                  onClick={() => onDelete?.(id)}
                  className="cursor-pointer text-red-500 hover:bg-red-900/20 hover:text-red-400"
                >
                  <Trash2 className="mr-2 h-4 w-4" />
                  <span>删除</span>
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
        
        {/* 内容区 */}
        <div 
          className="p-4 cursor-pointer"
          onClick={handleEdit}
        >
          <h3 className="text-lg font-semibold text-white mb-1 line-clamp-1">{title}</h3>
          <p className="text-sm text-gray-400 mb-3 line-clamp-2">{description}</p>
          
          {/* 更新时间 */}
          <div className="flex items-center text-xs text-gray-500">
            <Clock className="mr-1 h-3 w-3" />
            <span>更新于 {formattedDate}</span>
          </div>
        </div>
      </div>
    </motion.div>
  );
}