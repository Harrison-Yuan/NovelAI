"""
角色提及检测服务
自动检测章节内容中提及的角色，并更新关联表
"""

from typing import List, Set
import re
from sqlalchemy.orm import Session
from app.models import Character, ChapterCharacter


class CharacterMentionDetector:
    """角色提及检测器"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def detect_and_update(
        self, 
        chapter_id: str, 
        content: str, 
        work_id: str,
        user_id: int
    ) -> List[str]:
        """
        检测章节中提及的角色并更新关联表
        
        Args:
            chapter_id: 章节ID
            content: 章节内容
            work_id: 作品ID
            user_id: 用户ID
            
        Returns:
            提及的角色ID列表
        """
        # 1. 获取该作品的所有角色
        characters = self._get_work_characters(work_id, user_id)
        
        # 2. 检测内容中提及的角色
        mentioned_character_ids = self._detect_mentions(content, characters)
        
        # 3. 更新关联表（增量更新）
        self._update_mentions(
            chapter_id, 
            mentioned_character_ids, 
            user_id
        )
        
        return list(mentioned_character_ids)
    
    def rescan_work_chapters(self, work_id: str, user_id: int) -> dict:
        """
        重新扫描作品的所有章节（角色名称变更时使用）
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
            
        Returns:
            扫描统计信息
        """
        from app.models import Chapter
        
        # 获取该作品的所有章节
        chapters = self.db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.user_id == user_id
        ).all()
        
        # 获取该作品的所有角色
        characters = self._get_work_characters(work_id, user_id)
        
        total_chapters = len(chapters)
        updated_chapters = 0
        total_mentions = 0
        
        # 逐章节检测
        for chapter in chapters:
            if not chapter.content:
                continue
                
            mentioned_ids = self._detect_mentions(chapter.content, characters)
            
            if mentioned_ids:
                self._update_mentions(chapter.id, mentioned_ids, user_id)
                updated_chapters += 1
                total_mentions += len(mentioned_ids)
        
        return {
            "total_chapters": total_chapters,
            "updated_chapters": updated_chapters,
            "total_mentions": total_mentions
        }
    
    def _get_work_characters(
        self, 
        work_id: str, 
        user_id: int
    ) -> List[Character]:
        """获取作品的所有角色"""
        characters = self.db.query(Character).filter(
            Character.work_id == work_id,
            Character.user_id == user_id
        ).all()
        
        return characters
    
    def _detect_mentions(
        self, 
        content: str, 
        characters: List[Character]
    ) -> Set[str]:
        """
        检测内容中提及的角色（智能匹配）
        
        策略：
        1. 精确匹配角色名称
        2. 支持别名（从character_extra中获取）
        3. 避免误匹配（词边界匹配）
        """
        if not content:
            return set()
        
        mentioned_ids = set()
        
        for character in characters:
            # 检查主名称
            if self._is_mentioned(content, character.name):
                mentioned_ids.add(character.id)
                continue
            
            # 检查别名（如果有）
            if character.character_extra and isinstance(character.character_extra, dict):
                aliases = character.character_extra.get('aliases', [])
                for alias in aliases:
                    if self._is_mentioned(content, alias):
                        mentioned_ids.add(character.id)
                        break
        
        return mentioned_ids
    
    def _is_mentioned(self, content: str, name: str) -> bool:
        """
        判断名称是否在内容中被提及
        
        规则：
        1. 中文名称：前后不能是汉字（避免"王"匹配"王国"）
        2. 英文名称：词边界匹配
        3. 忽略大小写
        """
        if not name or not content:
            return False
        
        # 判断是否为中文名称
        if self._is_chinese(name):
            # 中文：前后不能是汉字
            pattern = f'(?<![\\u4e00-\\u9fff]){re.escape(name)}(?![\\u4e00-\\u9fff])'
        else:
            # 英文：词边界匹配
            pattern = r'\b' + re.escape(name) + r'\b'
        
        return bool(re.search(pattern, content, re.IGNORECASE))
    
    def _is_chinese(self, text: str) -> bool:
        """判断文本是否包含中文字符"""
        return bool(re.search(r'[\u4e00-\u9fff]', text))
    
    def _update_mentions(
        self, 
        chapter_id: str, 
        mentioned_character_ids: Set[str],
        user_id: int
    ):
        """
        增量更新章节-角色关联表
        
        策略：
        1. 获取现有关联
        2. 计算需要新增和删除的关联
        3. 批量操作
        """
        # 获取现有关联
        existing = self.db.query(ChapterCharacter).filter(
            ChapterCharacter.chapter_id == chapter_id,
            ChapterCharacter.user_id == user_id
        ).all()
        
        existing_ids = {cc.character_id for cc in existing}
        
        # 计算差异
        to_add = mentioned_character_ids - existing_ids
        to_remove = existing_ids - mentioned_character_ids
        
        # 删除不再提及的角色
        if to_remove:
            self.db.query(ChapterCharacter).filter(
                ChapterCharacter.chapter_id == chapter_id,
                ChapterCharacter.character_id.in_(to_remove),
                ChapterCharacter.user_id == user_id
            ).delete(synchronize_session=False)
        
        # 添加新提及的角色
        for character_id in to_add:
            cc = ChapterCharacter(
                chapter_id=chapter_id,
                character_id=character_id,
                user_id=user_id
            )
            self.db.add(cc)
        
        # 提交更改
        self.db.commit()
