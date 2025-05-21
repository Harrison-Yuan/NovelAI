import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import WorkStepNavigation from '../components/WorkStepNavigation';

// 小说类型定义
interface Genre {
  id: string;
  name: string;
  description: string;
}

// 小说风格定义
interface Style {
  id: string;
  name: string;
  description: string;
}

// 页面数据结构
interface GenreData {
  selectedGenre: string;
  selectedStyle: string;
  customSettings: {
    isForYoungAdults: boolean;
    includeMaturity: boolean;
    traditionalStructure: boolean;
  };
}

// 模拟数据
const genres: Genre[] = [
  { 
    id: 'fantasy', 
    name: '奇幻', 
    description: '包含魔法、超自然元素或其他不存在于现实世界的力量。' 
  },
  { 
    id: 'scifi', 
    name: '科幻', 
    description: '涉及未来科技发展、太空探索、时间旅行、平行宇宙等。' 
  },
  { 
    id: 'romance', 
    name: '言情', 
    description: '以爱情关系为核心，专注于情感发展和浪漫互动。' 
  },
  { 
    id: 'wuxia', 
    name: '武侠', 
    description: '以古代中国为背景，含武术、侠义精神、江湖规则等元素。' 
  },
  { 
    id: 'historical', 
    name: '历史', 
    description: '基于历史事件或时期，可能包含虚构人物或情节。' 
  }
];

const styles: Style[] = [
  { 
    id: 'epic', 
    name: '史诗', 
    description: '宏大场景，多条线索，复杂世界观，通常篇幅较长。' 
  },
  { 
    id: 'humorous', 
    name: '幽默', 
    description: '轻松诙谐，充满笑点，讽刺或滑稽的表现手法。' 
  },
  { 
    id: 'dark', 
    name: '黑暗', 
    description: '沉重主题，紧张氛围，可能涉及暴力或道德困境。' 
  },
  { 
    id: 'realistic', 
    name: '现实主义', 
    description: '注重描写真实生活，关注社会问题和人物心理。' 
  },
  { 
    id: 'experimental', 
    name: '实验性', 
    description: '打破传统叙事结构，使用创新技巧和非常规表达方式。' 
  }
];

const GenrePage: React.FC = () => {
  const navigate = useNavigate();
  const [genreData, setGenreData] = useState<GenreData>({
    selectedGenre: '',
    selectedStyle: '',
    customSettings: {
      isForYoungAdults: false,
      includeMaturity: false,
      traditionalStructure: true
    }
  });

  // 获取当前选中类型的描述
  const selectedGenreDescription = genres.find(g => g.id === genreData.selectedGenre)?.description || '';
  
  // 获取当前选中风格的描述
  const selectedStyleDescription = styles.find(s => s.id === genreData.selectedStyle)?.description || '';

  const handleSaveAndContinue = () => {
    // 保存数据到全局状态
    console.log('保存类型配置数据:', genreData);
    
    // 导航到下一步
    navigate('/workspace/works/create/worldbuilding');
  };

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-indigo-600 mb-6">选择小说类型与风格</h1>
      
      {/* 步骤导航 */}
      <WorkStepNavigation currentStep="genre" />
      
      <div className="bg-gray-800 rounded-lg p-4 mb-6">
        <p className="text-gray-300">
          选择适合你作品的类型和写作风格，这将帮助读者更好地理解和分类你的作品。
        </p>
      </div>
      
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* 小说类型选择区域 */}
        <div>
          <h2 className="text-xl font-semibold text-white mb-4">小说类型</h2>
          <div className="space-y-3">
            {genres.map(genre => (
              <div 
                key={genre.id}
                className={`p-3 rounded-md cursor-pointer transition-colors ${
                  genreData.selectedGenre === genre.id 
                    ? 'bg-indigo-700 border-2 border-indigo-400' 
                    : 'bg-gray-700 hover:bg-gray-600'
                }`}
                onClick={() => setGenreData({...genreData, selectedGenre: genre.id})}
              >
                <h3 className="font-medium text-white">{genre.name}</h3>
                {genreData.selectedGenre === genre.id && (
                  <p className="mt-1 text-sm text-gray-300">{genre.description}</p>
                )}
              </div>
            ))}
          </div>
          
          {/* 选中类型描述 */}
          {genreData.selectedGenre && (
            <div className="mt-4 p-3 bg-gray-800 rounded-md">
              <p className="text-gray-300 text-sm">{selectedGenreDescription}</p>
            </div>
          )}
        </div>
        
        {/* 写作风格选择区域 */}
        <div>
          <h2 className="text-xl font-semibold text-white mb-4">写作风格</h2>
          <div className="space-y-3">
            {styles.map(style => (
              <div 
                key={style.id}
                className={`p-3 rounded-md cursor-pointer transition-colors ${
                  genreData.selectedStyle === style.id 
                    ? 'bg-purple-700 border-2 border-purple-400' 
                    : 'bg-gray-700 hover:bg-gray-600'
                }`}
                onClick={() => setGenreData({...genreData, selectedStyle: style.id})}
              >
                <h3 className="font-medium text-white">{style.name}</h3>
                {genreData.selectedStyle === style.id && (
                  <p className="mt-1 text-sm text-gray-300">{style.description}</p>
                )}
              </div>
            ))}
          </div>
          
          {/* 选中风格描述 */}
          {genreData.selectedStyle && (
            <div className="mt-4 p-3 bg-gray-800 rounded-md">
              <p className="text-gray-300 text-sm">{selectedStyleDescription}</p>
            </div>
          )}
        </div>
      </div>
      
      {/* 额外设置选项 */}
      <div className="mt-8">
        <h2 className="text-xl font-semibold text-white mb-4">额外设置</h2>
        <div className="bg-gray-700 rounded-lg p-4 space-y-4">
          <div className="flex items-center">
            <input
              type="checkbox"
              id="youngAdult"
              className="h-4 w-4 text-indigo-600 focus:ring-indigo-500 border-gray-300 rounded"
              checked={genreData.customSettings.isForYoungAdults}
              onChange={(e) => setGenreData({
                ...genreData,
                customSettings: {
                  ...genreData.customSettings,
                  isForYoungAdults: e.target.checked
                }
              })}
            />
            <label htmlFor="youngAdult" className="ml-2 block text-sm text-gray-300">
              面向青少年读者（YA小说）
            </label>
          </div>
          
          <div className="flex items-center">
            <input
              type="checkbox"
              id="mature"
              className="h-4 w-4 text-indigo-600 focus:ring-indigo-500 border-gray-300 rounded"
              checked={genreData.customSettings.includeMaturity}
              onChange={(e) => setGenreData({
                ...genreData,
                customSettings: {
                  ...genreData.customSettings,
                  includeMaturity: e.target.checked
                }
              })}
            />
            <label htmlFor="mature" className="ml-2 block text-sm text-gray-300">
              包含成人主题（暴力、性等）
            </label>
          </div>
          
          <div className="flex items-center">
            <input
              type="checkbox"
              id="traditional"
              className="h-4 w-4 text-indigo-600 focus:ring-indigo-500 border-gray-300 rounded"
              checked={genreData.customSettings.traditionalStructure}
              onChange={(e) => setGenreData({
                ...genreData,
                customSettings: {
                  ...genreData.customSettings,
                  traditionalStructure: e.target.checked
                }
              })}
            />
            <label htmlFor="traditional" className="ml-2 block text-sm text-gray-300">
              使用传统叙事结构（三幕剧）
            </label>
          </div>
        </div>
      </div>
      
      {/* 导航按钮 */}
      <div className="mt-8 flex justify-between">
        <button
          type="button"
          className="px-4 py-2 bg-gray-600 hover:bg-gray-700 rounded-md text-white transition-colors"
          onClick={() => navigate('/workspace/works/create/inspiration')}
        >
          返回
        </button>
        <button
          type="button"
          className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 rounded-md text-white transition-colors"
          onClick={handleSaveAndContinue}
          disabled={!genreData.selectedGenre || !genreData.selectedStyle}
        >
          保存并继续
        </button>
      </div>
    </div>
  );
};

export default GenrePage; 