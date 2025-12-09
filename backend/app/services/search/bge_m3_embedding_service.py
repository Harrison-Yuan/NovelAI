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
            if not os.path.exists(self.model_path):
                logger.warning(f"模型路径不存在: {self.model_path}")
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
            logger.info(f"💡 INT8量化优势: 模型大小 570MB (vs 2.27GB FP32)，推理速度提升2-4倍")
            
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
            logger.info("💡 INT8量化版本: 模型大小 570MB (vs 2.27GB FP32)")
            logger.info("💡 性能优势: 推理速度提升2-4倍，精度损失<1%")
            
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
            logger.error(f"❌ 下载INT8量化ONNX模型失败: {e}")
            logger.error(f"💡 提示: 如果网络问题，可以手动下载 AlpEge/bge-m3-onnx-int8 到 {self.model_path}")
            raise
    
    def _mean_pooling(self, model_output, attention_mask):
        """平均池化"""
        import torch
        
        # 兼容不同的输出格式
        if hasattr(model_output, 'last_hidden_state'):
            # 标准 transformers 输出
            token_embeddings = model_output.last_hidden_state
        elif isinstance(model_output, dict) and 'last_hidden_state' in model_output:
            # 字典格式输出
            token_embeddings = model_output['last_hidden_state']
        elif isinstance(model_output, (tuple, list)):
            # 元组/列表格式输出
            token_embeddings = model_output[0]
        else:
            raise ValueError(f"不支持的模型输出格式: {type(model_output)}")
        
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
            
            # Tokenize
            inputs = self.tokenizer(
                text,
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="pt"
            )
            
            # ONNX推理
            outputs = self.model(**inputs)
            
            # 平均池化
            embeddings = self._mean_pooling(outputs, inputs['attention_mask'])
            
            # 归一化
            import torch
            embeddings = torch.nn.functional.normalize(embeddings, p=2, dim=1)
            
            # 转换为列表
            embedding_list = embeddings[0].tolist()
            
            logger.debug(f"生成向量成功，维度: {len(embedding_list)}")
            return embedding_list
            
        except Exception as e:
            logger.error(f"生成向量失败: {e}")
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
            outputs = self.model(**inputs)
            
            # 平均池化
            embeddings = self._mean_pooling(outputs, inputs['attention_mask'])
            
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
