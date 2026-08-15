/**
 * 验证作品ID格式
 * 
 * 作品ID必须是6位字符串
 * 
 * @param workId 作品ID
 * @returns 验证结果对象 {isValid: boolean, message?: string}
 */
export const validateWorkId = (workId: string | null | undefined): { isValid: boolean; message?: string } => {
  // 检查是否为空
  if (!workId) {
    return {
      isValid: false,
      message: '作品ID不能为空'
    };
  }
  
  // 检查类型
  if (typeof workId !== 'string') {
    return {
      isValid: false,
      message: '作品ID必须是字符串'
    };
  }
  
  // 检查长度 - 支持6位或更长的ID格式
  if (workId.length < 6) {
    return {
      isValid: false,
      message: `作品ID长度不能少于6位字符，当前长度: ${workId.length}`
    };
  }
  
  // 如果ID长度超过6位，给出警告但仍然允许通过
  if (workId.length > 6) {
    console.warn(`作品ID长度为${workId.length}位，超过标准的6位格式，但仍然有效`);
  }
  
  // 检查格式 (可选：添加更多的格式验证，例如只允许特定字符)
  // const validFormat = /^[a-zA-Z0-9]+$/.test(workId);
  // if (!validFormat) {
  //   return {
  //     isValid: false,
  //     message: '作品ID只能包含字母和数字'
  //   };
  // }
  
  return { isValid: true };
};