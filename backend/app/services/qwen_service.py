"""
Qwen 模型管理服务（使用 llama-cpp-python）

负责：
1. 自动下载和加载 Qwen GGUF 模型
2. 模型推理
3. 内存管理
"""

import os
from typing import Optional
from pathlib import Path
from llama_cpp import Llama
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class QwenModelService:
    """Qwen 模型管理服务（使用 llama-cpp-python）"""
    
    @staticmethod
    def _get_optimal_threads() -> int:
        """获取最优线程数（系统核心数 - 2，最小为 4）"""
        import os
        cpu_count = os.cpu_count() or 4
        # 保留 2-3 个核心给系统，最小使用 4 个线程
        optimal_threads = max(4, cpu_count - 2)
        return optimal_threads
    
    def __init__(
        self,
        model_path: Optional[str] = None,
        n_ctx: int = 4096,
        n_threads: Optional[int] = None
    ):
        """
        初始化 Qwen 服务
        
        Args:
            model_path: 模型文件路径（GGUF 格式）
            n_ctx: 上下文长度
            n_threads: CPU 线程数（None 则自动根据系统核心数设置）
        """
        self.model_path = model_path or self._get_default_model_path()
        self.n_ctx = n_ctx
        self.n_threads = n_threads if n_threads is not None else self._get_optimal_threads()
        self.model = None
        
    def _get_default_model_path(self) -> str:
        """获取默认模型路径"""
        # 使用用户主目录下的 .novelai/models 目录
        models_dir = Path.home() / ".novelai" / "models"
        models_dir.mkdir(parents=True, exist_ok=True)
        
        # Qwen3-1.7B-Base GGUF 模型
        model_file = models_dir / "qwen3-1.7b-base-q4_k_m.gguf"
        
        return str(model_file)
    
    def _download_model(self):
        """自动下载模型"""
        try:
            from huggingface_hub import hf_hub_download
            
            logger.info("📥 模型文件不存在，开始自动下载...")
            logger.info("⏳ 这可能需要几分钟，请耐心等待...")
            
            repo_id = "mradermacher/Qwen3-1.7B-Base-GGUF"
            filename = "Qwen3-1.7B-Base.Q4_K_M.gguf"
            
            logger.info(f"📦 仓库: {repo_id}")
            logger.info(f"📄 文件: {filename}")
            logger.info(f"💾 大小: 约 1.2GB")
            
            # 下载到指定目录
            models_dir = Path(self.model_path).parent
            
            downloaded_path = hf_hub_download(
                repo_id=repo_id,
                filename=filename,
                local_dir=models_dir
            )
            
            # 重命名为我们期望的文件名
            expected_path = models_dir / "qwen3-1.7b-base-q4_k_m.gguf"
            if downloaded_path != str(expected_path):
                import shutil
                shutil.move(downloaded_path, expected_path)
                logger.info(f"✅ 模型已重命名为: {expected_path}")
            
            logger.info(f"✅ 模型下载完成: {expected_path}")
            return True
            
        except Exception as e:
            logger.error(f"❌ 模型下载失败: {e}")
            logger.info("💡 请手动下载模型:")
            logger.info("   1. 访问: https://huggingface.co/mradermacher/Qwen3-1.7B-Base-GGUF")
            logger.info(f"   2. 下载文件: Qwen3-1.7B-Base.Q4_K_M.gguf")
            logger.info(f"   3. 重命名为: qwen3-1.7b-base-q4_k_m.gguf")
            logger.info(f"   4. 保存到: {self.model_path}")
            return False
    
    async def initialize(self):
        """初始化模型"""
        try:
            # 检查模型文件是否存在，不存在则自动下载
            if not os.path.exists(self.model_path):
                logger.info(f"🔍 检测到模型文件不存在，开始下载...")
                
                # 尝试自动下载
                if not self._download_model():
                    raise FileNotFoundError(f"模型下载失败，请手动下载到: {self.model_path}")
            
            logger.info(f"🔄 加载 Qwen3-1.7B-Base 模型（{self.n_threads} 线程）...")
            
            # 抑制 llama.cpp 的详细输出
            import sys
            import io
            old_stderr = sys.stderr
            sys.stderr = io.StringIO()
            
            try:
                # 加载模型
                self.model = Llama(
                    model_path=self.model_path,
                    n_ctx=self.n_ctx,
                    n_threads=self.n_threads,
                    verbose=False
                )
            finally:
                # 恢复 stderr
                sys.stderr = old_stderr
            
            logger.info(f"✅ Qwen 模型加载完成")
            
        except Exception as e:
            logger.error(f"❌ 模型初始化失败: {e}")
            raise
    
    async def generate(
        self,
        prompt: str,
        temperature: float = 0.3,
        max_new_tokens: int = 2000,
        top_p: float = 0.9,
        stop: Optional[list] = None
    ) -> str:
        """
        生成文本
        
        Args:
            prompt: 输入提示词
            temperature: 温度参数
            max_new_tokens: 最大生成长度
            top_p: nucleus sampling 参数
            stop: 停止词列表
            
        Returns:
            生成的文本
        """
        try:
            if self.model is None:
                await self.initialize()
            
            logger.debug(f"🤖 开始生成，提示词长度: {len(prompt)} 字符")
            
            # 重置模型状态，确保每次调用都是独立的
            self.model.reset()
            logger.debug("   🔄 已重置模型状态")
            
            # 默认停止词，防止重复输出
            default_stops = [
                "```\n\n",  # Markdown 代码块结束后的空行
                "\n\n\n",  # 三个连续换行
                "这个 JSON",  # 模型开始重复解释
                "以下是",    # 模型开始重复输出
            ]
            
            if stop:
                stop_sequences = list(set(default_stops + stop))
            else:
                stop_sequences = default_stops
            
            # 使用 llama-cpp-python 生成
            response = self.model(
                prompt,
                max_tokens=max_new_tokens,
                temperature=temperature,
                top_p=top_p,
                stop=stop_sequences,
                echo=False,
                repeat_penalty=1.1  # 添加重复惩罚
            )
            
            # 提取生成的文本
            generated_text = response['choices'][0]['text'].strip()
            
            logger.debug(f"✅ 生成完成，响应长度: {len(generated_text)} 字符")
            
            return generated_text
            
        except Exception as e:
            logger.error(f"❌ 文本生成失败: {e}")
            return ""
    
    def unload(self):
        """卸载模型，释放内存"""
        if self.model is not None:
            del self.model
            self.model = None
            logger.info("✅ 模型已卸载")


# 全局单例
_qwen_service: Optional[QwenModelService] = None


async def get_qwen_service() -> QwenModelService:
    """获取 Qwen 服务单例"""
    global _qwen_service
    
    if _qwen_service is None:
        _qwen_service = QwenModelService()
        await _qwen_service.initialize()
    
    return _qwen_service


def cleanup_qwen_service():
    """清理 Qwen 服务"""
    global _qwen_service
    
    if _qwen_service is not None:
        _qwen_service.unload()
        _qwen_service = None
        logger.info("✅ Qwen 服务已清理")
