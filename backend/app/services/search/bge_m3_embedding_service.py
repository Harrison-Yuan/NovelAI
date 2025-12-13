"""BGE-M3 本地向量模型服务 (ONNX版本)

使用 BAAI/bge-m3 模型的ONNX版本进行本地向量生成
优势：推理速度快、内存占用低、模型体积小
维度: 1024
"""

import os
from typing import List, Optional
import numpy as np
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class BGEM3EmbeddingService:
    """BGE-M3 ONNX 向量生成服务"""
    
    def __init__(self, model_path: str = None):
        """
        初始化BGE-M3服务
        
        Args:
            model_path: 模型路径，默认为 ./models/bge-m3-onnx
        """
        self.model_path = model_path or os.path.join(os.getcwd(), "models", "bge-m3-onnx")
        self.dimension = 1024  # BGE-M3 向量维度
        self.max_length = 8192  # BGE-M3 支持的最大长度
        
        # 延迟加载
        self.model = None
        self.tokenizer = None
        self._model_loaded = False
    
    def _load_model(self):
        """延迟加载模型和tokenizer"""
        if self._model_loaded:
            return
        
        try:
            from optimum.onnxruntime import ORTModelForFeatureExtraction
            from transformers import AutoTokenizer
            
            logger.info(f"加载BGE-M3 ONNX模型 (INT8量化): {self.model_path}")
            
            # 检查模型是否存在
            onnx_file = os.path.join(self.model_path, "model_quantized.onnx")
            if not os.path.exists(self.model_path) or not os.path.exists(onnx_file):
                logger.warning(f"模型文件不完整或不存在: {self.model_path}")
                logger.info("尝试从HuggingFace下载INT8量化ONNX模型...")
                self._download_and_convert_model()
            
            # 加载INT8量化的ONNX模型
            # AlpEge/bge-m3-onnx-int8 仓库包含 model_quantized.onnx 文件
            self.model = ORTModelForFeatureExtraction.from_pretrained(
                self.model_path,
                file_name="model_quantized.onnx",  # 使用INT8量化版本
                provider="CPUExecutionProvider"  # 使用CPU推理
            )
            
            # 加载tokenizer
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_path)
            
            self._model_loaded = True
            logger.info(f"✅ BGE-M3 INT8量化模型加载成功，维度: {self.dimension}")
            
        except Exception as e:
            logger.error(f"❌ 加载BGE-M3 INT8模型失败: {e}")
            raise
    
    def _download_and_convert_model(self):
        """下载INT8量化的ONNX模型"""
        try:
            from optimum.onnxruntime import ORTModelForFeatureExtraction
            from transformers import AutoTokenizer
            
            # 使用 AlpEge 的 INT8 量化 ONNX 版本
            onnx_model_id = "AlpEge/bge-m3-onnx-int8"
            logger.info(f"📦 从HuggingFace下载INT8量化ONNX模型: {onnx_model_id}")
            
            # 创建目标目录
            os.makedirs(self.model_path, exist_ok=True)
            
            # 下载INT8量化的ONNX模型
            ort_model = ORTModelForFeatureExtraction.from_pretrained(
                onnx_model_id,
                export=False,  # 已经是ONNX格式，不需要转换
                provider="CPUExecutionProvider"
            )
            
            tokenizer = AutoTokenizer.from_pretrained(onnx_model_id)
            
            # 保存到本地路径
            ort_model.save_pretrained(self.model_path)
            tokenizer.save_pretrained(self.model_path)
            
            logger.info(f"✅ INT8量化ONNX模型已保存到: {self.model_path}")
            logger.info(f"📁 模型文件: model_quantized.onnx (570MB INT8)")
            
        except Exception as e:
            logger.error(f"💡 提示: 如果网络问题，可以手动下载 AlpEge/bge-m3-onnx-int8 到 {self.model_path}")
            raise
    
    def _mean_pooling(self, model_output, attention_mask):
        """平均池化 - 兼容多种模型输出格式"""
        import torch
        
        token_embeddings = None
        
        # 1. 标准 transformers 输出（BaseModelOutput）
        if hasattr(model_output, 'last_hidden_state'):
            token_embeddings = model_output.last_hidden_state
        
        # 2. 字典格式输出（ONNX 常见格式）
        elif isinstance(model_output, dict):
            # 尝试多个可能的键名
            for key in ['last_hidden_state', 'hidden_states', 'logits']:
                if key in model_output:
                    token_embeddings = model_output[key]
                    break
            
            # 如果还没找到，尝试第一个 3D tensor
            if token_embeddings is None and len(model_output) > 0:
                for value in model_output.values():
                    if isinstance(value, torch.Tensor) and len(value.shape) == 3:
                        token_embeddings = value
                        break
        
        # 3. 元组/列表格式输出（ONNX 常见格式）
        elif isinstance(model_output, (tuple, list)) and len(model_output) > 0:
            token_embeddings = model_output[0]
        
        # 4. 直接是 Tensor
        elif isinstance(model_output, torch.Tensor):
            token_embeddings = model_output
        
        # 验证结果
        if token_embeddings is None:
            raise ValueError(
                f"无法从模型输出中提取 token embeddings。"
                f"输出类型: {type(model_output)}, "
                f"输出键: {list(model_output.keys()) if isinstance(model_output, dict) else 'N/A'}"
            )
        
        # 确保是 3D tensor [batch_size, seq_len, hidden_size]
        if not isinstance(token_embeddings, torch.Tensor) or len(token_embeddings.shape) != 3:
            raise ValueError(
                f"Token embeddings 应该是 3D tensor，但得到: "
                f"type={type(token_embeddings)}, shape={getattr(token_embeddings, 'shape', 'N/A')}"
            )
        
        # 平均池化
        input_mask_expanded = attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
        return (token_embeddings * input_mask_expanded).sum(1) / input_mask_expanded.sum(1).clamp(min=1e-9)
    
    async def get_embedding(self, text: str, content_type: str = "general") -> Optional[List[float]]:
        """
        获取文本向量
        
        Args:
            text: 输入文本
            content_type: 内容类型（保留参数，兼容OpenAI接口）
            
        Returns:
            1024维向量，失败返回None
        """
        if not text or not text.strip():
            logger.warning("输入文本为空")
            return None
        
        try:
            # 确保模型已加载
            if not self._model_loaded:
                self._load_model()
            
            # 文本长度检查（避免过长文本卡死）
            if len(text) > 10000:  # 约 2500 tokens
                logger.warning(f"文本过长 ({len(text)} 字符)，截断到 10000 字符")
                text = text[:10000]
            
            # Tokenize
            inputs = self.tokenizer(
                text,
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="pt"
            )
            
            # ONNX 推理（添加超时保护）
            import torch
            import signal
            
            def timeout_handler(signum, frame):
                raise TimeoutError("ONNX 推理超时")
            
            # 设置 30 秒超时（仅 Unix 系统）
            import platform
            if platform.system() != 'Windows':
                old_handler = signal.signal(signal.SIGALRM, timeout_handler)
                signal.alarm(30)
            
            try:
                # ONNX 推理 - 直接使用底层 ONNX Runtime 会话，绕过 optimum 的 forward 检查
                # optimum 可能会因为找不到 last_hidden_state 而报错
                ort_session = self.model.model
                
                # 准备输入 (转为 numpy)
                ort_inputs = {k: v.cpu().numpy() for k, v in inputs.items()}
                
                # 推理
                ort_outputs = ort_session.run(None, ort_inputs)
                
                # 获取输出 (假定第一个输出是 token embeddings)
                token_embeddings = torch.from_numpy(ort_outputs[0])
                
            finally:
                # 取消超时
                if platform.system() != 'Windows':
                    signal.alarm(0)
                    signal.signal(signal.SIGALRM, old_handler)
            
            # 平均池化 (直接传入 tensor)
            embeddings = self._mean_pooling(token_embeddings, inputs['attention_mask'])
            
            # 归一化
            embeddings = torch.nn.functional.normalize(embeddings, p=2, dim=1)
            
            # 转换为列表
            embedding_list = embeddings[0].tolist()
            
            logger.debug(f"生成向量成功，维度: {len(embedding_list)}")
            return embedding_list
            
        except TimeoutError as e:
            logger.error(f"ONNX 推理超时: {e}")
            return None
        except Exception as e:
            logger.error(f"生成向量失败: {type(e).__name__}: {e}")
            import traceback
            logger.debug(f"详细错误: {traceback.format_exc()}")
            return None
    
    async def get_embeddings_batch(
        self,
        texts: List[str],
        content_type: str = "general"
    ) -> Optional[List[List[float]]]:
        """
        批量获取文本向量
        
        Args:
            texts: 文本列表
            content_type: 内容类型（保留参数，兼容OpenAI接口）
            
        Returns:
            向量列表，失败返回None
        """
        if not texts:
            return None
        
        try:
            # 确保模型已加载
            if not self._model_loaded:
                self._load_model()
            
            # 批量tokenize
            inputs = self.tokenizer(
                texts,
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="pt"
            )
            
            # 批量ONNX推理
            ort_session = self.model.model
            ort_inputs = {k: v.cpu().numpy() for k, v in inputs.items()}
            ort_outputs = ort_session.run(None, ort_inputs)
            
            # 转为 tensor
            import torch
            token_embeddings = torch.from_numpy(ort_outputs[0])
            
            # 平均池化
            embeddings = self._mean_pooling(token_embeddings, inputs['attention_mask'])
            
            # 归一化
            import torch
            embeddings = torch.nn.functional.normalize(embeddings, p=2, dim=1)
            
            # 转换为列表
            embeddings_list = [emb.tolist() for emb in embeddings]
            
            logger.info(f"批量生成 {len(embeddings_list)} 个向量")
            return embeddings_list
            
        except Exception as e:
            logger.error(f"批量生成向量失败: {e}")
            return None


# 全局单例
_bge_m3_service = None

def get_bge_m3_embedding_service() -> BGEM3EmbeddingService:
    """获取BGE-M3 ONNX服务单例"""
    global _bge_m3_service
    if _bge_m3_service is None:
        _bge_m3_service = BGEM3EmbeddingService()
    return _bge_m3_service
