import { atom } from 'jotai';

// 导入语言包
import * as zhWorks from './zh/works';
import * as enWorks from './en/works';
import * as zhCommon from './zh/common';
import * as enCommon from './en/common';

// 定义翻译类型
export type TranslationObject = {
  [key: string]: string | TranslationObject | Array<any>;
};

// 语言包汇总
export const translations = {
  zh: {
    common: zhCommon.common as TranslationObject,
    works: zhWorks.default as TranslationObject,
  },
  en: {
    common: enCommon.common as TranslationObject,
    works: enWorks.default as TranslationObject,
  }
};

// 支持的语言
export type Language = 'zh' | 'en';

// 默认语言
export const defaultLanguage: Language = 'zh';

// 语言选择原子
export const languageAtom = atom<Language>(
  typeof localStorage !== 'undefined' 
    ? (localStorage.getItem('language') as Language || defaultLanguage)
    : defaultLanguage
);

/**
 * 获取翻译的钩子
 * 
 * @param lang 语言代码
 * @returns 翻译函数
 */
export const useTranslation = (lang: Language) => {
  const t = (key: string) => {
    try {
      const keys = key.split('.');
      let result: any = translations[lang];
      
      for (const k of keys) {
        if (!result || typeof result !== 'object') {
          return key; // 如果找不到翻译，返回原key
        }
        
        result = result[k];
      }
      
      return result || key;
    } catch (error) {
      console.error(`Translation error for key: ${key}`, error);
      return key;
    }
  };
  
  return { t };
};

/**
 * 在组件中使用翻译的工具函数
 * 
 * @param lang 语言代码
 * @returns 翻译函数
 */
export const getT = (lang: Language) => {
  return (key: string) => {
    try {
      const keys = key.split('.');
      let result: any = translations[lang];
      
      for (const k of keys) {
        if (!result || typeof result !== 'object') {
          return key; // 如果找不到翻译，返回原key
        }
        
        result = result[k];
      }
      
      return result || key;
    } catch (error) {
      console.error(`Translation error for key: ${key}`, error);
      return key;
    }
  };
}; 