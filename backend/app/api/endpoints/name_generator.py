"""
快速取名 API
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from app.api.deps import get_current_user, TokenUser
from app.core.entitlements import require_feature
from app.config.name_config import get_surnames, get_category_config
import httpx
import logging
import random
import re

router = APIRouter()
logger = logging.getLogger(__name__)

# 模型偶尔不守"只返回名字、无序号"那句 —— 这些前缀要剥掉，否则作者拿到的是
# "1. 梅博宇"、"- 龙渊剑"这种带壳的名字，填进字段就是一串脏数据。
_NAME_PREFIX_RE = re.compile(r"^\s*(?:[-*•·]|\d+[.、)）]|[（(]\d+[)）])\s*")
# 姓氏只收汉字（西方/日本的姓氏库也是音译汉字），长度按位置定：中国复姓最长 2 字，
# 西方音译姓氏最长 7 字。与前端 QuickNameDialog 的 SURNAME_LIMIT 同规 —— 两处不一致，
# 就会出现"前端能填、后端把整串塞进 prompt"或反之。
_SURNAME_MAX = {"中国": 2, "西方": 8, "日本": 8}


def _clean_name_line(line: str) -> str:
    """剥掉序号/项目符号与包裹引号，返回干净名字（可能为空串）。"""
    line = _NAME_PREFIX_RE.sub("", line).strip()
    # 去掉整体包裹的中英文引号（模型爱给名字加「」或""）
    for pair in (("「", "」"), ("『", "』"), ("“", "”"), ("\"", "\""), ("'", "'")):
        if len(line) >= 2 and line.startswith(pair[0]) and line.endswith(pair[1]):
            line = line[1:-1].strip()
            break
    return line


def _parse_names(content: str, limit: int = 30) -> List[str]:
    """把模型返回的整段文本解析成去重、去壳、封顶的名字列表。"""
    seen: set[str] = set()
    names: List[str] = []
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name = _clean_name_line(line)
        if not name or name in seen:
            continue
        seen.add(name)
        names.append(name)
        if len(names) >= limit:
            break
    return names


class NameGenerateRequest(BaseModel):
    category: str  # 分类：character, location, power, skill, equipment, monster, item
    location: str  # 位置：中国、西方、日本
    gender: Optional[str] = "不限"  # 性别：不限、男性、女性、中性
    word_count: Optional[str] = "不限"  # 字数：不限、1字、2字
    surname: Optional[str] = ""  # 自定义姓氏
    suffix: Optional[str] = ""  # 地点/招式/装备/怪物/道具后缀
    skill_type: Optional[str] = ""  # 招式类型：武功、修真、魔法
    equipment_type: Optional[str] = ""  # 装备类型：冷兵器、热武器、护具、法宝
    monster_type: Optional[str] = ""  # 怪物类型：东方妖兽、西方怪物
    item_type: Optional[str] = ""  # 道具类型：天材地宝、丹药、西方宝物
    requirement: Optional[str] = ""  # 取名灵感


class NameGenerateResponse(BaseModel):
    names: List[str]


class RandomSurnameRequest(BaseModel):
    location: str  # 位置：中国、西方、日本
    surname_type: str  # 类型：single（单姓）、double（复姓）、all（所有）


class RandomSurnameResponse(BaseModel):
    surname: str


@router.post("/generate", response_model=NameGenerateResponse)
async def generate_names(
    request: NameGenerateRequest,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("快速起名")),
):
    """生成名字"""
    try:
        # 入参校验放在拼 prompt 之前：绕过前端直接调 API 时，这里兜住
        # （前端 QuickNameDialog 同规，两处不一致就会出现"一边能过一边不能过"）。
        # HTTPException 从这里原样传出去（见函数末尾 `except HTTPException: raise`）。
        surname = (request.surname or "").strip()
        if surname:
            if not re.fullmatch(r"[\u4e00-\u9fff]+", surname):
                raise HTTPException(status_code=422, detail="姓氏只能是汉字")
            limit = _SURNAME_MAX.get(request.location, 8)
            if len(surname) > limit:
                raise HTTPException(
                    status_code=422,
                    detail=f"{request.location}姓氏最多 {limit} 个字",
                )
        if len(request.requirement or "") > 150:
            # 超长不静默截断 —— 截了就和作者写的不是一回事
            raise HTTPException(status_code=422, detail="取名灵感最多 150 字")

        # 构建提示词
        category_map = {
            'character': '人物',
            'location': '地点',
            'power': '势力',
            'skill': '招式',
            'equipment': '装备',
            'monster': '怪物',
            'item': '道具'
        }
        
        category_name = category_map.get(request.category, '人物')
        
        prompt_parts = [
            f"请为小说生成30个{category_name}名字。",
            f"风格：{request.location}风格。"
        ]
        
        # 如果是人物分类，添加姓氏参考
        if request.category == 'character':
            surnames_config = get_surnames(request.location)
            
            if surname:
                # 用户指定了姓氏（用校验过的那个局部值，不用 `request.surname`：
                # 只填空格时它非空而 `surname` 为空，两处读的不是同一件事）
                prompt_parts.append(f"姓氏必须是：{surname}。")
            else:
                # 提供姓氏参考
                if request.location == "中国":
                    sample_surnames = random.sample(surnames_config.get("single", []), min(10, len(surnames_config.get("single", []))))
                    sample_double = random.sample(surnames_config.get("double", []), min(5, len(surnames_config.get("double", []))))
                    prompt_parts.append(f"可参考的单姓：{', '.join(sample_surnames)}。")
                    prompt_parts.append(f"可参考的复姓：{', '.join(sample_double)}。")
                else:
                    sample_surnames = random.sample(surnames_config.get("all", []), min(15, len(surnames_config.get("all", []))))
                    prompt_parts.append(f"可参考的姓氏：{', '.join(sample_surnames)}。")
        
        # 如果是地点分类，特殊处理后缀
        elif request.category == 'location':
            config = get_category_config(request.category, request.location)
            if config:
                # 如果用户指定了后缀
                if request.suffix:
                    prompt_parts.append(f"名字必须以「{request.suffix}」结尾。")
                
                # 添加配置参考
                if 'full_names' in config or 'real_places' in config:
                    all_places = config.get('full_names', []) + config.get('real_places', [])
                    if all_places:
                        samples = random.sample(all_places, min(10, len(all_places)))
                        prompt_parts.append(f"可参考：{', '.join(samples)}。")
                elif 'prefixes' in config and 'suffixes' in config:
                    prompt_parts.append(f"可使用前缀：{', '.join(random.sample(config['prefixes'], min(8, len(config['prefixes']))))}。")
                    if not request.suffix:  # 如果没有指定后缀，才提供后缀参考
                        prompt_parts.append(f"可使用后缀：{', '.join(random.sample(config['suffixes'], min(8, len(config['suffixes']))))}。")
        
        # 如果是招式分类，特殊处理类型和后缀
        elif request.category == 'skill':
            # 添加招式类型要求
            if request.skill_type:
                prompt_parts.append(f"招式类型：{request.skill_type}。")
            
            # 如果用户指定了后缀
            if request.suffix:
                prompt_parts.append(f"名字必须以「{request.suffix}」结尾。")
            
            config = get_category_config(request.category, request.location)
            if config:
                # 根据配置类型添加参考信息
                if 'classic_skills' in config:
                    samples = random.sample(config['classic_skills'], min(10, len(config['classic_skills'])))
                    prompt_parts.append(f"可参考：{', '.join(samples)}。")
                elif 'prefixes' in config and 'suffixes' in config:
                    prompt_parts.append(f"可使用前缀：{', '.join(random.sample(config['prefixes'], min(8, len(config['prefixes']))))}。")
                    if not request.suffix:  # 如果没有指定后缀，才提供后缀参考
                        prompt_parts.append(f"可使用后缀：{', '.join(random.sample(config['suffixes'], min(8, len(config['suffixes']))))}。")
        
        # 如果是装备分类，特殊处理类型和后缀
        elif request.category == 'equipment':
            # 添加装备类型要求
            if request.equipment_type:
                prompt_parts.append(f"装备类型：{request.equipment_type}。")
            
            # 如果用户指定了后缀
            if request.suffix:
                prompt_parts.append(f"名字必须以「{request.suffix}」结尾。")
            
            config = get_category_config(request.category, request.location)
            if config:
                # 根据配置类型添加参考信息
                if 'weapons' in config or 'armors' in config:
                    all_equipment = config.get('weapons', {}).get('full_names', []) + config.get('armors', {}).get('full_names', [])
                    if all_equipment:
                        samples = random.sample(all_equipment, min(10, len(all_equipment)))
                        prompt_parts.append(f"可参考：{', '.join(samples)}。")
                elif 'prefixes' in config and 'suffixes' in config:
                    prompt_parts.append(f"可使用前缀：{', '.join(random.sample(config['prefixes'], min(8, len(config['prefixes']))))}。")
                    if not request.suffix:  # 如果没有指定后缀，才提供后缀参考
                        prompt_parts.append(f"可使用后缀：{', '.join(random.sample(config['suffixes'], min(8, len(config['suffixes']))))}。")
        
        # 如果是怪物分类，特殊处理类型和后缀
        elif request.category == 'monster':
            # 添加怪物类型要求
            if request.monster_type:
                prompt_parts.append(f"怪物类型：{request.monster_type}。")
            
            # 如果用户指定了后缀
            if request.suffix:
                prompt_parts.append(f"名字必须以「{request.suffix}」结尾。")
            
            config = get_category_config(request.category, request.location)
            if config:
                # 根据配置类型添加参考信息
                if 'full_names' in config or 'mythical_beasts' in config or 'mythical_creatures' in config:
                    all_monsters = config.get('full_names', []) + config.get('mythical_beasts', []) + config.get('mythical_creatures', [])
                    if all_monsters:
                        samples = random.sample(all_monsters, min(10, len(all_monsters)))
                        prompt_parts.append(f"可参考：{', '.join(samples)}。")
                elif 'prefixes' in config and 'suffixes' in config:
                    prompt_parts.append(f"可使用前缀：{', '.join(random.sample(config['prefixes'], min(8, len(config['prefixes']))))}。")
                    if not request.suffix:  # 如果没有指定后缀，才提供后缀参考
                        prompt_parts.append(f"可使用后缀：{', '.join(random.sample(config['suffixes'], min(8, len(config['suffixes']))))}。")
        
        # 如果是道具分类，特殊处理类型和后缀
        elif request.category == 'item':
            # 添加道具类型要求
            if request.item_type:
                prompt_parts.append(f"道具类型：{request.item_type}。")
            
            # 如果用户指定了后缀
            if request.suffix:
                prompt_parts.append(f"名字必须以「{request.suffix}」结尾。")
            
            config = get_category_config(request.category, request.location)
            if config:
                # 根据配置类型添加参考信息
                if 'full_names' in config:
                    samples = random.sample(config['full_names'], min(10, len(config['full_names'])))
                    prompt_parts.append(f"可参考：{', '.join(samples)}。")
                elif 'prefixes' in config and 'suffixes' in config:
                    prompt_parts.append(f"可使用前缀：{', '.join(random.sample(config['prefixes'], min(8, len(config['prefixes']))))}。")
                    if not request.suffix:  # 如果没有指定后缀，才提供后缀参考
                        prompt_parts.append(f"可使用后缀：{', '.join(random.sample(config['suffixes'], min(8, len(config['suffixes']))))}。")
        
        # 如果是势力分类，添加配置参考
        elif request.category == 'power':
            config = get_category_config(request.category, request.location)
            if config:
                # 根据配置类型添加参考信息
                if 'full_names' in config:
                    samples = random.sample(config['full_names'], min(10, len(config['full_names'])))
                    prompt_parts.append(f"可参考：{', '.join(samples)}。")
                elif 'prefixes' in config and 'suffixes' in config:
                    prompt_parts.append(f"可使用前缀：{', '.join(random.sample(config['prefixes'], min(8, len(config['prefixes']))))}。")
                    prompt_parts.append(f"可使用后缀：{', '.join(random.sample(config['suffixes'], min(8, len(config['suffixes']))))}。")
        
        if request.gender and request.gender != "不限":
            prompt_parts.append(f"性别：{request.gender}。")
        
        if request.word_count and request.word_count != "不限":
            word_num = request.word_count.replace("字", "")
            if surname:
                prompt_parts.append(f"名字部分必须是{word_num}个字。")
            else:
                prompt_parts.append(f"名字必须是{word_num}个字。")
        
        if request.requirement:
            prompt_parts.append(f"用户灵感：{request.requirement}。")
        
        prompt_parts.append("生成要求：")
        prompt_parts.append("1. 只返回名字列表，每行一个名字")
        prompt_parts.append("2. 不要有序号、标点或其他说明")
        prompt_parts.append("3. 名字要符合小说场景，有文化内涵")
        prompt_parts.append("4. 结合用户灵感生成符合要求的名字")
        prompt_parts.append("5. 确保返回30个名字")
        
        prompt = "\n".join(prompt_parts)
        
        # 🔥 使用 LLM 工厂（DeepSeekProvider 自动处理 reasoning_content）
        from app.core.llm_config import llm_config
        from app.llm.factory import get_llm_provider
        from app.llm.base import Message

        llm = get_llm_provider(llm_config.get_utility_model())
        response = await llm.chat(
            messages=[Message(role="user", content=prompt)],
            temperature=0.8,
            # 30 个名字需要足够的输出预算，且 V4 默认 thinking=enabled ——
            # 思考与正文共享 max_tokens，500 会先被 reasoning_content 吃满，
            # content 空着回来（本端点历史上两次 500 都是这个形状）。
            max_tokens=2000,
            thinking={"type": "disabled"},
        )

        from app.llm.response_cleaner import clean as clean_response
        content = clean_response(response.content) if response.content else ""
        if not content:
            logger.error(
                f"DeepSeek 返回空内容, finish_reason={response.finish_reason}, "
                f"completion_tokens={response.completion_tokens}, "
                f"reasoning: {response.reasoning_content[:200] if response.reasoning_content else '无'}"
            )
            if response.finish_reason == "length":
                raise HTTPException(
                    status_code=500,
                    detail="生成名字失败：输出在 token 上限处被截断，请重试",
                )
            raise HTTPException(status_code=500, detail="未能生成有效的名字")
        
        # 解析名字列表：去序号/项目符号、去包裹引号、去重、封顶 30。
        # 旧写法只滤 `#` 开头的行 —— 模型一旦不守"不要序号"，"1. 梅博宇"会整串
        # 进名字列表，作者点一下，序号就进了角色名。
        names = _parse_names(content)

        # 确保至少有一些名字
        if not names:
            raise HTTPException(status_code=500, detail="未能生成有效的名字")

        logger.info(f"成功生成 {len(names)} 个名字")

        return NameGenerateResponse(names=names)

    except HTTPException:
        # 内层已经给出准确的 status/detail（500 空内容、504 超时），
        # 不能再被下面那条 except Exception 抓去包一层「生成名字失败: 500: …」——
        # 那样 504 会变成 500，客户端也读不到原本那句话。
        raise
    except httpx.TimeoutException:
        logger.error("DeepSeek API 超时")
        raise HTTPException(status_code=504, detail="生成名字超时，请重试")
    except Exception as e:
        logger.error(f"生成名字失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成名字失败: {str(e)}")


@router.post("/random-surname", response_model=RandomSurnameResponse)
async def get_random_surname(
    request: RandomSurnameRequest,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("快速起名")),
):
    """获取随机姓氏"""
    try:
        surnames_config = get_surnames(request.location)
        
        if request.location == "中国":
            # 中国姓氏分单姓和复姓
            if request.surname_type == "single":
                surname = random.choice(surnames_config.get("single", []))
            elif request.surname_type == "double":
                surname = random.choice(surnames_config.get("double", []))
            else:
                # 随机选择单姓或复姓
                all_surnames = surnames_config.get("single", []) + surnames_config.get("double", [])
                surname = random.choice(all_surnames)
        else:
            # 西方和日本姓氏
            surname = random.choice(surnames_config.get("all", []))
        
        return RandomSurnameResponse(surname=surname)
        
    except Exception as e:
        logger.error(f"获取随机姓氏失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取随机姓氏失败: {str(e)}")
