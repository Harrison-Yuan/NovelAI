import { 
  WorldSetting, 
  WorldbuildingSettingsData, 
  KeywordContent, 
  WorldbuildingPayload,
  StructuredGenerationResults 
} from './types';

/**
 * 世界观设定数据转换工具类
 */
export class WorldbuildingDataUtils {
  
  /**
   * 将结构化数据转换为文本格式（用于向下兼容）
   */
  static structuredToText(data: WorldbuildingSettingsData): Partial<WorldSetting> {
    const textData: Partial<WorldSetting> = {};
    
    // 遍历各个设定类型，将关键词内容合并为文本
    Object.entries(data).forEach(([settingType, keywords]) => {
      if (keywords && keywords.length > 0) {
        const textContent = keywords
          .map(item => `${item.keyword}：${item.content}`)
          .join('\n\n');
        
        // 映射到旧的字段名
        switch (settingType) {
          case 'environment':
            textData.environment = textContent;
            break;
          case 'society':
            textData.society = textContent;
            break;
          case 'rules':
            textData.rules = textContent;
            break;
          case 'history':
            textData.history = textContent;
            break;
        }
      }
    });
    
    return textData;
  }
  
  /**
   * 将文本格式转换为结构化数据
   */
  static textToStructured(setting: WorldSetting): WorldbuildingSettingsData {
    const structuredData: WorldbuildingSettingsData = {};
    
    // 解析文本内容为关键词数组
    const parseTextToKeywords = (text: string): KeywordContent[] => {
      if (!text || !text.trim()) return [];
      
      // 尝试按"关键词：内容"的格式解析
      const sections = text.split(/\n\n+/);
      return sections
        .map(section => {
          const colonIndex = section.indexOf('：');
          if (colonIndex > 0) {
            return {
              keyword: section.substring(0, colonIndex).trim(),
              content: section.substring(colonIndex + 1).trim(),
              generatedAt: new Date().toISOString()
            };
          } else {
            // 如果没有冒号分隔，将整段作为一个项目
            return {
              keyword: '描述',
              content: section.trim(),
              generatedAt: new Date().toISOString()
            };
          }
        })
        .filter(item => item.content.length > 0);
    };
    
    // 转换各个字段
    if (setting.environment) {
      structuredData.environment = parseTextToKeywords(setting.environment);
    }
    if (setting.society) {
      structuredData.society = parseTextToKeywords(setting.society);
    }
    if (setting.rules) {
      structuredData.rules = parseTextToKeywords(setting.rules);
    }
    if (setting.history) {
      structuredData.history = parseTextToKeywords(setting.history);
    }
    
    return structuredData;
  }
  
  /**
   * 从AI生成结果转换为结构化数据
   */
  static fromAIResult(
    settingType: string, 
    aiResult: StructuredGenerationResults[string],
    userKeywords: string[]
  ): KeywordContent[] {
    const keywordContents: KeywordContent[] = [];
    
    // 如果AI返回的是对象格式 {keyword: content, ...}
    if (typeof aiResult === 'object' && aiResult !== null) {
      Object.entries(aiResult).forEach(([keyword, content]) => {
        keywordContents.push({
          keyword: keyword.trim(),
          content: typeof content === 'string' ? content.trim() : String(content),
          generatedAt: new Date().toISOString()
        });
      });
    } 
    // 如果是字符串格式，尝试按用户关键词分割
    else if (typeof aiResult === 'string') {
      const sections = aiResult.split(/\n\n+/);
      
      // 尝试与用户关键词匹配
      userKeywords.forEach((keyword, index) => {
        if (sections[index]) {
          keywordContents.push({
            keyword: keyword.trim(),
            content: sections[index].trim(),
            generatedAt: new Date().toISOString()
          });
        }
      });
    }
    
    return keywordContents;
  }
  
  /**
   * 提取所有关键词
   */
  static extractKeywords(data: WorldbuildingSettingsData): string[] {
    const keywords: string[] = [];
    
    Object.values(data).forEach(keywordContents => {
      if (keywordContents) {
        keywords.push(...keywordContents.map(item => item.keyword));
      }
    });
    
    return keywords;
  }
  
  /**
   * 按设定类型分组
   */
  static groupBySettingType(data: WorldbuildingSettingsData): { [type: string]: KeywordContent[] } {
    const grouped: { [type: string]: KeywordContent[] } = {};
    
    Object.entries(data).forEach(([settingType, keywordContents]) => {
      if (keywordContents && keywordContents.length > 0) {
        grouped[settingType] = keywordContents;
      }
    });
    
    return grouped;
  }
  
  /**
   * 生成用于后端的完整载荷数据
   */
  static buildBackendPayload(
    worldSetting: WorldSetting,
    structuredData?: WorldbuildingSettingsData
  ): WorldbuildingPayload {
    const payload: WorldbuildingPayload = {
      // 保持向下兼容的文本格式
      environment_setting: worldSetting.environment || '',
      social_structure: worldSetting.society || '',
      rule_system: worldSetting.rules || '',
      historical_background: worldSetting.history || '',
      worldbuilding_extra: {
        uniqueFeatures: worldSetting.uniqueFeatures || [],
        mysteryElements: worldSetting.mysteryElements || [],
        metadata: {
          version: '2.0',
          lastUpdated: new Date().toISOString(),
          totalKeywords: structuredData ? this.extractKeywords(structuredData).length : 0
        }
      }
    };
    
    // 如果有结构化数据，添加到载荷中
    if (structuredData) {
      payload.structured_settings = structuredData;
    }
    
    return payload;
  }
  
  /**
   * 合并新生成的关键词内容到现有数据
   */
  static mergeKeywordContent(
    existingData: WorldbuildingSettingsData,
    settingType: string,
    newContents: KeywordContent[]
  ): WorldbuildingSettingsData {
    const updated = { ...existingData };
    
    if (!updated[settingType]) {
      updated[settingType] = [];
    }
    
    // 合并新内容，避免重复关键词
    const existingKeywords = new Set(
      updated[settingType]?.map(item => item.keyword) || []
    );
    
    const filteredNewContents = newContents.filter(
      newItem => !existingKeywords.has(newItem.keyword)
    );
    
    updated[settingType] = [
      ...(updated[settingType] || []),
      ...filteredNewContents
    ];
    
    return updated;
  }
  
  /**
   * 根据用户关键词个数生成空数据结构
   */
  static generateEmptyStructureFromKeywords(userKeywords: {[key: string]: string[]}): {
    social: {
      env: string[];
      soc: string[];
      rules: string[];
      history: string[];
    }
  } {
    const settingTypeMapping: {[key: string]: string} = {
      'environment': 'env',
      'society': 'soc', 
      'rules': 'rules',
      'history': 'history'
    };

    const social: {[key: string]: string[]} = {};
    
    // 根据用户关键词个数创建对应数量的空字符串数组
    Object.entries(settingTypeMapping).forEach(([originalType, shortType]) => {
      const keywords = userKeywords[originalType] || [];
      const validKeywords = keywords.filter(k => k && k.trim()); // 过滤空关键词
      social[shortType] = new Array(validKeywords.length).fill('');
    });

    return { social };
  }

  /**
   * 将结构化数据转换为新的简化格式
   */
  static toSimplifiedFormat(
    data: WorldbuildingSettingsData, 
    userKeywords: {[key: string]: string[]}
  ): {
    social: {
      env: string[];
      soc: string[];
      rules: string[];
      history: string[];
    }
  } {
    const settingTypeMapping: {[key: string]: string} = {
      'environment': 'env',
      'society': 'soc',
      'rules': 'rules', 
      'history': 'history'
    };

    const social: {[key: string]: string[]} = {};
    
    Object.entries(settingTypeMapping).forEach(([originalType, shortType]) => {
      const userKeywordList = userKeywords[originalType] || [];
      const validKeywords = userKeywordList.filter(k => k && k.trim());
      const keywordContents = data[originalType] || [];
      
      // 根据用户关键词个数创建数组
      const contentArray = new Array(validKeywords.length).fill('');
      
      // 填充已有的内容
      validKeywords.forEach((userKeyword, index) => {
        const matchedContent = keywordContents.find(
          item => item.keyword.trim() === userKeyword.trim()
        );
        if (matchedContent) {
          contentArray[index] = matchedContent.content;
        }
      });
      
      social[shortType] = contentArray;
    });

    return { social };
  }

  /**
   * 从简化格式转换回结构化数据
   */
  static fromSimplifiedFormat(
    simplifiedData: { social: { env: string[]; soc: string[]; rules: string[]; history: string[] } },
    userKeywords: {[key: string]: string[]}
  ): WorldbuildingSettingsData {
    const structuredData: WorldbuildingSettingsData = {};
    
    const settingTypeMapping: {[key: string]: string} = {
      'env': 'environment',
      'soc': 'society',
      'rules': 'rules',
      'history': 'history'
    };

    Object.entries(settingTypeMapping).forEach(([shortType, originalType]) => {
      const userKeywordList = userKeywords[originalType] || [];
      const validKeywords = userKeywordList.filter(k => k && k.trim());
      const contentArray = simplifiedData.social[shortType as keyof typeof simplifiedData.social] || [];
      
      const keywordContents: KeywordContent[] = [];
      
      validKeywords.forEach((keyword, index) => {
        const content = contentArray[index] || '';
        if (content.trim()) { // 只保存有内容的项
          keywordContents.push({
            keyword: keyword.trim(),
            content: content.trim(),
            generatedAt: new Date().toISOString()
          });
        }
      });
      
      if (keywordContents.length > 0) {
        structuredData[originalType] = keywordContents;
      }
    });

    return structuredData;
  }

  /**
   * 计算完成度统计
   */
  static getCompletionStats(data: WorldbuildingSettingsData): {
    totalSettingTypes: number;
    completedSettingTypes: number;
    totalKeywords: number;
    completionRate: number;
  } {
    const settingTypes = ['environment', 'society', 'rules', 'history'];
    const completedTypes = settingTypes.filter(
      type => data[type] && data[type]!.length > 0
    );
    
    const totalKeywords = this.extractKeywords(data).length;
    
    return {
      totalSettingTypes: settingTypes.length,
      completedSettingTypes: completedTypes.length,
      totalKeywords,
      completionRate: completedTypes.length / settingTypes.length
    };
  }
}

/**
 * 导出便捷的工具函数
 */
export const {
  structuredToText,
  textToStructured,
  fromAIResult,
  extractKeywords,
  groupBySettingType,
  buildBackendPayload,
  mergeKeywordContent,
  getCompletionStats,
  generateEmptyStructureFromKeywords,
  toSimplifiedFormat,
  fromSimplifiedFormat
} = WorldbuildingDataUtils; 