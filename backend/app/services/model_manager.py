"""BGE-M3 模型下载和管理服务

负责检查、下载和管理BGE-M3 ONNX模型
"""

import os
import aiohttp
import asyncio
from pathlib import Path
from typing import Optional, Callable, Dict, Any
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ModelManager:
    """BGE-M3模型下载和管理"""
    
    def __init__(self):
        self.model_dir = Path("./models/bge-m3-onnx")
        
        # 使用HuggingFace镜像（中国用户加速）
        # 注意：这里使用Xenova的预转换ONNX模型
        self.model_repo = "Xenova/bge-m3"
        self.hf_mirror = os.getenv("HF_MIRROR", "https://hf-mirror.com")
        self.base_url = f"{self.hf_mirror}/{self.model_repo}/resolve/main/"
        
        # 必需的模型文件
        self.required_files = [
            "onnx/model.onnx",
            "onnx/model_quantized.onnx",  # 量化版本（可选）
            "tokenizer.json",
            "tokenizer_config.json",
            "special_tokens_map.json",
            "config.json"
        ]
    
    def is_model_ready(self) -> bool:
        """检查模型是否已下载并就绪"""
        if not self.model_dir.exists():
            logger.debug(f"模型目录不存在: {self.model_dir}")
            return False
        
        # 检查核心文件
        core_files = ["onnx/model.onnx", "tokenizer.json", "config.json"]
        for file in core_files:
            file_path = self.model_dir / file
            if not file_path.exists():
                logger.debug(f"缺少文件: {file}")
                return False
        
        logger.info("✅ BGE-M3模型已就绪")
        return True
    
    def get_model_info(self) -> Dict[str, Any]:
        """获取模型信息"""
        is_ready = self.is_model_ready()
        
        info = {
            "ready": is_ready,
            "model_path": str(self.model_dir),
            "model_repo": self.model_repo,
            "mirror": self.hf_mirror
        }
        
        if is_ready:
            # 计算模型大小
            total_size = 0
            for file in self.model_dir.rglob("*"):
                if file.is_file():
                    total_size += file.stat().st_size
            info["size_mb"] = round(total_size / 1024 / 1024, 2)
        
        return info
    
    async def download_model(
        self,
        progress_callback: Optional[Callable[[str, int, int], None]] = None
    ):
        """
        下载BGE-M3 ONNX模型
        
        Args:
            progress_callback: 进度回调函数 (file_name, downloaded_bytes, total_bytes)
        
        Raises:
            Exception: 下载失败时抛出异常
        """
        logger.info(f"开始下载BGE-M3模型从: {self.model_repo}")
        
        # 创建模型目录
        self.model_dir.mkdir(parents=True, exist_ok=True)
        (self.model_dir / "onnx").mkdir(exist_ok=True)
        
        async with aiohttp.ClientSession() as session:
            for file_name in self.required_files:
                url = f"{self.base_url}{file_name}"
                file_path = self.model_dir / file_name
                
                # 确保子目录存在
                file_path.parent.mkdir(parents=True, exist_ok=True)
                
                logger.info(f"下载文件: {file_name}")
                
                try:
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=3600)) as response:
                        if response.status != 200:
                            # 量化模型是可选的，跳过
                            if "quantized" in file_name:
                                logger.warning(f"跳过可选文件: {file_name}")
                                continue
                            raise Exception(f"下载失败 {file_name}: HTTP {response.status}")
                        
                        total_size = int(response.headers.get('content-length', 0))
                        downloaded = 0
                        
                        with open(file_path, 'wb') as f:
                            async for chunk in response.content.iter_chunked(8192):
                                f.write(chunk)
                                downloaded += len(chunk)
                                
                                if progress_callback:
                                    try:
                                        progress_callback(file_name, downloaded, total_size)
                                    except Exception as e:
                                        logger.warning(f"进度回调错误: {e}")
                        
                        logger.info(f"✅ 完成: {file_name} ({downloaded / 1024 / 1024:.2f} MB)")
                
                except asyncio.TimeoutError:
                    raise Exception(f"下载超时: {file_name}")
                except Exception as e:
                    # 清理部分下载的文件
                    if file_path.exists():
                        file_path.unlink()
                    
                    if "quantized" not in file_name:
                        raise Exception(f"下载失败 {file_name}: {str(e)}")
        
        logger.info("✅ BGE-M3模型下载完成")
        
        # 验证模型完整性
        if not self.is_model_ready():
            raise Exception("模型下载完成但验证失败，请重试")
    
    def delete_model(self):
        """删除已下载的模型"""
        if self.model_dir.exists():
            import shutil
            shutil.rmtree(self.model_dir)
            logger.info("✅ 模型已删除")


# 全局单例
_model_manager = None

def get_model_manager() -> ModelManager:
    """获取ModelManager单例"""
    global _model_manager
    if _model_manager is None:
        _model_manager = ModelManager()
    return _model_manager
