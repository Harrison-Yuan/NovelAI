import React, { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { getWorkCharacterConfig, getWorkCharacterList, getCharacterDetail } from '@/api/works';
import { saveCharacterProfile, updateCharacterProfile } from '@/api/characters';
import { validateWorkId } from '@/utils/workIdValidator';
import { CHARACTER_TYPES, SPEECH_STYLES } from './constants';
import CharacterSinglePageForm from './components/CharacterSinglePageForm';
import { UserIcon, HeartIcon, BoltIcon } from '@heroicons/react/24/outline';
import { CharacterProfile } from './types';
import { getGenreDisplayName, getStyleDisplayName } from '@/utils/labelMapping';
import { Select, SelectOption } from '@/components/ui/select';
import { callBackendDeepSeek, CallType } from '@/api/deepseek';
import { UniversalActionBar } from '@/components/common';
import { ConfigPageLayout } from '@/components/common/ConfigPageLayout';
import { WORK_CREATION_STEPS } from '@/components/common/WorkCreationMenu';
import { useNavigate, useLocation } from 'react-router-dom';
import { Trash2 } from 'lucide-react';
import { message } from '@/components/ui/message';
import { deleteCharacter } from '@/api/characters';
import { useCurrentWork } from '@/hooks/useCurrentWork';

interface CharacterBuildingPageProps {
  workId?: string;
  workBasicInfo?: {
    workTitle?: string;
    selectedGenre?: string;
    selectedStyle?: string;
  };
}

// AI生成的角色数据接口
interface AIGeneratedCharacterData {
  [key: string]: any;
  identity?: {
    name?: string;
    age?: number;
    gender?: string;
    occupation?: string;
    social_status?: string;
    family_background?: string;
    growth_experience?: string;
    special_encounters?: string[];
  };
  pain_and_desire?: {
    pain_points?: string[];
    core_wound?: string;
    unresolved_issues?: string[];
    desires?: string[];
    ultimate_goal?: string;
  };
  tags_and_abilities?: {
    unique_tags?: string[];
    memorable_traits?: string[];
    core_abilities?: string[];
    special_talents?: string[];
    golden_fingers?: string[];
  };
  action_and_conflict?: {
    typical_actions?: string[];
    decision_patterns?: string[];
    conflict_responses?: string[];
    moral_choices?: string[];
    crisis_behaviors?: string[];
  };
  dialogue_and_relations?: {
    speaking_style?: string;
    catchphrases?: string[];
    vocabulary_style?: string;
    relationship_patterns?: {
      with_allies?: string;
      with_enemies?: string;
      with_lovers?: string;
      with_family?: string;
    };
  };
  highs_and_lows?: {
    highlight_moments?: {
      description?: string;
      impact?: string;
      reader_emotion?: string;
    }[];
    low_valley_moments?: {
      description?: string;
      growth_trigger?: string;
      recovery_method?: string;
    }[];
    emotional_curve?: string;
  };
  transformation?: {
    growth_completion?: string;
    pain_resolution?: string;
    desire_fulfillment?: string;
    character_changes?: {
      before?: string;
      after?: string;
      evidence?: string;
    }[];
    final_realization?: string;
  };
}

const CharacterBuildingPage: React.FC<CharacterBuildingPageProps> = ({
  workId: propsWorkId,
  workBasicInfo
}) => {
  const { currentWork, getCurrentWorkId } = useCurrentWork();
  const navigate = useNavigate();
  const location = useLocation();
  // 移除步骤切换逻辑，改为单页面显示
  
  // 获取全局状态
  const globalWorkId = currentWork?.id;
  const isCreatePath = location.pathname.includes('/create/');
  
  // 判断模式：有全局作品ID则为编辑模式，否则为创建模式
  const workId = globalWorkId;

  const [currentWorkflowStep] = useState(2);
  const [selectedCharacterType, setSelectedCharacterType] = useState<string>('');
  // 添加作品完整配置状态
  const [fullWorkConfig, setFullWorkConfig] = useState<any>(null);
  const [isSaving, setIsSaving] = useState(false);
  // 添加角色相关状态
  const [existingCharacters, setExistingCharacters] = useState<any[]>([]);
  const [currentCharacterId, setCurrentCharacterId] = useState<string | null>(null);
  const [isEditingExisting, setIsEditingExisting] = useState(false);
  const [characterProfile, setCharacterProfile] = useState<CharacterProfile>({
    // 角色类型
    character_type: '',
    
    // 三要素核心
    motivation: {
      core_desire: '',
      deepest_fear: '',
      driving_force: '',
      motivation_description: ''
    },
    personality: {
      primary_traits: [],
      secondary_traits: [],
      behavior_patterns: [],
      speech_style: '',
      emotional_response: ''
    },
    arc: {
      starting_point: '',
      growth_direction: '',
      key_transformations: [],
      final_state: '',
      growth_catalyst: ''
    },
    
    // 七步框架
    identity: {
      name: '',
      age: 0,
      gender: '',
      occupation: '',
      social_status: '',
      family_background: '',
      growth_experience: '',
      special_encounters: []
    },
    pain_and_desire: {
      pain_points: [],
      core_wound: '',
      unresolved_issues: [],
      desires: [],
      ultimate_goal: ''
    },
    tags_and_abilities: {
      unique_tags: [],
      memorable_traits: [],
      core_abilities: [],
      special_talents: [],
      golden_fingers: []
    },
    action_and_conflict: {
      typical_actions: [],
      decision_patterns: [],
      conflict_responses: [],
      moral_choices: [],
      crisis_behaviors: []
    },
    dialogue_and_relations: {
      speaking_style: 'logical',
      catchphrases: [],
      vocabulary_style: '',
      relationship_patterns: {
        with_allies: '',
        with_enemies: '',
        with_lovers: '',
        with_family: ''
      }
    },
    highs_and_lows: {
      highlight_moments: [],
      low_valley_moments: [],
      emotional_curve: ''
    },
    transformation: {
      growth_completion: '',
      pain_resolution: '',
      desire_fulfillment: '',
      character_changes: [],
      final_realization: ''
    },
    
    // 元数据
    version: 1
  });


  const [error, setError] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  // 删除角色
  const handleDeleteCharacter = async (characterId: string) => {
    if (!characterId) {
      message.error('无效的角色ID');
      return;
    }

    // 确认删除
    if (!window.confirm('确定要删除这个角色吗？此操作不可撤销。')) {
      return;
    }

    setIsDeleting(true);
    try {
      const response = await deleteCharacter(characterId);
      if (response.success) {
        message.success('删除角色成功');
        
        // 从现有角色列表中移除已删除的角色
        setExistingCharacters(prev => prev.filter(char => char.id !== characterId));
        
        // 如果删除的是当前编辑的角色，重置状态
        if (currentCharacterId === characterId) {
          setCurrentCharacterId(null);
          setIsEditingExisting(false);
          setSelectedCharacterType('');
          // 重置角色配置为默认值
          setCharacterProfile({
            character_type: '',
            motivation: { core_desire: '', deepest_fear: '', driving_force: '', motivation_description: '' },
            personality: { primary_traits: [], secondary_traits: [], behavior_patterns: [], speech_style: '', emotional_response: '' },
            arc: { starting_point: '', growth_direction: '', key_transformations: [], final_state: '', growth_catalyst: '' },
            identity: { name: '', age: 0, gender: '', occupation: '', social_status: '', family_background: '', growth_experience: '', special_encounters: [] },
            pain_and_desire: { pain_points: [], core_wound: '', unresolved_issues: [], desires: [], ultimate_goal: '' },
            tags_and_abilities: { unique_tags: [], memorable_traits: [], core_abilities: [], special_talents: [], golden_fingers: [] },
            action_and_conflict: { typical_actions: [], decision_patterns: [], conflict_responses: [], moral_choices: [], crisis_behaviors: [] },
            dialogue_and_relations: { speaking_style: '', catchphrases: [], vocabulary_style: '', relationship_patterns: { with_allies: '', with_enemies: '', with_lovers: '', with_family: '' } },
            highs_and_lows: { highlight_moments: [], low_valley_moments: [], emotional_curve: '' },
            transformation: { growth_completion: '', pain_resolution: '', desire_fulfillment: '', character_changes: [], final_realization: '' },
            version: 1
          });
        }
      } else {
        message.error(response.message || '删除角色失败');
      }
    } catch (error: any) {
      console.error('删除角色失败:', error);
      message.error(error.message || '删除角色失败');
    } finally {
      setIsDeleting(false);
    }
  };

  // 加载角色数据进行编辑
  const loadCharacterForEditing = (character: any) => {

    
    setCurrentCharacterId(character.id);
    setIsEditingExisting(true);
    
    // 如果角色有character_profile数据，则加载到表单中
    if (character.character_profile && typeof character.character_profile === 'object') {
      setCharacterProfile(prev => {
        // 深度合并角色档案数据
        const mergedProfile = { ...prev };
        
        // 遍历character_profile的每个字段，进行深度合并
        Object.keys(character.character_profile).forEach(key => {
          if (character.character_profile[key] && typeof character.character_profile[key] === 'object') {
            const profileKey = key as keyof CharacterProfile;
            const currentSection = mergedProfile[profileKey];
            if (typeof currentSection === 'object' && currentSection !== null) {
              (mergedProfile as any)[profileKey] = {
                ...currentSection,
                ...character.character_profile[key]
              };
            }
          } else if (character.character_profile[key] !== undefined) {
            (mergedProfile as any)[key] = character.character_profile[key];
          }
        });
        
        // 更新版本号
        mergedProfile.version = (mergedProfile.version || 0) + 1;
        
        return mergedProfile;
      });
      

       
       // 同步角色类型到选择器
       if (character.character_profile.character_type) {
         setSelectedCharacterType(character.character_profile.character_type);
 
       } else {
         setSelectedCharacterType('');
 
       }
    } else {

      // 如果没有详细档案，至少设置基本信息
      setCharacterProfile(prev => ({
        ...prev,
        identity: {
          ...prev.identity,
          name: character.name || '',
        },
        version: (prev.version || 0) + 1
      }));
      // 重置角色类型选择器
      setSelectedCharacterType('');
    }
  };

  // 在组件加载时获取作品配置信息
  useEffect(() => {
    const fetchWorkConfig = async () => {
      if (!workId) {
  
        return;
      }
      
      try {
    
        
        // 使用验证工具验证workId
        const validation = validateWorkId(workId);
        if (!validation.isValid) {
          console.error('无效的workId:', validation.message);
          setError(validation.message || '无效的作品ID');
          return;
        }
        
        // 先获取作品的基本配置（主题和世界观）
        const configResponse = await getWorkCharacterConfig(workId);
  
        
        if (configResponse.success) {
          setFullWorkConfig(configResponse.data);
  
        }
        
        // 然后获取角色列表
        const characterListResponse = await getWorkCharacterList(workId);

        
        if (characterListResponse.success && characterListResponse.data) {
          const characterListData = characterListResponse.data;
          const characters = characterListData.characters || [];

          
          setExistingCharacters(characters);
          
          // 如果有角色，获取第一个角色的详细信息
          if (characters.length > 0) {
            const firstCharacter = characters[0];

            
            try {
              const characterDetailResponse = await getCharacterDetail(workId, firstCharacter.id);
  
              
              if (characterDetailResponse.success && characterDetailResponse.data) {
                const characterDetail = characterDetailResponse.data;
  
                
                // 加载角色详细信息进行编辑
                loadCharacterForEditing(characterDetail);
              } else {
                console.error('获取角色详细信息失败:', characterDetailResponse.message);
                // 即使获取详细信息失败，也可以加载基本信息
                loadCharacterForEditing(firstCharacter);
              }
            } catch (detailErr: any) {
              console.error('获取角色详细信息异常:', detailErr);
              // 即使获取详细信息失败，也可以加载基本信息
              loadCharacterForEditing(firstCharacter);
            }
          } else {

            setIsEditingExisting(false);
          }
        } else {
          console.error('获取角色列表失败:', characterListResponse.message);
          setError(characterListResponse.message || '获取角色列表失败');
        }
      } catch (err: any) {
        console.error('获取作品配置异常:', err);
        setError(err.message || '获取作品配置失败');
      }
    };

    fetchWorkConfig();
  }, [workId]);



  // 移除步骤切换处理函数

  // 处理人物类型选择
  const handleCharacterTypeSelect = (typeId: string) => {
    setSelectedCharacterType(typeId);
    const characterType = CHARACTER_TYPES.find(t => t.id === typeId);
    if (characterType) {
      // 根据人物类型预填充一些默认值
      setCharacterProfile(prev => ({
        ...prev,
        character_type: typeId,
        personality: {
          ...prev.personality,
          primary_traits: characterType.common_traits.slice(0, 3)
        },
        arc: {
          ...prev.arc,
          growth_direction: characterType.growth_patterns[0] || ''
        }
      }));
      
  
    }
  };

  // 处理配置更新
  const handleProfileUpdate = (section: string, data: any) => {
    setCharacterProfile(prev => {
      const currentSection = prev[section as keyof CharacterProfile];
      const sectionData = (typeof currentSection === 'object' && currentSection !== null) ? currentSection : {};
      
      return {
        ...prev,
        [section]: { ...sectionData, ...data }
      };
    });
  };

  // 生成AI建议
  const handleGenerateAISuggestion = async (section: string) => {
    try {
      // 构建完整的作品配置信息
      let workConfigText = '';
      if (fullWorkConfig) {
        const configLines = [];
        
        // 基础信息
        if (fullWorkConfig.stepTheme) {
          const theme = fullWorkConfig.stepTheme;
          if (theme.work_name) configLines.push(`作品名称：${theme.work_name}`);
          if (theme.novel_genre) {
            const genreDisplayName = getGenreDisplayName(theme.novel_genre);
            configLines.push(`小说类型：${genreDisplayName}`);
          }
          if (theme.writing_style) {
            const styleDisplayName = getStyleDisplayName(theme.writing_style);
            configLines.push(`写作风格：${styleDisplayName}`);
          }
        }
        
        // 世界观信息
        if (fullWorkConfig.stepWorld) {
          const world = fullWorkConfig.stepWorld;
          if (world.env && world.env.length > 0) {
            configLines.push(`环境设定：${world.env.join('、')}`);
          }
          if (world.soc && world.soc.length > 0) {
            configLines.push(`社会结构：${world.soc.join('、')}`);
          }
          if (world.rules && world.rules.length > 0) {
            configLines.push(`规则体系：${world.rules.join('、')}`);
          }
          if (world.history && world.history.length > 0) {
            configLines.push(`历史背景：${world.history.join('、')}`);
          }
        }
        
        if (configLines.length > 0) {
          workConfigText = `\n作品完整配置：
${configLines.join('\n')}
`;
        }
      }

      // 构建人物类型信息
      let characterTypeText = '';
      if (selectedCharacterType) {
        const charType = CHARACTER_TYPES.find(t => t.id === selectedCharacterType);
        if (charType) {
          characterTypeText = `\n人物类型：${charType.name}
类型特点：${charType.description}
典型动机：${charType.typical_motivations.join('、')}
常见特质：${charType.common_traits.join('、')}
`;
        }
      }

      // 已有人物信息
      let existingInfoText = '';
      if (characterProfile.identity?.name) {
        const identity = characterProfile.identity;
        const infoLines = [];
        if (identity?.name) infoLines.push(`姓名：${identity.name}`);
        if (identity?.age) infoLines.push(`年龄：${identity.age}`);
        if (identity?.gender) infoLines.push(`性别：${identity.gender}`);
        if (identity?.occupation) infoLines.push(`职业：${identity.occupation}`);
        if (identity?.social_status) infoLines.push(`社会地位：${identity.social_status}`);
        
        if (infoLines.length > 0) {
          existingInfoText = `\n已有人物信息：
${infoLines.join('\n')}
`;
        }
      }

      // 构建针对特定section的详细提示词
      const sectionSpecificPrompt = getSectionDetailedPrompt(section);
      
      const prompt = `作为专业的小说人物塑造专家，请为以下人物的${getSectionName(section)}提供详细的JSON格式数据：
${workConfigText}${characterTypeText}${existingInfoText}

任务要求：
1. 内容要符合${fullWorkConfig?.stepTheme?.novel_genre ? getGenreDisplayName(fullWorkConfig.stepTheme.novel_genre) : '现代'}类型小说的特点
2. 体现${fullWorkConfig?.stepTheme?.writing_style ? getStyleDisplayName(fullWorkConfig.stepTheme.writing_style) : '现实'}的写作风格
3. 人物要立体饱满，避免脸谱化
4. 必须返回严格的JSON格式数据
5. 生成的内容要符合中国读者的审美和价值观

${sectionSpecificPrompt}

请直接返回符合以上结构的JSON数据，不要包含任何其他文字说明。`;



      // 调用AI API
      const response = await callBackendDeepSeek(
        prompt,
        CallType.CHARACTER_CREATE,
        undefined, // promptTemplate
        undefined, // sessionId
        `character-building-${workId}-${section}` // sessionName
      );

      if (response.success && response.data?.content) {
        try {
          // 解析AI返回的JSON数据
          const aiData = JSON.parse(response.data.content);
  
          
          // 自动填入对应的表单字段
          await fillAIDataToForm(section, aiData);
          

        } catch (parseError) {
          console.error('解析AI返回数据失败:', parseError);
  
          
          // 尝试处理可能的格式问题
          try {
            // 提取可能被包裹在markdown代码块中的JSON
            const content = response.data.content;
            const jsonMatch = content.match(/```json\n([\s\S]*?)\n```/) || content.match(/```\n([\s\S]*?)\n```/);
            if (jsonMatch && jsonMatch[1]) {
              const aiData = JSON.parse(jsonMatch[1]);
              await fillAIDataToForm(section, aiData);
    
            } else {
              throw new Error('无法提取有效的JSON数据');
            }
          } catch (secondParseError) {
            console.error('二次解析也失败:', secondParseError);
            alert('AI生成的数据格式有误，请重试');
          }
        }
      } else {
        console.error('AI API调用失败:', response);
        alert(response.message || 'AI生成失败，请重试');
      }

    } catch (error) {
      console.error('AI生成失败:', error);
      alert('AI生成失败，请重试');
    } finally {
      // AI生成完成
    }
  };

  // 将AI生成的数据填入表单
  const fillAIDataToForm = async (section: string, aiData: AIGeneratedCharacterData) => {
    try {
      if (aiData[section]) {
        // 更新对应section的数据
        handleProfileUpdate(section, aiData[section]);

      } else {

      }
    } catch (error) {
      console.error('填入AI数据失败:', error);
    }
  };

  // 获取章节名称
  const getSectionName = (section: string): string => {
    const sectionMap: { [key: string]: string } = {
      'motivation': '人物动机',
      'personality': '性格特质',
      'arc': '成长弧光',
      'identity': '身份背景',
      'pain_and_desire': '痛点渴望',
      'tags_and_abilities': '标签能力',
      'action_and_conflict': '行动冲突',
      'dialogue_and_relations': '对话关系',
      'highs_and_lows': '高光低谷',
      'transformation': '弧光蜕变'
    };
    return sectionMap[section] || section;
  };



  // 获取针对特定section的详细提示词
  const getSectionDetailedPrompt = (section: string): string => {
    const promptMap: { [key: string]: string } = {
      'identity': `请生成identity对象，包含以下字段的JSON格式：
{
  "identity": {
    "name": "角色姓名（符合背景设定）",
    "age": 具体年龄数字,
    "gender": "性别",
    "occupation": "职业（符合世界观设定）",
    "social_status": "社会地位描述",
    "family_background": "家庭背景详细描述",
    "growth_experience": "成长经历描述",
    "special_encounters": ["特殊遭遇1", "特殊遭遇2", "特殊遭遇3"]
  }
}`,
      'pain_and_desire': `请生成pain_and_desire对象，包含以下字段的JSON格式：
{
  "pain_and_desire": {
    "pain_points": ["痛点1", "痛点2", "痛点3"],
    "core_wound": "核心创伤详细描述",
    "unresolved_issues": ["未解决问题1", "未解决问题2"],
    "desires": ["渴望1", "渴望2", "渴望3"],
    "ultimate_goal": "终极目标描述"
  }
}`,
      'tags_and_abilities': `请生成tags_and_abilities对象，包含以下字段的JSON格式：
{
  "tags_and_abilities": {
    "unique_tags": ["独特标签1", "独特标签2", "独特标签3"],
    "memorable_traits": ["易记特征1", "易记特征2"],
    "core_abilities": ["核心能力1", "核心能力2"],
    "special_talents": ["特殊天赋1", "特殊天赋2"],
    "golden_fingers": ["金手指能力1", "金手指能力2"]
  }
}`,
      'action_and_conflict': `请生成action_and_conflict对象，包含以下字段的JSON格式：
{
  "action_and_conflict": {
    "typical_actions": ["典型行动1", "典型行动2", "典型行动3"],
    "decision_patterns": ["决策模式1", "决策模式2"],
    "conflict_responses": ["冲突应对1", "冲突应对2"],
    "moral_choices": ["道德选择1", "道德选择2"],
    "crisis_behaviors": ["危机行为1", "危机行为2"]
  }
}`,
      'dialogue_and_relations': (() => {
        // 获取用户选择的说话风格
        const selectedSpeakingStyle = characterProfile.dialogue_and_relations?.speaking_style;
        let stylePrompt = '';
        
        if (selectedSpeakingStyle) {
          const styleOption = SPEECH_STYLES.find(style => style.id === selectedSpeakingStyle);
          if (styleOption) {
            stylePrompt = `\n\n注意：角色的说话风格应该体现"${styleOption.name}"的特点：${styleOption.description}。请在生成口头禅、用词风格和关系模式时融入这种说话风格的特征。`;
          }
        }
        
        return `请生成dialogue_and_relations对象，包含以下字段的JSON格式：
{
  "dialogue_and_relations": {
    "catchphrases": ["口头禅1", "口头禅2", "口头禅3"],
    "vocabulary_style": "用词风格描述",
    "relationship_patterns": {
      "with_allies": "与盟友的关系模式",
      "with_enemies": "与敌人的关系模式",
      "with_lovers": "与恋人的关系模式",
      "with_family": "与家人的关系模式"
    }
  }
}${stylePrompt}`;
      })(),
      'highs_and_lows': `请生成highs_and_lows对象，包含以下字段的JSON格式：
{
  "highs_and_lows": {
    "highlight_moments": [
      {"description": "高光时刻描述1", "impact": "影响描述1", "reader_emotion": "读者情感1"},
      {"description": "高光时刻描述2", "impact": "影响描述2", "reader_emotion": "读者情感2"}
    ],
    "low_valley_moments": [
      {"description": "低谷时刻描述1", "growth_trigger": "成长触发点1", "recovery_method": "恢复方法1"},
      {"description": "低谷时刻描述2", "growth_trigger": "成长触发点2", "recovery_method": "恢复方法2"}
    ],
    "emotional_curve": "情感曲线变化描述"
  }
}`,
      'transformation': `请生成transformation对象，包含以下字段的JSON格式：
{
  "transformation": {
    "growth_completion": "成长完成度描述",
    "pain_resolution": "痛点解决方式",
    "desire_fulfillment": "渴望实现过程",
    "character_changes": [
      {"before": "变化前状态1", "after": "变化后状态1", "evidence": "变化证据1"},
      {"before": "变化前状态2", "after": "变化后状态2", "evidence": "变化证据2"}
    ],
    "final_realization": "最终觉悟描述"
  }
}`
    };
    return promptMap[section] || '';
  };

  // 计算完成度
  const calculateCompleteness = (): number => {
    let total = 0;
    let completed = 0;

    // 检查各个部分的完成度
    const sections = [
      'motivation', 'personality', 'arc', 'identity', 'pain_and_desire',
      'tags_and_abilities', 'action_and_conflict', 'dialogue_and_relations',
      'highs_and_lows', 'transformation'
    ];

    sections.forEach(section => {
      const sectionData = characterProfile[section as keyof CharacterProfile];
      if (typeof sectionData === 'object') {
        const fields = Object.keys(sectionData);
        total += fields.length;
        fields.forEach(field => {
          const value = (sectionData as any)[field];
          if (value && (typeof value === 'string' ? value.trim() : value.length > 0)) {
            completed++;
          }
        });
      }
    });

    return Math.round((completed / total) * 100);
  };

  const completeness = calculateCompleteness();

  // 保存角色配置
  const handleSaveCharacter = async () => {
    if (!workId) {
      message.error('缺少作品ID，无法保存');
      return false;
    }

    setIsSaving(true);
    try {
      let response;
      
      if (isEditingExisting && currentCharacterId) {
        // 更新现有角色
  
        response = await updateCharacterProfile(currentCharacterId, characterProfile);
      } else {
        // 创建新角色
  
        response = await saveCharacterProfile(workId, characterProfile);
        
        // 如果创建成功，更新状态
        if (response.success && response.data?.id) {
          setCurrentCharacterId(response.data.id);
          setIsEditingExisting(true);
          
          // 重新获取角色列表以更新界面
          const configResponse = await getWorkCharacterConfig(workId);
          if (configResponse.success && configResponse.data) {
            setExistingCharacters(configResponse.data.characters);
          }
        }
      }
      
      if (response.success) {
        message.success(isEditingExisting ? '角色更新成功' : '角色创建成功');
        return true;
      } else {
        message.error(response.message || '保存失败');
        return false;
      }
    } catch (error: any) {
      console.error('保存角色配置失败:', error);
      message.error(error.message || '保存失败');
      return false;
    } finally {
      setIsSaving(false);
    }
  };

  // 过滤出有内容的字段
  const filterNonEmptyFields = (data: any): any => {
    if (!data || typeof data !== 'object') return data;
    
    const filtered: any = {};
    
    for (const [key, value] of Object.entries(data)) {
      if (Array.isArray(value)) {
        // 数组类型：只保存非空数组
        if (value.length > 0) {
          filtered[key] = value;
        }
      } else if (typeof value === 'object' && value !== null) {
        // 对象类型：递归过滤
        const filteredSubObject = filterNonEmptyFields(value);
        if (Object.keys(filteredSubObject).length > 0) {
          filtered[key] = filteredSubObject;
        }
      } else if (typeof value === 'string') {
        // 字符串类型：只保存非空字符串
        if (value.trim() !== '') {
          filtered[key] = value;
        }
      } else if (typeof value === 'number') {
        // 数字类型：只保存非零数字
        if (value !== 0) {
          filtered[key] = value;
        }
      } else if (value !== null && value !== undefined) {
        // 其他类型：保存非null和非undefined的值
        filtered[key] = value;
      }
    }
    
    return filtered;
  };

  // 保存特定section的数据（只保存有内容的字段）


  // 人物类型选项
  const characterTypeOptions: SelectOption[] = CHARACTER_TYPES.map(type => ({
    label: type.name,
    value: type.id
  }));

  return (
    <ConfigPageLayout
      title="角色塑造"
      description="创建立体饱满的角色形象，设计角色的外貌、性格、背景和关系"
      icon={UserIcon}
      contentWidth="wide"
      spacing="comfortable"
      background="subtle"
      useHIGStyles={true}
      enableVisualHierarchy={true}
      alignment="start"
    >

      {/* 错误信息显示 */}
      {error && (
        <div className="bg-white rounded-lg shadow p-6 my-4">
          <div className="bg-red-50 border-l-4 border-red-500 p-4 mb-4">
            <div className="flex items-start">
              <div className="flex-shrink-0">
                <svg className="h-5 w-5 text-red-500" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
                </svg>
              </div>
              <div className="ml-3">
                <h3 className="text-sm font-medium text-red-800">加载失败</h3>
                <p className="text-sm text-red-700 mt-1">{error}</p>
              </div>
            </div>
          </div>
          <div className="flex justify-between">
            <a href="/workspace/works" className="text-blue-500 hover:underline">
              返回作品列表
            </a>
            <button 
              onClick={() => window.location.reload()}
              className="px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600"
            >
              重试
            </button>
          </div>
        </div>
      )}



      {/* 主要内容 - 只在没有错误时显示 */}
      {!error && (
        <div className="flex h-full">
          {/* 主内容区域 */}
          <div className="flex-1 overflow-auto">
          
          <div>
            {/* 顶部角色选择和人物类型选择区域 */}
            <div className="bg-white rounded-lg p-6 shadow-sm border border-gray-200 mb-6">
              <h3 className="text-lg font-semibold text-gray-900 mb-4">角色编辑</h3>
              
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {/* 角色选择器 */}
                {existingCharacters.length > 0 && (
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-2">
                      选择角色
                    </label>
                    <Select 
                      onChange={async (value) => {
                    
                        if (value === 'new') {
                          // 创建新角色
                          setCurrentCharacterId(null);
                          setIsEditingExisting(false);
                          setCharacterProfile({
                            // 重置为默认值
                            character_type: '',
                            motivation: { core_desire: '', deepest_fear: '', driving_force: '', motivation_description: '' },
                            personality: { primary_traits: [], secondary_traits: [], behavior_patterns: [], speech_style: '', emotional_response: '' },
                            arc: { starting_point: '', growth_direction: '', key_transformations: [], final_state: '', growth_catalyst: '' },
                            identity: { name: '', age: 0, gender: '', occupation: '', social_status: '', family_background: '', growth_experience: '', special_encounters: [] },
                            pain_and_desire: { pain_points: [], core_wound: '', unresolved_issues: [], desires: [], ultimate_goal: '' },
                            tags_and_abilities: { unique_tags: [], memorable_traits: [], core_abilities: [], special_talents: [], golden_fingers: [] },
                            action_and_conflict: { typical_actions: [], decision_patterns: [], conflict_responses: [], moral_choices: [], crisis_behaviors: [] },
                            dialogue_and_relations: { speaking_style: '', catchphrases: [], vocabulary_style: '', relationship_patterns: { with_allies: '', with_enemies: '', with_lovers: '', with_family: '' } },
                            highs_and_lows: { highlight_moments: [], low_valley_moments: [], emotional_curve: '' },
                            transformation: { growth_completion: '', pain_resolution: '', desire_fulfillment: '', character_changes: [], final_realization: '' },
                            version: 1
                          });
                          setSelectedCharacterType('');
                    
                        } else {
                          // 加载现有角色 - 使用新的API获取详细信息
                          const characterId = String(value);
                          const character = existingCharacters.find(c => c.id === characterId);
                          if (character && workId) {
                    
                            try {
                              const characterDetailResponse = await getCharacterDetail(workId, characterId);
                      
                              
                              if (characterDetailResponse.success && characterDetailResponse.data) {
                                const characterDetail = characterDetailResponse.data;
                      
                                loadCharacterForEditing(characterDetail);
                              } else {
                                console.error('获取角色详细信息失败:', characterDetailResponse.message);
                                // 即使获取详细信息失败，也可以加载基本信息
                                loadCharacterForEditing(character);
                                message.error('获取角色详细信息失败，已加载基本信息');
                              }
                            } catch (detailErr: any) {
                              console.error('获取角色详细信息异常:', detailErr);
                              // 即使获取详细信息失败，也可以加载基本信息
                              loadCharacterForEditing(character);
                              message.error('获取角色详细信息失败，已加载基本信息');
                            }
                          } else {
                    
                          }
                        }
                      }} 
                      value={currentCharacterId || 'new'}
                      options={[
                        ...existingCharacters.map(char => ({
                          label: `${char.name || '未命名角色'} (${char.id})`,
                          value: String(char.id)
                        })),
                        { label: '+ 创建新角色', value: 'new' }
                      ]}
                      placeholder="选择要编辑的角色..."
                      className="w-full"
                    />
                    {isEditingExisting && currentCharacterId && (
                      <div className="mt-2 flex items-center justify-between">
                        <div className="text-xs text-green-600">
                          正在编辑现有角色
                        </div>
                        <button
                          onClick={() => handleDeleteCharacter(currentCharacterId)}
                          disabled={isDeleting}
                          className="flex items-center space-x-1 px-2 py-1 text-xs text-red-600 hover:text-red-800 hover:bg-red-50 rounded transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                          title="删除当前角色"
                        >
                          <Trash2 className="w-3 h-3" />
                          <span>{isDeleting ? '删除中...' : '删除'}</span>
                        </button>
                      </div>
                    )}
                  </div>
                )}
                
                {/* 人物类型选择 */}
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">
                    人物类型
                  </label>
                  <Select 
                    onChange={(value) => handleCharacterTypeSelect(value as string)} 
                    value={selectedCharacterType}
                    options={characterTypeOptions}
                    placeholder="选择人物类型..."
                    className="w-full"
                  />
                </div>
              </div>
            </div>

            {/* 主表单区域 */}
            <div>
              <CharacterSinglePageForm
                characterProfile={characterProfile}
                onProfileUpdate={handleProfileUpdate}
                onGenerateAI={handleGenerateAISuggestion}
                workBasicInfo={workBasicInfo || (fullWorkConfig?.stepTheme ? {
                  workTitle: fullWorkConfig.stepTheme.work_name,
                  selectedGenre: fullWorkConfig.stepTheme.novel_genre,
                  selectedStyle: fullWorkConfig.stepTheme.writing_style
                } : undefined)}
              />
            </div>
          </div>
          
          {/* 底部操作栏 */}
          <UniversalActionBar
              isFormValid={!!(completeness > 0)}
              saving={isSaving}
              showProgress={true}
              currentProgress={Math.round(completeness)}
              totalProgress={100}
              progressLabel="完成度"
              validText="角色配置进行中，可以继续下一步"
              invalidText="请开始填写角色信息"
              showSaveButton={true}
              saveButtonText="保存"
              nextButtonText="下一步"
              onBack={() => navigate('/workspace/works/create/worldbuilding')}
              onSave={async () => {
                // 只保存角色数据，不导航
                await handleSaveCharacter();
              }}
              onNext={() => {
                // 直接导航到下一步，不保存数据
                navigate('/workspace/works/create/outline');
              }}
          />
        </div>
        </div>
      )}
    </ConfigPageLayout>
  );
};

export default CharacterBuildingPage;