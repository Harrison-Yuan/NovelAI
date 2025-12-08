# 三阶段章节提取 - 快速开始

## 安装

```bash
# 1. 安装依赖
pip install llama-cpp-python huggingface-hub

# 2. 运行测试（首次运行会自动下载模型，约 1.2GB）
python test_three_stage_extraction.py
```

> **注意**：首次运行时会自动从 HuggingFace 下载 Qwen3-1.7B-Base 模型，请确保网络连接正常。

## 优势

- ✅ **内存友好**：量化模型仅需 1-2GB 内存
- ✅ **速度快**：CPU 推理速度比 transformers 快 2-3 倍
- ✅ **轻量级**：不需要 PyTorch，依赖小
- ✅ **适合桌面**：普通笔记本也能流畅运行

## 架构

```
章节文本
  ↓
第一阶段：场景拆分 (Qwen GGUF)
  ↓
第二阶段：实体提取 (Qwen GGUF)
  ↓
第三阶段：关系提取 (DeepSeek API)
  ↓
Kuzu 图数据库
```

## 模型信息

- **名称**：Qwen3-1.7B-Base
- **格式**：GGUF (q4_k_m 量化)
- **大小**：约 1.2GB
- **位置**：`~/.novelai/models/qwen3-1.7b-base-q4_k_m.gguf`
- **下载**：https://huggingface.co/Qwen/Qwen3-1.7B-Base-GGUF
