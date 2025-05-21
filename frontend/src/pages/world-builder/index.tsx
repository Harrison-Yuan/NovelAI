import { useState } from "react";
import { Helmet } from "react-helmet-async";

export default function WorldBuilderPage() {
  return (
    <>
      <Helmet>
        <title>世界观构建 | AINovel</title>
      </Helmet>
      <div className="min-h-screen bg-gray-900 text-white p-6 md:p-8">
        <div 
          className="max-w-7xl mx-auto animate-fade-in"
        >
          <div className="flex items-center justify-between mb-8">
            <h1 className="text-3xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-blue-400 to-indigo-600">
              世界观构建系统
            </h1>
          </div>
          
          <p className="text-gray-300 mb-8">
            欢迎使用世界观构建系统(World-Builder)。此模块帮助您创建丰富、一致的故事世界，建立完整的世界观体系。
          </p>
          
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {/* 未来将添加世界观构建的子功能模块卡片 */}
          </div>
        </div>
      </div>
    </>
  );
}