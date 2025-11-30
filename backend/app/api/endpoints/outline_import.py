"""
大纲模板导入API端点
支持从阅文创作平台导入思维导图模板
"""
import re
import json
import httpx
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, TokenUser
from app.models import User
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


class YuewenTemplateImportRequest(BaseModel):
    """阅文创作模板导入请求"""
    template_id: str
    cookies: Optional[str] = None  # 可选：阅文创作的 Cookie（用于认证）
    x_check_token: Optional[str] = None  # 可选：x-check-token（从浏览器复制）
    timestamp: Optional[str] = None  # 可选：与 x-check-token 对应的 timestamp


class ManualTemplateImportRequest(BaseModel):
    """手动导入模板请求"""
    name: str
    description: str
    data: List[Dict[str, Any]]  # 阅文创作的 data 结构


class MindMapNode(BaseModel):
    """思维导图节点"""
    id: str
    topic: str
    children: Optional[List['MindMapNode']] = None
    expanded: Optional[bool] = True
    direction: Optional[str] = None
    note: Optional[str] = None
    tags: Optional[List[str]] = None


class OutlineTemplateResponse(BaseModel):
    """大纲模板响应"""
    id: str
    name: str
    description: str
    category: str
    mindMap: MindMapNode
    author: Optional[str] = "阅文创作"
    source: Optional[str] = "yuewen"


@router.post("/import-yuewen-template")
async def import_yuewen_template(
    request: YuewenTemplateImportRequest,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    从阅文创作平台导入思维导图模板
    
    - **template_id**: 阅文创作模板ID（从URL中提取）
    
    返回转换后的大纲模板数据
    """
    try:
        logger.info(f"用户 {current_user.id} 开始导入阅文创作模板: {request.template_id}")
        
        # 阅文创作的正确 API 端点（通过分析 JavaScript 找到）
        api_url = f"https://pcwrite.yuewen.com/ccauthorweb/desk/template/getInviteTemplateInfo"
        
        template_data = None
        
        # 发送请求获取模板数据
        async with httpx.AsyncClient(timeout=30.0) as client:
            logger.info(f"调用 API: {api_url}")
            
            import time
            import hashlib
            
            # 使用用户提供的 timestamp，如果没有则使用当前时间
            if request.timestamp:
                timestamp = request.timestamp
                logger.info("使用用户提供的 timestamp")
            else:
                timestamp = str(int(time.time() * 1000))
                logger.info("使用当前时间作为 timestamp")
            
            # 使用用户提供的 x-check-token，如果没有则尝试计算
            if request.x_check_token:
                x_check_token = request.x_check_token
                logger.info("使用用户提供的 x-check-token")
            else:
                # 尝试计算 x-check-token（可能不准确）
                check_string = f"{timestamp}{request.template_id}"
                x_check_token = hashlib.md5(check_string.encode()).hexdigest()
                logger.warning("未提供 x-check-token，使用计算值（可能不准确）")
            
            headers = {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
                "Referer": f"https://pcwrite.yuewen.com/authorh5/templateshare/{request.template_id}",
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Accept-Encoding": "gzip, deflate, br, zstd",
                "Connection": "keep-alive",
                "Content-Type": "application/x-www-form-urlencoded",
                "ptform": "authorwrite",
                "timestamp": timestamp,
                "x-time": timestamp,
                "x-check-token": x_check_token,
                "sec-ch-ua": '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-platform": '"macOS"',
                "sec-fetch-dest": "empty",
                "sec-fetch-mode": "cors",
                "sec-fetch-site": "same-origin",
            }
            
            # 如果提供了 Cookie，添加到请求头
            if request.cookies:
                headers["Cookie"] = request.cookies
                logger.info("使用提供的 Cookie 进行认证")
            else:
                logger.warning("未提供 Cookie，可能无法通过认证")
            
            # 记录请求详情
            logger.info(f"请求参数: shareId={request.template_id}")
            logger.info(f"timestamp: {timestamp}")
            logger.info(f"x-check-token: {x_check_token}")
            
            response = await client.get(
                api_url,
                params={"shareId": request.template_id},
                headers=headers
            )
            
            if response.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"API 请求失败: HTTP {response.status_code}"
                )
            
            data = response.json()
            logger.info(f"API 响应: {json.dumps(data, ensure_ascii=False)[:500]}")
            
            # 检查返回码（2000 表示成功）
            return_code = data.get("returnCode")
            if return_code != 2000:
                error_msg = data.get('returnMsg', '未知错误')
                logger.error(f"API 返回错误: returnCode={return_code}, returnMsg={error_msg}")
                
                # 如果是参数异常或认证错误，提供更详细的说明
                if return_code in [4000, 4103]:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="该模板需要登录阅文创作才能访问。请在浏览器中登录后，使用开发者工具复制模板数据手动导入。"
                    )
                
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"获取模板失败: {error_msg}"
                )
            
            logger.info("API 调用成功！")
            
            template_data = data.get("result")
            if not template_data:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="模板数据为空"
                )
            
            logger.info(f"成功获取模板数据")
        
        # 转换为我们的模板格式
        converted_template = _convert_yuewen_template(template_data, request.template_id)
        
        # 保存到数据库
        from app.models import Outline, Work
        
        # 获取用户的第一个作品（或者让前端传入 work_id）
        work = db.query(Work).filter(Work.user_id == current_user.id).first()
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="请先创建作品"
            )
        
        # 检查是否已存在同名大纲
        existing = db.query(Outline).filter(
            Outline.title == converted_template['name'],
            Outline.user_id == current_user.id
        ).first()
        
        if not existing:
            # 创建大纲记录
            outline = Outline(
                work_id=work.id,
                user_id=current_user.id,
                title=converted_template['name'],
                structure={
                    "total_chapters": 0,
                    "target_word_count": 0,
                    "narrative_structure": "导入模板",
                    "chapters": []
                },
                generation_prompt=f"从阅文创作导入: {converted_template['name']}",
                generation_context={
                    "source": "yuewen",
                    "template_id": request.template_id,
                    "mindmap": converted_template.get('mindMap')
                }
            )
            
            db.add(outline)
            db.commit()
            db.refresh(outline)
            
            logger.info(f"已保存到数据库: outline_id={outline.id}")
            converted_template['outline_id'] = outline.id
        else:
            logger.info(f"大纲已存在: {existing.title} (ID: {existing.id})")
            converted_template['outline_id'] = existing.id
        
        logger.info(f"成功导入阅文创作模板: {converted_template['name']}")
        
        return {
            "success": True,
            "message": "导入成功",
            "data": converted_template
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"导入失败: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"导入失败: {str(e)}"
        )


def _convert_yuewen_template(yuewen_data: Dict[str, Any], template_id: str) -> Dict[str, Any]:
    """
    将阅文创作的模板数据转换为我们的格式
    
    Args:
        yuewen_data: 阅文创作的原始数据
        template_id: 模板ID
        
    Returns:
        转换后的模板数据
    """
    # 实际的 API 响应结构：
    # result: {
    #   detail: {
    #     type: "overview",
    #     title: "莲花地图",
    #     templateTitle: "整套模版",
    #     templateId: 10001,
    #     data: [
    #       {
    #         type: "outline",
    #         sceneType: 1,
    #         data: [{title: "...", content: "...", sublist: [...]}]
    #       },
    #       {
    #         type: "role",
    #         sceneType: 2,
    #         data: [{title: "...", content: "...", sublist: [...]}]
    #       },
    #       {
    #         type: "set",
    #         sceneType: 3,
    #         data: [{title: "...", content: "...", sublist: [...]}]
    #       }
    #     ]
    #   },
    #   templates: [...]
    # }
    
    # 提取 detail 对象
    detail = yuewen_data.get("detail", yuewen_data)
    
    # 提取基本信息
    name = detail.get("title", "未命名模板")
    template_title = detail.get("templateTitle", "")
    template_type = detail.get("type", "")
    
    # 从 templates 数组中找到对应的描述
    templates = yuewen_data.get("templates", [])
    description = ""
    for tmpl in templates:
        if tmpl.get("title") == name:
            description = tmpl.get("desc", "")
            break
    
    if not description:
        description = f"{template_title} - {template_type}"
    
    # 提取思维导图数据
    mind_map_raw = None
    all_data = detail.get("data", [])
    
    # 记录所有数据类型，便于调试
    data_types = [section.get("type") for section in all_data]
    logger.info(f"模板包含的数据类型: {data_types}")
    
    # 提取可用于构建思维导图的数据
    # 支持多种类型：outline（总纲）、story（细纲）、first（开头）、chapter（章节）
    valid_types = ["outline", "story", "first", "chapter"]
    outline_data_list = []
    for section in all_data:
        section_type = section.get("type")
        if section_type in valid_types:
            outline_data_list.append(section)
            logger.info(f"找到可用数据段，类型: {section_type}")
    
    logger.info(f"共找到 {len(outline_data_list)} 个可用数据段")
    
    # 转换思维导图节点
    if not outline_data_list:
        available_types = ", ".join(data_types) if data_types else "无"
        raise ValueError(f"未找到可用的大纲数据。模板包含的类型: {available_types}。支持的类型: {', '.join(valid_types)}")
    
    # 从阅文创作的 outline 数据构建思维导图
    mind_map = _build_mindmap_from_yuewen_data(name, outline_data_list)
    
    # 验证思维导图是否有效
    if not mind_map.get("children"):
        raise ValueError("思维导图数据为空，解析失败")
    
    logger.info(f"成功构建思维导图，根节点有 {len(mind_map.get('children', []))} 个子节点")
    logger.debug(f"思维导图结构: {json.dumps(mind_map, ensure_ascii=False)[:500]}")
    
    # 推断分类
    category = _infer_category(name, description)
    
    return {
        "id": f"yuewen-{template_id}",
        "name": name,
        "description": description,
        "category": category,
        "mindMap": mind_map,
        "author": "阅文创作",
        "source": "yuewen",
        "usageCount": 0,
        "createdAt": None,
        "updatedAt": None
    }


def _build_mindmap_from_yuewen_data(name: str, data_list: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    从阅文创作的 outline data 结构构建思维导图
    
    Args:
        name: 模板名称
        data_list: 阅文创作的 outline data 数组
        
    Returns:
        思维导图根节点
    """
    import re
    from html.parser import HTMLParser
    
    class HeadingExtractor(HTMLParser):
        def __init__(self):
            super().__init__()
            self.headings = []
            self.current_tag = None
            self.current_text = []
        
        def handle_starttag(self, tag, attrs):
            if tag in ['h1', 'h2', 'h3']:
                self.current_tag = tag
                self.current_text = []
        
        def handle_endtag(self, tag):
            if tag in ['h1', 'h2', 'h3'] and self.current_tag == tag:
                text = ''.join(self.current_text).strip()
                if text:
                    self.headings.append((tag, text))
                self.current_tag = None
                self.current_text = []
        
        def handle_data(self, data):
            if self.current_tag:
                self.current_text.append(data)
    
    children = []
    
    # 遍历每个 outline section
    for section in data_list:
        section_data = section.get("data", [])
        
        for item in section_data:
            # 获取 content HTML
            content = item.get("content", "")
            if not content:
                continue
            
            # 解析 HTML 内容
            parser = HeadingExtractor()
            parser.feed(content)
            
            # 构建层级结构
            # h1 -> 一级节点
            # h2 -> h1 的子节点
            # h3 -> h2 的子节点
            
            current_h1 = None
            current_h2 = None
            node_counter = 0
            
            for tag, text in parser.headings:
                node_counter += 1
                
                if tag == 'h1':
                    # 创建一级节点
                    current_h1 = {
                        "id": f"node-{node_counter}",
                        "topic": text,
                        "children": []
                    }
                    children.append(current_h1)
                    current_h2 = None
                    
                elif tag == 'h2':
                    # 创建二级节点
                    current_h2 = {
                        "id": f"node-{node_counter}",
                        "topic": text,
                        "children": []
                    }
                    if current_h1:
                        current_h1["children"].append(current_h2)
                    else:
                        # 如果没有 h1，直接作为根节点的子节点
                        children.append(current_h2)
                    
                elif tag == 'h3':
                    # 创建三级节点
                    h3_node = {
                        "id": f"node-{node_counter}",
                        "topic": text
                    }
                    if current_h2:
                        current_h2["children"].append(h3_node)
                    elif current_h1:
                        current_h1["children"].append(h3_node)
                    else:
                        # 如果没有父节点，直接作为根节点的子节点
                        children.append(h3_node)
            
            # 清理空的 children 数组
            def clean_empty_children(node):
                if "children" in node and len(node["children"]) == 0:
                    del node["children"]
                elif "children" in node:
                    for child in node["children"]:
                        clean_empty_children(child)
            
            for child in children:
                clean_empty_children(child)
    
    # 为根节点的直接子节点分配方向
    mid = len(children) // 2
    for i, child in enumerate(children):
        child["direction"] = "right" if i < mid else "left"
    
    return {
        "id": "root",
        "topic": name,
        "children": children
    }


def _convert_mind_map_node(node_data: Dict[str, Any], parent_direction: Optional[str] = None) -> Dict[str, Any]:
    """
    递归转换思维导图节点
    
    Args:
        node_data: 阅文创作的节点数据
        parent_direction: 父节点方向
        
    Returns:
        转换后的节点数据
    """
    # 阅文创作的节点结构可能包含：id, data.text, children 等字段
    node_id = node_data.get("id", f"node-{id(node_data)}")
    topic = node_data.get("data", {}).get("text") or node_data.get("topic") or node_data.get("title", "")
    
    # 处理子节点
    children = []
    raw_children = node_data.get("children", [])
    
    # 如果是根节点的子节点，分配方向
    if parent_direction is None and raw_children:
        # 根节点的子节点分左右
        mid = len(raw_children) // 2
        for i, child in enumerate(raw_children):
            direction = "right" if i < mid else "left"
            converted_child = _convert_mind_map_node(child, direction)
            converted_child["direction"] = direction
            children.append(converted_child)
    else:
        # 其他节点不设置方向
        for child in raw_children:
            children.append(_convert_mind_map_node(child, parent_direction))
    
    result = {
        "id": node_id,
        "topic": topic,
    }
    
    if children:
        result["children"] = children
    
    # 添加可选字段
    if node_data.get("note"):
        result["note"] = node_data["note"]
    
    if node_data.get("tags"):
        result["tags"] = node_data["tags"]
    
    return result


def _infer_category(name: str, description: str) -> str:
    """
    根据名称和描述推断分类
    
    Args:
        name: 模板名称
        description: 模板描述
        
    Returns:
        分类ID
    """
    text = f"{name} {description}".lower()
    
    # 分类关键词映射
    category_keywords = {
        "xuanhuan": ["玄幻", "修仙", "仙侠", "修真", "灵气", "境界"],
        "dushi": ["都市", "现代", "都会", "职场", "商战"],
        "yanqing": ["言情", "爱情", "恋爱", "浪漫", "甜宠"],
        "xuanyi": ["悬疑", "推理", "侦探", "解谜", "秘密"],
        "kehuan": ["科幻", "未来", "星际", "机甲", "科技"],
    }
    
    for category, keywords in category_keywords.items():
        if any(keyword in text for keyword in keywords):
            return category
    
    return "all"
