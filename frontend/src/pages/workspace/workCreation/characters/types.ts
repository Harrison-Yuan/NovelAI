/**
 * 人物塑造模块类型定义
 * 基于"三要素"核心（动机、性格、弧光）和"七步"框架
 */

// 人物动机类型
export interface CharacterMotivation {
  core_desire?: string;           // 核心渴望（最想要什么）
  deepest_fear?: string;          // 最深恐惧（最害怕什么）
  driving_force?: string;         // 驱动力类型（名声、财富、力量、爱情、复仇等）
  motivation_description?: string; // 动机详细描述
}

// 人物性格特质
export interface CharacterPersonality {
  primary_traits?: string[];      // 主要性格特质
  secondary_traits?: string[];    // 次要性格特质
  behavior_patterns?: string[];   // 行为模式
  speech_style?: string;          // 说话风格
  emotional_response?: string;    // 情绪反应方式
}

// 人物成长弧光
export interface CharacterArc {
  starting_point?: string;        // 起始状态
  growth_direction?: string;      // 成长方向
  key_transformations?: string[]; // 关键转变
  final_state?: string;          // 最终状态
  growth_catalyst?: string;      // 成长催化剂
}

// 第一步：核心身份与背景
export interface CharacterIdentity {
  name?: string;                  // 姓名
  age?: number;                   // 年龄
  gender?: string;                // 性别
  occupation?: string;            // 职业
  social_status?: string;         // 社会地位
  family_background?: string;     // 家庭背景
  growth_experience?: string;     // 成长经历
  special_encounters?: string[];  // 特殊遭遇
}

// 第二步：痛点与渴望
export interface CharacterPainAndDesire {
  pain_points?: string[];         // 痛点/缺陷
  core_wound?: string;           // 核心创伤
  unresolved_issues?: string[];  // 未解决问题
  desires?: string[];            // 渴望列表
  ultimate_goal?: string;        // 终极目标
}

// 第三步：标签与能力
export interface CharacterTagsAndAbilities {
  unique_tags?: string[];         // 独特标签
  memorable_traits?: string[];   // 易记特征
  core_abilities?: string[];     // 核心能力
  special_talents?: string[];    // 特殊天赋
  golden_fingers?: string[];     // 金手指/外挂
}

// 第四步：行动与冲突
export interface CharacterActionAndConflict {
  typical_actions?: string[];     // 典型行动
  decision_patterns?: string[];   // 决策模式
  conflict_responses?: string[];  // 冲突应对
  moral_choices?: string[];       // 道德选择
  crisis_behaviors?: string[];    // 危机行为
}

// 第五步：对话与关系
export interface CharacterDialogueAndRelations {
  speaking_style?: string;        // 说话风格
  catchphrases?: string[];       // 口头禅
  vocabulary_style?: string;     // 用词风格
  relationship_patterns?: {      // 关系模式
    with_allies?: string;        // 与盟友
    with_enemies?: string;       // 与敌人
    with_lovers?: string;        // 与恋人
    with_family?: string;        // 与家人
  };
}

// 第六步：高光与低谷
export interface CharacterHighsAndLows {
  highlight_moments?: {          // 高光时刻
    description?: string;
    impact?: string;
    reader_emotion?: string;
  }[];
  low_valley_moments?: {         // 低谷时刻
    description?: string;
    growth_trigger?: string;
    recovery_method?: string;
  }[];
  emotional_curve?: string;      // 情感曲线描述
}

// 第七步：弧光与蜕变
export interface CharacterTransformation {
  growth_completion?: string;     // 成长完成度
  pain_resolution?: string;      // 痛点解决
  desire_fulfillment?: string;   // 渴望实现
  character_changes?: {          // 性格变化
    before?: string;
    after?: string;
    evidence?: string;
  }[];
  final_realization?: string;    // 最终觉悟
}

// 完整的人物配置
export interface CharacterProfile {
  // 角色类型（新增）
  character_type?: string;
  
  // 三要素核心
  motivation?: CharacterMotivation;
  personality?: CharacterPersonality;
  arc?: CharacterArc;
  
  // 七步框架
  identity?: CharacterIdentity;
  pain_and_desire?: CharacterPainAndDesire;
  tags_and_abilities?: CharacterTagsAndAbilities;
  action_and_conflict?: CharacterActionAndConflict;
  dialogue_and_relations?: CharacterDialogueAndRelations;
  highs_and_lows?: CharacterHighsAndLows;
  transformation?: CharacterTransformation;
  
  // 元数据
  version?: number;
}

// 人物类型分类
export interface CharacterType {
  id: string;
  name: string;
  description: string;
  typical_motivations: string[];
  common_traits: string[];
  growth_patterns: string[];
  examples: string[];
}

// 人物关系类型
export interface CharacterRelationType {
  id: string;
  name: string;
  description: string;
  dynamics: string[];
  conflict_sources: string[];
  growth_opportunities: string[];
}

// 人物塑造的配置数据
export interface CharacterBuildingData {
  profiles: { [characterId: string]: CharacterProfile };
  character_types: CharacterType[];
  relation_types: CharacterRelationType[];
  ai_suggestions: {
    motivation_prompts: string[];
    personality_prompts: string[];
    arc_prompts: string[];
    conflict_prompts: string[];
  };
}

// 人物生成请求
export interface CharacterGenerationRequest {
  character_type?: string;       // 人物类型
  novel_genre?: string;         // 小说类型
  writing_style?: string;       // 写作风格
  story_context?: string;       // 故事背景
  specific_requirements?: string; // 特定要求
  generation_focus: string[];   // 生成重点（动机、性格、弧光等）
}

// 人物生成响应
export interface CharacterGenerationResponse {
  success: boolean;
  message: string;
  data?: {
    generated_content: Partial<CharacterProfile>;
    suggestions: string[];
    next_steps: string[];
  };
}

// 人物分析结果
export interface CharacterAnalysis {
  completeness_score: number;   // 完整性评分
  consistency_check: {          // 一致性检查
    motivation_personality: boolean;
    personality_actions: boolean;
    actions_growth: boolean;
  };
  improvement_suggestions: string[];
  missing_elements: string[];
  strength_points: string[];
}