import React, { useMemo } from 'react';
import { 
  ChartBarIcon, 
  CheckCircleIcon, 
  ExclamationTriangleIcon, 
  LightBulbIcon,
  ClipboardDocumentCheckIcon 
} from '@heroicons/react/24/outline';
import { CharacterProfile, CharacterAnalysis } from '../types';

interface CharacterAnalyzerProps {
  characterProfile: CharacterProfile;
  onSuggestionAccept: (section: string, suggestion: string) => void;
}

const CharacterAnalyzer: React.FC<CharacterAnalyzerProps> = ({
  characterProfile,
  onSuggestionAccept
}) => {
  // 分析人物配置
  const analysis = useMemo((): CharacterAnalysis => {
    const { identity, motivation, personality, arc, pain_and_desire, tags_and_abilities } = characterProfile;

    // 计算完整性评分
    let completeness = 0;
    let totalFields = 0;

    // 检查各个部分的完整性
    const sections = [
      'motivation', 'personality', 'arc', 'identity', 'pain_and_desire',
      'tags_and_abilities', 'action_and_conflict', 'dialogue_and_relations',
      'highs_and_lows', 'transformation'
    ];

    sections.forEach(section => {
      const sectionData = characterProfile[section as keyof CharacterProfile];
      if (typeof sectionData === 'object') {
        const fields = Object.keys(sectionData);
        totalFields += fields.length;
        fields.forEach(field => {
          const value = (sectionData as any)[field];
          if (value && (typeof value === 'string' ? value.trim() : value.length > 0)) {
            completeness++;
          }
        });
      }
    });

    const completenessScore = Math.round((completeness / totalFields) * 100);

    // 一致性检查
    const motivationPersonalityConsistent = checkMotivationPersonalityConsistency();
    const personalityActionsConsistent = checkPersonalityActionsConsistency();
    const actionsGrowthConsistent = checkActionsGrowthConsistency();

    // 缺失元素检查
    const missingElements = [];
    if (!identity?.name) missingElements.push('角色姓名');
    if (!motivation?.core_desire) missingElements.push('核心渴望');
    if (!motivation?.deepest_fear) missingElements.push('最深恐惧');
    if ((personality?.primary_traits?.length || 0) === 0) missingElements.push('主要性格特质');
    if (!arc?.growth_direction) missingElements.push('成长方向');
    if ((pain_and_desire?.pain_points?.length || 0) === 0) missingElements.push('痛点缺陷');
    if (!pain_and_desire?.ultimate_goal) missingElements.push('终极目标');

    // 优势点
    const strengthPoints = [];
    if (identity?.name && identity?.age && identity?.occupation) strengthPoints.push('基本身份设定完整');
    if (motivation?.core_desire && motivation?.deepest_fear) strengthPoints.push('动机驱动明确');
    if ((personality?.primary_traits?.length || 0) >= 3) strengthPoints.push('性格特质丰富');
    if ((tags_and_abilities?.unique_tags?.length || 0) > 0) strengthPoints.push('角色标签鲜明');
    if ((pain_and_desire?.pain_points?.length || 0) > 0 && (pain_and_desire?.desires?.length || 0) > 0) strengthPoints.push('冲突设置到位');

    // 改进建议
    const improvementSuggestions = generateImprovementSuggestions();

    return {
      completeness_score: completenessScore,
      consistency_check: {
        motivation_personality: motivationPersonalityConsistent,
        personality_actions: personalityActionsConsistent,
        actions_growth: actionsGrowthConsistent
      },
      improvement_suggestions: improvementSuggestions,
      missing_elements: missingElements,
      strength_points: strengthPoints
    };

    // 检查动机与性格的一致性
    function checkMotivationPersonalityConsistency(): boolean {
      const { motivation, personality } = characterProfile;
      
      // 如果没有设置动机或性格，返回false
      if (!motivation?.core_desire || (personality?.primary_traits?.length || 0) === 0) {
        return false;
      }

      // 检查复仇动机是否与暴躁、冷酷等性格匹配
      if (motivation?.core_desire?.includes('复仇')) {
        const revengeTraits = ['冷酷', '坚定', '执着', '暴躁', '愤怒'];
        return personality?.primary_traits?.some(trait => 
          revengeTraits.some(revengeTrait => trait.includes(revengeTrait))
        ) || false;
      }

      // 检查守护动机是否与善良、勇敢等性格匹配  
      if (motivation?.core_desire?.includes('守护') || motivation?.core_desire?.includes('保护')) {
        const protectiveTraits = ['善良', '勇敢', '责任感', '忠诚', '坚强'];
        return personality?.primary_traits?.some(trait =>
          protectiveTraits.some(protectiveTrait => trait.includes(protectiveTrait))
        ) || false;
      }

      // 其他情况默认一致
      return true;
    }

    // 检查性格与行动的一致性
    function checkPersonalityActionsConsistency(): boolean {
      const { personality, action_and_conflict } = characterProfile;
      
      if ((personality?.primary_traits?.length || 0) === 0 || (action_and_conflict?.typical_actions?.length || 0) === 0) {
        return false;
      }

      // 检查冲动性格是否与快速行动匹配
      if (personality?.primary_traits?.some(trait => trait.includes('冲动') || trait.includes('急躁'))) {
        return action_and_conflict?.typical_actions?.some(action => 
          action.includes('快速') || action.includes('直接') || action.includes('冲动')
        ) || false;
      }

      // 检查冷静性格是否与观察分析匹配
      if (personality?.primary_traits?.some(trait => trait.includes('冷静') || trait.includes('理性'))) {
        return action_and_conflict?.typical_actions?.some(action =>
          action.includes('观察') || action.includes('分析') || action.includes('思考')
        ) || false;
      }

      return true;
    }

    // 检查行动与成长的一致性
    function checkActionsGrowthConsistency(): boolean {
      const { action_and_conflict, arc } = characterProfile;
      
      if ((action_and_conflict?.typical_actions?.length || 0) === 0 || !arc?.growth_direction) {
        return false;
      }

      // 简单的一致性检查：如果有成长方向，认为是一致的
      return (arc?.growth_direction?.length || 0) > 0;
    }

    // 生成改进建议
    function generateImprovementSuggestions(): string[] {
      const suggestions = [];

      // 基于缺失元素的建议
      if (!identity?.name) {
        suggestions.push('为角色设定一个有意义的姓名，最好能体现角色的特点或背景');
      }
      
      if (!motivation?.core_desire) {
        suggestions.push('明确角色的核心渴望，这是推动角色行动的根本动力');
      }

      if ((personality?.primary_traits?.length || 0) < 3) {
        suggestions.push('丰富角色的性格特质，建议设定至少3个主要特质以塑造立体形象');
      }

      if ((pain_and_desire?.pain_points?.length || 0) === 0) {
        suggestions.push('为角色设定痛点或缺陷，这是角色成长的起点和冲突来源');
      }

      if (!arc?.growth_direction) {
        suggestions.push('规划角色的成长方向，让角色在故事中有明确的变化轨迹');
      }

      // 基于一致性的建议
      if (!motivationPersonalityConsistent) {
        suggestions.push('检查动机与性格的匹配度，确保角色的渴望与性格特质相符');
      }

      if (!personalityActionsConsistent) {
        suggestions.push('确保性格特质与行动模式一致，让角色行为符合性格逻辑');
      }

      // 基于人物类型的建议
      if ((tags_and_abilities?.unique_tags?.length || 0) === 0) {
        suggestions.push('为角色添加独特标签，让角色更容易被读者记住');
      }

      if ((tags_and_abilities?.core_abilities?.length || 0) === 0) {
        suggestions.push('设定角色的核心能力，这是角色解决问题和推动剧情的工具');
      }

      return suggestions;
    }
  }, [characterProfile]);

  // 渲染评分圆环
  const renderScoreCircle = (score: number, label: string) => {
    const radius = 40;
    const circumference = 2 * Math.PI * radius;
    const strokeDasharray = circumference;
    const strokeDashoffset = circumference - (score / 100) * circumference;

    const getColor = (score: number) => {
      if (score >= 80) return '#10B981'; // green
      if (score >= 60) return '#F59E0B'; // yellow
      return '#EF4444'; // red
    };

    return (
      <div className="relative w-24 h-24">
        <svg className="w-24 h-24 transform -rotate-90" viewBox="0 0 100 100">
          <circle
            cx="50"
            cy="50"
            r={radius}
            fill="none"
            stroke="#E5E7EB"
            strokeWidth="8"
          />
          <circle
            cx="50"
            cy="50"
            r={radius}
            fill="none"
            stroke={getColor(score)}
            strokeWidth="8"
            strokeDasharray={strokeDasharray}
            strokeDashoffset={strokeDashoffset}
            strokeLinecap="round"
            className="transition-all duration-1000 ease-out"
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-lg font-bold text-gray-900">{score}</span>
          <span className="text-xs text-gray-600">{label}</span>
        </div>
      </div>
    );
  };

  // 渲染一致性检查
  const renderConsistencyCheck = (label: string, isConsistent: boolean) => (
    <div className="flex items-center justify-between py-2">
      <span className="text-sm text-gray-700">{label}</span>
      <div className={`flex items-center space-x-1 ${isConsistent ? 'text-green-600' : 'text-red-600'}`}>
        {isConsistent ? (
          <CheckCircleIcon className="w-4 h-4" />
        ) : (
          <ExclamationTriangleIcon className="w-4 h-4" />
        )}
        <span className="text-xs font-medium">
          {isConsistent ? '一致' : '需检查'}
        </span>
      </div>
    </div>
  );

  return (
    <div className="bg-white rounded-lg shadow-sm border border-gray-200 sticky top-8">
      {/* 头部 */}
      <div className="p-4 border-b border-gray-200">
        <h3 className="text-lg font-semibold text-gray-900 flex items-center space-x-2">
          <ChartBarIcon className="w-5 h-5" />
          <span>人物分析</span>
        </h3>
        <p className="text-sm text-gray-600 mt-1">分析角色配置的完整性和一致性</p>
      </div>

      {/* 完整性评分 */}
      <div className="p-4 border-b border-gray-200">
        <div className="flex items-center justify-center mb-4">
          {renderScoreCircle(analysis.completeness_score, '完整度')}
        </div>
        
        <div className="text-center">
          <p className="text-sm text-gray-600">
            {analysis.completeness_score >= 80 
              ? '角色配置非常完整，可以开始写作了！'
              : analysis.completeness_score >= 60
              ? '角色配置基本完整，建议完善一些细节。'
              : '角色配置还需要更多信息，建议继续完善。'
            }
          </p>
        </div>
      </div>

      {/* 一致性检查 */}
      <div className="p-4 border-b border-gray-200">
        <h4 className="text-sm font-semibold text-gray-900 mb-3 flex items-center space-x-1">
          <ClipboardDocumentCheckIcon className="w-4 h-4" />
          <span>一致性检查</span>
        </h4>
        
        <div className="space-y-1">
          {renderConsistencyCheck(
            '动机与性格', 
            analysis.consistency_check.motivation_personality
          )}
          {renderConsistencyCheck(
            '性格与行动', 
            analysis.consistency_check.personality_actions
          )}
          {renderConsistencyCheck(
            '行动与成长', 
            analysis.consistency_check.actions_growth
          )}
        </div>
      </div>

      {/* 优势点 */}
      {analysis.strength_points.length > 0 && (
        <div className="p-4 border-b border-gray-200">
          <h4 className="text-sm font-semibold text-gray-900 mb-3 flex items-center space-x-1 text-green-700">
            <CheckCircleIcon className="w-4 h-4" />
            <span>优势点</span>
          </h4>
          
          <div className="space-y-2">
            {analysis.strength_points.map((point, index) => (
              <div key={index} className="flex items-start space-x-2">
                <CheckCircleIcon className="w-3 h-3 text-green-500 mt-0.5 flex-shrink-0" />
                <span className="text-sm text-gray-700">{point}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 缺失元素 */}
      {analysis.missing_elements.length > 0 && (
        <div className="p-4 border-b border-gray-200">
          <h4 className="text-sm font-semibold text-gray-900 mb-3 flex items-center space-x-1 text-red-700">
            <ExclamationTriangleIcon className="w-4 h-4" />
            <span>缺失元素</span>
          </h4>
          
          <div className="space-y-2">
            {analysis.missing_elements.map((element, index) => (
              <div key={index} className="flex items-start space-x-2">
                <ExclamationTriangleIcon className="w-3 h-3 text-red-500 mt-0.5 flex-shrink-0" />
                <span className="text-sm text-gray-700">{element}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 改进建议 */}
      <div className="p-4">
        <h4 className="text-sm font-semibold text-gray-900 mb-3 flex items-center space-x-1">
          <LightBulbIcon className="w-4 h-4" />
          <span>改进建议</span>
        </h4>
        
        <div className="space-y-3">
          {analysis.improvement_suggestions.map((suggestion, index) => (
            <div key={index} className="bg-yellow-50 border border-yellow-200 rounded-lg p-3">
              <div className="flex items-start space-x-2">
                <LightBulbIcon className="w-4 h-4 text-yellow-600 mt-0.5 flex-shrink-0" />
                <div className="flex-1">
                  <p className="text-sm text-gray-700">{suggestion}</p>
                  <button
                    onClick={() => onSuggestionAccept('general', suggestion)}
                    className="mt-2 text-xs text-yellow-700 hover:text-yellow-800 font-medium"
                  >
                    应用建议 →
                  </button>
                </div>
              </div>
            </div>
          ))}
          
          {analysis.improvement_suggestions.length === 0 && (
            <div className="text-center py-4">
              <CheckCircleIcon className="w-8 h-8 text-green-500 mx-auto mb-2" />
              <p className="text-sm text-gray-600">角色配置良好，暂无改进建议！</p>
            </div>
          )}
        </div>
      </div>

      {/* 快速检查清单 */}
      <div className="p-4 bg-gray-50 rounded-b-lg">
        <h4 className="text-sm font-semibold text-gray-900 mb-3">快速检查清单</h4>
        <div className="grid grid-cols-1 gap-2 text-xs">
          {[
            { label: '基本身份', check: characterProfile.identity?.name && characterProfile.identity?.age },
            { label: '核心动机', check: characterProfile.motivation?.core_desire },
            { label: '性格特质', check: (characterProfile.personality?.primary_traits?.length || 0) > 0 },
            { label: '成长弧光', check: characterProfile.arc?.growth_direction },
            { label: '痛点设定', check: (characterProfile.pain_and_desire?.pain_points?.length || 0) > 0 },
            { label: '能力设定', check: (characterProfile.tags_and_abilities?.core_abilities?.length || 0) > 0 }
          ].map((item, index) => (
            <div key={index} className="flex items-center justify-between p-2 bg-white rounded border">
              <span className="text-gray-700">{item.label}</span>
              <span className={item.check ? 'text-green-600' : 'text-gray-400'}>
                {item.check ? '✓' : '○'}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default CharacterAnalyzer;