from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
import logging

from app.api.deps import get_db, get_current_user
from app.schemas.work import (
    WorkCreate, WorkUpdate, WorkResponse, WorkSimpleResponse,
    WorkListResponse, WorkDetailResponse, WorkSimpleUpdateResponse,
    WorldBuildingApiResponse, WorldBuildingUpdate, WorldBuildingResponse, SimplifiedWorldbuildingData,
    SimplifiedWorldbuildingUpdate, SimplifiedWorldbuildingResponse, SimplifiedWorldbuildingApiResponse,
    WorkCompleteConfig, WorkCompleteConfigResponse,
    WorkConfigUpdate, WorkConfigUpdateResponse,
    WorkBasicConfig, WorkBasicConfigResponse,
    StepThemeConfig, StepWorldConfig,
    WorkStepStatus, StepConfigStatus,
    CharacterBasic, OutlineBasic, ChapterBasic
)
from app.models import User, Work, WorkWorldBuilding  # 导入模型
from app.middlewares import validate_resource_ownership

# 设置日志记录
logger = logging.getLogger(__name__)

router = APIRouter()

# 创建资源所有权验证器
validate_work_ownership = validate_resource_ownership(Work)

@router.post("/create", response_model=WorkDetailResponse, status_code=status.HTTP_201_CREATED)
def create_work(
    work_data: WorkCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    创建新作品（包含基本信息和世界观构建）
    """
    try:
        # 创建作品基本信息
        work = Work(
            work_name=work_data.work_name,
            novel_genre=work_data.novel_genre,
            writing_style=work_data.writing_style,
            basic_info_extra=work_data.basic_info_extra or {},
            user_id=current_user.id
        )
        db.add(work)
        db.flush()  # 获取work的ID但不提交事务
        
        # 如果提供了世界观构建信息，创建世界观记录
        worldbuilding = None
        if work_data.worldbuilding:
            worldbuilding = WorkWorldBuilding(
                work_id=work.id,
                environment_setting=work_data.worldbuilding.environment_setting,
                social_structure=work_data.worldbuilding.social_structure,
                rule_system=work_data.worldbuilding.rule_system,
                historical_background=work_data.worldbuilding.historical_background,
                worldbuilding_extra=work_data.worldbuilding.worldbuilding_extra or {},
                user_id=current_user.id
            )
            db.add(worldbuilding)
        
        db.commit()
        db.refresh(work)
        
        # 构建响应数据
        worldbuilding_response = None
        if worldbuilding:
            db.refresh(worldbuilding)
            worldbuilding_response = WorldBuildingResponse.model_validate(worldbuilding)
        
        work_response = WorkResponse.model_validate(work)
        work_response.worldbuilding = worldbuilding_response
        
        return WorkDetailResponse(
            success=True,
            message="作品创建成功",
            data=work_response
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"创建作品失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建作品失败: {str(e)}"
        )

@router.get("/list", response_model=WorkListResponse)
def list_works(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    work_name: Optional[str] = None,
    novel_genre: Optional[str] = None,
    writing_style: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取当前用户的作品列表
    """
    try:
        # 查询作品，包含世界观构建信息
        query = db.query(Work).filter(Work.user_id == current_user.id)
        
        # 添加筛选条件
        if work_name:
            query = query.filter(Work.work_name.ilike(f"%{work_name}%"))
        if novel_genre:
            query = query.filter(Work.novel_genre == novel_genre)
        if writing_style:
            query = query.filter(Work.writing_style == writing_style)
        
        # 计算总数
        total = query.count()
        
        # 分页查询
        works = query.offset(skip).limit(limit).all()
        
        # 批量获取世界观构建信息
        work_ids = [work.id for work in works]
        worldbuildings = {}
        if work_ids:
            worldbuilding_list = db.query(WorkWorldBuilding).filter(
                WorkWorldBuilding.work_id.in_(work_ids)
            ).all()
            for wb in worldbuilding_list:
                worldbuildings[wb.work_id] = WorldBuildingResponse.model_validate(wb)
        
        # 构建响应数据
        works_data = []
        for work in works:
            work_response = WorkResponse.model_validate(work)
            work_response.worldbuilding = worldbuildings.get(work.id)
            works_data.append(work_response)
        
        return WorkListResponse(
            success=True,
            message="获取作品列表成功",
            data={"items": works_data, "total": total}
        )
        
    except Exception as e:
        logger.error(f"获取作品列表失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品列表失败: {str(e)}"
        )

@router.get("/{work_id}", response_model=WorkDetailResponse)
def get_work(
    work: Work = Depends(validate_work_ownership),
    db: Session = Depends(get_db)
):
    """
    获取指定作品详情（包含世界观构建信息）
    """
    try:
        # 获取世界观构建信息
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        # 构建响应数据
        worldbuilding_response = None
        if worldbuilding:
            worldbuilding_response = WorldBuildingResponse.model_validate(worldbuilding)
        
        work_response = WorkResponse.model_validate(work)
        work_response.worldbuilding = worldbuilding_response
        
        return WorkDetailResponse(
            success=True,
            message="获取作品详情成功",
            data=work_response
        )
        
    except Exception as e:
        logger.error(f"获取作品详情失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品详情失败: {str(e)}"
        )

@router.put("/{work_id}", response_model=WorkDetailResponse)
def update_work(
    work_data: WorkUpdate,
    work: Work = Depends(validate_work_ownership),
    db: Session = Depends(get_db)
):
    """
    更新作品信息（包含基本信息和世界观构建）
    """
    try:
        # 更新作品基本信息
        if work_data.work_name:
            work.work_name = work_data.work_name
        if work_data.novel_genre:
            work.novel_genre = work_data.novel_genre
        if work_data.writing_style:
            work.writing_style = work_data.writing_style
        if work_data.basic_info_extra is not None:
            work.basic_info_extra = work_data.basic_info_extra
        
        # 更新世界观构建信息
        if work_data.worldbuilding:
            # 查找现有的世界观记录
            worldbuilding = db.query(WorkWorldBuilding).filter(
                WorkWorldBuilding.work_id == work.id
            ).first()
            
            if worldbuilding:
                # 更新现有记录
                if work_data.worldbuilding.environment_setting is not None:
                    worldbuilding.environment_setting = work_data.worldbuilding.environment_setting
                if work_data.worldbuilding.social_structure is not None:
                    worldbuilding.social_structure = work_data.worldbuilding.social_structure
                if work_data.worldbuilding.rule_system is not None:
                    worldbuilding.rule_system = work_data.worldbuilding.rule_system
                if work_data.worldbuilding.historical_background is not None:
                    worldbuilding.historical_background = work_data.worldbuilding.historical_background
                if work_data.worldbuilding.worldbuilding_extra is not None:
                    worldbuilding.worldbuilding_extra = work_data.worldbuilding.worldbuilding_extra
            else:
                # 创建新的世界观记录
                worldbuilding = WorkWorldBuilding(
                    work_id=work.id,
                    environment_setting=work_data.worldbuilding.environment_setting,
                    social_structure=work_data.worldbuilding.social_structure,
                    rule_system=work_data.worldbuilding.rule_system,
                    historical_background=work_data.worldbuilding.historical_background,
                    worldbuilding_extra=work_data.worldbuilding.worldbuilding_extra or {},
                    user_id=work.user_id
                )
                db.add(worldbuilding)
        
        db.commit()
        db.refresh(work)
        
        # 获取最新的世界观构建信息
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        # 构建响应数据
        worldbuilding_response = None
        if worldbuilding:
            db.refresh(worldbuilding)
            worldbuilding_response = WorldBuildingResponse.model_validate(worldbuilding)
        
        work_response = WorkResponse.model_validate(work)
        work_response.worldbuilding = worldbuilding_response
        
        return WorkDetailResponse(
            success=True,
            message="更新作品成功",
            data=work_response
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"更新作品失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新作品失败: {str(e)}"
        )

@router.delete("/{work_id}", response_model=WorkDetailResponse)
def delete_work(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    删除作品（级联删除世界观构建信息）
    """
    logger.info(f"尝试删除作品，ID: {work_id}，用户ID: {current_user.id}")
    
    try:
        # 首先检查作品是否存在且属于当前用户
        work = db.query(Work).filter(Work.id == work_id, Work.user_id == current_user.id).first()
        
        if not work:
            logger.warning(f"删除失败: 作品不存在或不属于当前用户，作品ID: {work_id}，用户ID: {current_user.id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权删除"
            )
        
        # 记录要删除的作品信息
        logger.info(f"找到要删除的作品: ID={work.id}, 名称='{work.work_name}', 用户ID={work.user_id}")
        
        # 由于设置了cascade="all, delete-orphan"，删除作品时会自动删除关联的世界观构建信息
        db.delete(work)
        db.commit()
        
        logger.info(f"成功删除作品，ID: {work_id}")
        
        return WorkDetailResponse(
            success=True,
            message="删除作品成功",
            data={"id": work_id}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除作品时发生错误，作品ID: {work_id}，错误: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除作品失败: {str(e)}"
        )

# ===================== 快速配置API =====================

@router.put("/{work_id}/basic", response_model=WorkSimpleUpdateResponse)
def update_work_basic(
    work_id: str,
    basic_data: StepThemeConfig,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    快速更新作品基础信息（类型设定）
    
    专用于基础三要素更新：
    - 作品名称
    - 小说类型  
    - 写作风格
    
    优势：
    - 响应数据最小化，不包含basic_info_extra
    - 专注核心字段，性能更佳
    - 避免不必要的数据传输
    """
    try:
        logger.info(f"快速更新作品基础信息，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 只更新核心基础信息
        work.work_name = basic_data.work_name
        work.novel_genre = basic_data.novel_genre
        work.writing_style = basic_data.writing_style
        
        db.commit()
        db.refresh(work)
        
        # 返回简化响应
        work_simple = WorkSimpleResponse.model_validate(work)
        
        return WorkSimpleUpdateResponse(
            success=True,
            message="更新作品基础信息成功",
            data=work_simple
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"快速更新作品基础信息失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新作品基础信息失败: {str(e)}"
        )

# ===================== 配置管理API =====================

@router.get("/{work_id}/basic-config", response_model=WorkBasicConfigResponse)
def get_work_basic_config(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取作品的基础配置信息
    
    仅包含：
    - 作品基本信息（名称、类型、风格等）
    - 世界观构建信息
    
    不包含角色、大纲、章节等扩展信息
    """
    try:
        logger.info(f"获取作品基础配置，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 获取世界观构建信息
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        # 构建主题配置数据
        step_theme = StepThemeConfig(
            work_name=work.work_name,
            novel_genre=work.novel_genre,
            writing_style=work.writing_style
        )
        
        # 构建世界观配置数据 - 只使用新的简化格式
        if worldbuilding and worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
            simplified_data = worldbuilding.worldbuilding_extra["simplified_data"]
            step_world = StepWorldConfig(
                env=simplified_data.get("env", []),
                soc=simplified_data.get("soc", []),
                rules=simplified_data.get("rules", []),
                history=simplified_data.get("history", [])
            )
        else:
            # 没有简化数据时返回空数组
            step_world = StepWorldConfig(
                env=[],
                soc=[],
                rules=[],
                history=[]
            )
        
        # 构建基础配置响应
        basic_config = WorkBasicConfig(
            stepTheme=step_theme,
            stepWorld=step_world
        )
        
        return WorkBasicConfigResponse(
            success=True,
            message="获取作品基础配置成功",
            data=basic_config
        )
        
    except Exception as e:
        logger.error(f"获取作品基础配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品基础配置失败: {str(e)}"
        )

def _analyze_step_status(work: Work, worldbuilding: Optional[WorkWorldBuilding]) -> WorkStepStatus:
    """
    分析作品的步骤完成状态
    基于已有数据智能判断各步骤的完成情况
    """
    step_configs = StepConfigStatus()
    steps_completed = [False, False, False, False]
    current_step = 0
    
    # Step 1: 基础配置分析
    step1_completed_count = 0
    
    # 检查类型主题配置
    if work.work_name and work.work_name != "未命名作品" and work.novel_genre != "其他" and work.writing_style != "其他":
        step_configs.genre = True
        step1_completed_count += 1
    
    # 检查世界观构建配置 - 只检查简化数据格式
    if worldbuilding and worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
        simplified_data = worldbuilding.worldbuilding_extra["simplified_data"]
        if any(simplified_data.get(field, []) for field in ["env", "soc", "rules", "history"]):
            step_configs.worldbuilding = True
            step1_completed_count += 1
    
    # TODO: 角色和冲突配置 (未来实现时从相关表查询)
    # step_configs.characters = check_characters(work.id)
    # step_configs.conflicts = check_conflicts(work.id)
    
    # Step1完成判断 (当前只检查已实现的功能)
    if step1_completed_count >= 2:  # 类型主题 + 世界观构建
        steps_completed[0] = True
        current_step = max(current_step, 1)
    
    # Step 2: 大纲架构 (未来实现)
    # TODO: 检查大纲配置
    # if check_outlines(work.id):
    #     step_configs.outline = True
    #     steps_completed[1] = True
    #     current_step = max(current_step, 2)
    
    # Step 3: 逻辑检查 (未来实现)  
    # TODO: 检查章节和初稿
    # if check_chapters_and_draft(work.id):
    #     step_configs.chapters = True
    #     step_configs.draft = True
    #     steps_completed[2] = True
    #     current_step = max(current_step, 3)
    
    # Step 4: 可选配置 (未来实现)
    # TODO: 检查逻辑校验和文学性
    # if check_optional_configs(work.id):
    #     step_configs.logic = True
    #     step_configs.style = True
    #     steps_completed[3] = True
    #     current_step = 4
    
    return WorkStepStatus(
        current_step=current_step,
        step_configs=step_configs,
        steps_completed=steps_completed
    )

@router.get("/{work_id}/complete", response_model=WorkCompleteConfigResponse)
def get_work_complete_config(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取作品的完整配置信息
    
    包含：
    - 基础信息和世界观构建
    - 角色、大纲、章节信息 (当前为占位)
    - 步骤完成状态
    - 配置版本信息
    
    支持未来扩展：当模块实现后，将自动包含真实数据
    """
    try:
        logger.info(f"获取作品完整配置，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 获取世界观构建信息
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        # 构建基础信息响应，包含简化数据格式
        worldbuilding_response = None
        if worldbuilding:
            worldbuilding_response = WorldBuildingResponse.model_validate(worldbuilding)
            # 从worldbuilding_extra中提取simplified_data
            if worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
                simplified_data_dict = worldbuilding.worldbuilding_extra["simplified_data"]
                worldbuilding_response.simplified_data = SimplifiedWorldbuildingData.model_validate(simplified_data_dict)
        
        work_response = WorkResponse.model_validate(work)
        work_response.worldbuilding = worldbuilding_response
        
        # 分析步骤状态
        step_status = _analyze_step_status(work, worldbuilding)
        
        # 获取扩展信息 (当前为占位，未来扩展)
        characters = []  # TODO: 从角色表查询
        outlines = []    # TODO: 从大纲表查询  
        chapters = []    # TODO: 从章节表查询
        
        # 构建完整配置响应
        complete_config = WorkCompleteConfig(
            basic_info=work_response,
            characters=characters,
            outlines=outlines,
            chapters=chapters,
            step_status=step_status,
            config_version="1.0",
            last_updated=work.updated_at
        )
        
        return WorkCompleteConfigResponse(
            success=True,
            message="获取作品完整配置成功",
            data=complete_config
        )
        
    except Exception as e:
        logger.error(f"获取作品完整配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品完整配置失败: {str(e)}"
        )

@router.put("/{work_id}/config", response_model=WorkConfigUpdateResponse)
def update_work_config(
    work_id: str,
    config_data: WorkConfigUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    更新作品配置信息 (优化版本：返回简化响应)
    
    支持部分更新：
    - 基础信息更新 (已实现)
    - 步骤状态更新
    - 未来模块配置更新 (预留)
    
    向后兼容：新版本的配置更新不会破坏旧版本数据
    优化：只返回必要的基础信息，不包含basic_info_extra
    """
    try:
        logger.info(f"更新作品配置，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 更新基础信息
        if config_data.basic_info:
            if config_data.basic_info.work_name:
                work.work_name = config_data.basic_info.work_name
            if config_data.basic_info.novel_genre:
                work.novel_genre = config_data.basic_info.novel_genre
            if config_data.basic_info.writing_style:
                work.writing_style = config_data.basic_info.writing_style
            
            # 仅在确实需要时更新basic_info_extra
            if config_data.basic_info.basic_info_extra is not None:
                work.basic_info_extra = config_data.basic_info.basic_info_extra
            
            # 更新世界观信息
            if config_data.basic_info.worldbuilding:
                worldbuilding = db.query(WorkWorldBuilding).filter(
                    WorkWorldBuilding.work_id == work.id
                ).first()
                
                wb_data = config_data.basic_info.worldbuilding
                
                if worldbuilding:
                    # 更新现有记录
                    if wb_data.environment_setting is not None:
                        worldbuilding.environment_setting = wb_data.environment_setting
                    if wb_data.social_structure is not None:
                        worldbuilding.social_structure = wb_data.social_structure
                    if wb_data.rule_system is not None:
                        worldbuilding.rule_system = wb_data.rule_system
                    if wb_data.historical_background is not None:
                        worldbuilding.historical_background = wb_data.historical_background
                    if wb_data.worldbuilding_extra is not None:
                        worldbuilding.worldbuilding_extra = wb_data.worldbuilding_extra
                    
                    # 处理简化数据格式
                    if wb_data.simplified_data is not None:
                        if not worldbuilding.worldbuilding_extra:
                            worldbuilding.worldbuilding_extra = {}
                        worldbuilding.worldbuilding_extra["simplified_data"] = wb_data.simplified_data.model_dump()
                        
                else:
                    # 创建新记录 - 只使用新的简化格式
                    extra_data = wb_data.worldbuilding_extra or {}
                    if wb_data.simplified_data:
                        extra_data["simplified_data"] = wb_data.simplified_data.model_dump()
                        
                    worldbuilding = WorkWorldBuilding(
                        work_id=work.id,
                        environment_setting=wb_data.environment_setting,
                        social_structure=wb_data.social_structure,
                        rule_system=wb_data.rule_system,
                        historical_background=wb_data.historical_background,
                        worldbuilding_extra=extra_data,
                        user_id=work.user_id
                    )
                    db.add(worldbuilding)
        
        # 更新步骤状态 (存储在专门的extra字段中)
        if config_data.step_status:
            if not work.basic_info_extra:
                work.basic_info_extra = {}
            work.basic_info_extra["step_status"] = config_data.step_status.model_dump()
        
        db.commit()
        db.refresh(work)
        
        # 返回简化响应，只包含基础字段，不包含basic_info_extra
        return WorkConfigUpdateResponse(
            success=True,
            message="更新作品配置成功",
            data={
                "work_id": work.id, 
                "work_name": work.work_name,
                "novel_genre": work.novel_genre,
                "writing_style": work.writing_style,
                "updated_at": work.updated_at
            }
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"更新作品配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新作品配置失败: {str(e)}"
        )

# ===================== 未来扩展预留接口 =====================

@router.get("/{work_id}/characters", response_model=WorkConfigUpdateResponse)
def get_work_characters(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取作品角色信息 (预留接口)
    
    当角色模块实现后，此接口将返回完整的角色数据
    当前返回占位数据
    """
    # 验证作品所有权
    work = db.query(Work).filter(
        Work.id == work_id, 
        Work.user_id == current_user.id
    ).first()
    
    if not work:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="作品不存在或您无权访问"
        )
    
    # TODO: 实现角色查询逻辑
    return WorkConfigUpdateResponse(
        success=True,
        message="获取角色信息成功 (当前为占位实现)",
        data={"characters": [], "placeholder": True}
    )

@router.get("/{work_id}/outlines", response_model=WorkConfigUpdateResponse)  
def get_work_outlines(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取作品大纲信息 (预留接口)
    
    当大纲模块实现后，此接口将返回完整的大纲数据
    当前返回占位数据
    """
    # 验证作品所有权
    work = db.query(Work).filter(
        Work.id == work_id, 
        Work.user_id == current_user.id
    ).first()
    
    if not work:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="作品不存在或您无权访问"
        )
    
    # TODO: 实现大纲查询逻辑
    return WorkConfigUpdateResponse(
        success=True,
        message="获取大纲信息成功 (当前为占位实现)",
        data={"outlines": [], "placeholder": True}
    )

# ===================== 世界观设定独立接口 =====================

@router.put("/{work_id}/worldbuilding", response_model=WorldBuildingApiResponse)
def save_worldbuilding(
    work_id: str,
    worldbuilding_data: WorldBuildingUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    独立保存世界观设定
    
    支持新的简化数据格式，根据用户关键词个数生成对应的数据结构
    """
    try:
        logger.info(f"保存世界观设定，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 查找现有的世界观记录
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        if worldbuilding:
            # 更新现有记录
            if worldbuilding_data.environment_setting is not None:
                worldbuilding.environment_setting = worldbuilding_data.environment_setting
            if worldbuilding_data.social_structure is not None:
                worldbuilding.social_structure = worldbuilding_data.social_structure
            if worldbuilding_data.rule_system is not None:
                worldbuilding.rule_system = worldbuilding_data.rule_system
            if worldbuilding_data.historical_background is not None:
                worldbuilding.historical_background = worldbuilding_data.historical_background
            if worldbuilding_data.worldbuilding_extra is not None:
                worldbuilding.worldbuilding_extra = worldbuilding_data.worldbuilding_extra
            
            # 处理新的简化数据格式
            if worldbuilding_data.simplified_data is not None:
                if not worldbuilding.worldbuilding_extra:
                    worldbuilding.worldbuilding_extra = {}
                worldbuilding.worldbuilding_extra["simplified_data"] = worldbuilding_data.simplified_data.model_dump()
                
        else:
            # 创建新记录
            extra_data = worldbuilding_data.worldbuilding_extra or {}
            if worldbuilding_data.simplified_data:
                extra_data["simplified_data"] = worldbuilding_data.simplified_data.model_dump()
                
            worldbuilding = WorkWorldBuilding(
                work_id=work.id,
                environment_setting=worldbuilding_data.environment_setting,
                social_structure=worldbuilding_data.social_structure,
                rule_system=worldbuilding_data.rule_system,
                historical_background=worldbuilding_data.historical_background,
                worldbuilding_extra=extra_data,
                user_id=work.user_id
            )
            db.add(worldbuilding)
        
        db.commit()
        db.refresh(worldbuilding)
        
        # 构建响应，包含简化数据格式
        response_data = WorldBuildingResponse.model_validate(worldbuilding)
        
        # 从worldbuilding_extra中提取simplified_data
        if worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
            simplified_data_dict = worldbuilding.worldbuilding_extra["simplified_data"]
            response_data.simplified_data = SimplifiedWorldbuildingData.model_validate(simplified_data_dict)
        
        return WorldBuildingApiResponse(
            success=True,
            message="保存世界观设定成功",
            data=response_data
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"保存世界观设定失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"保存世界观设定失败: {str(e)}"
        )

@router.get("/{work_id}/worldbuilding", response_model=WorldBuildingApiResponse)
def get_worldbuilding(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取世界观设定
    
    返回包含简化数据格式的世界观设定
    """
    try:
        logger.info(f"获取世界观设定，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 查找世界观记录
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        if not worldbuilding:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="世界观设定不存在"
            )
        
        # 构建响应，包含简化数据格式
        response_data = WorldBuildingResponse.model_validate(worldbuilding)
        
        # 从worldbuilding_extra中提取simplified_data
        if worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
            simplified_data_dict = worldbuilding.worldbuilding_extra["simplified_data"]
            response_data.simplified_data = SimplifiedWorldbuildingData.model_validate(simplified_data_dict)
        
        return WorldBuildingApiResponse(
            success=True,
            message="获取世界观设定成功",
            data=response_data
        )
        
    except Exception as e:
        logger.error(f"获取世界观设定失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取世界观设定失败: {str(e)}"
        )

# ===================== 简化世界观设定接口 =====================

@router.put("/{work_id}/worldbuilding-simple", response_model=SimplifiedWorldbuildingApiResponse)
def save_simplified_worldbuilding(
    work_id: str,
    worldbuilding_data: SimplifiedWorldbuildingUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    保存简化世界观设定 - 只包含必要的4个字段
    
    入参格式：
    {
        "env": ["地理环境：这片大陆被称作"雾霭之境"..."],
        "soc": ["", ""],
        "rules": ["", ""],
        "history": ["", ""]
    }
    """
    try:
        logger.info(f"保存简化世界观设定，作品ID: {work_id}")
        logger.info(f"接收到的数据: {worldbuilding_data.model_dump()}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            logger.error(f"作品不存在或无权访问: work_id={work_id}, user_id={current_user.id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 查找现有的世界观记录
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        if worldbuilding:
            # 更新现有记录 - 只使用新的简化数据格式
            # 创建新的dict对象确保SQLAlchemy检测到变化
            updated_extra = worldbuilding.worldbuilding_extra.copy() if worldbuilding.worldbuilding_extra else {}
            updated_extra["simplified_data"] = {
                "env": worldbuilding_data.env,
                "soc": worldbuilding_data.soc,
                "rules": worldbuilding_data.rules,
                "history": worldbuilding_data.history
            }
            
            # 重新赋值整个字段，确保SQLAlchemy检测到变化
            worldbuilding.worldbuilding_extra = updated_extra
            
            # 显式标记字段为脏数据
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(worldbuilding, 'worldbuilding_extra')
            
        else:
            # 创建新记录 - 只使用新的简化数据格式
            worldbuilding = WorkWorldBuilding(
                work_id=work.id,
                worldbuilding_extra={
                    "simplified_data": {
                        "env": worldbuilding_data.env,
                        "soc": worldbuilding_data.soc,
                        "rules": worldbuilding_data.rules,
                        "history": worldbuilding_data.history
                    }
                },
                user_id=work.user_id
            )
            db.add(worldbuilding)
        
        db.commit()
        db.refresh(worldbuilding)
        
        # 构建简化响应数据 - 直接使用保存的数据而不是依赖数据库读取
        response_data = SimplifiedWorldbuildingResponse(
            env=worldbuilding_data.env,
            soc=worldbuilding_data.soc,
            rules=worldbuilding_data.rules,
            history=worldbuilding_data.history
        )
        
        # 添加日志确认保存后的数据状态
        logger.info(f"保存后数据库状态 - worldbuilding_extra: {worldbuilding.worldbuilding_extra}")
        logger.info(f"响应数据: {response_data.model_dump()}")
        
        return SimplifiedWorldbuildingApiResponse(
            success=True,
            message="保存世界观设定成功",
            data=response_data
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"保存简化世界观设定失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"保存世界观设定失败: {str(e)}"
        )

@router.get("/{work_id}/worldbuilding-simple", response_model=SimplifiedWorldbuildingApiResponse)
def get_simplified_worldbuilding(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取简化世界观设定 - 只返回必要的4个字段
    
    返回格式：
    {
        "env": ["地理环境：这片大陆被称作"雾霭之境"..."],
        "soc": ["", ""],
        "rules": ["", ""],
        "history": ["", ""]
    }
    """
    try:
        logger.info(f"获取简化世界观设定，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 查找世界观记录
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        # 构建响应数据
        if worldbuilding and worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
            # 优先使用简化数据格式
            simplified_data = worldbuilding.worldbuilding_extra["simplified_data"]
            response_data = SimplifiedWorldbuildingResponse(
                env=simplified_data.get("env", []),
                soc=simplified_data.get("soc", []),
                rules=simplified_data.get("rules", []),
                history=simplified_data.get("history", [])
            )
        elif worldbuilding:
            # 兼容旧数据：从传统字段转换
            response_data = SimplifiedWorldbuildingResponse(
                env=[worldbuilding.environment_setting] if worldbuilding.environment_setting else [],
                soc=[worldbuilding.social_structure] if worldbuilding.social_structure else [],
                rules=[worldbuilding.rule_system] if worldbuilding.rule_system else [],
                history=[worldbuilding.historical_background] if worldbuilding.historical_background else []
            )
        else:
            # 没有数据时返回空数组
            response_data = SimplifiedWorldbuildingResponse(
                env=[],
                soc=[],
                rules=[],
                history=[]
            )
        
        return SimplifiedWorldbuildingApiResponse(
            success=True,
            message="获取世界观设定成功",
            data=response_data
        )
        
    except Exception as e:
        logger.error(f"获取简化世界观设定失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取世界观设定失败: {str(e)}"
        )