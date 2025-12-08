#!/usr/bin/env python3
"""
下载 Qwen2.5-1.5B-Instruct GGUF 模型

自动从 HuggingFace 下载量化模型到本地
"""

import os
import sys
from pathlib import Path
from huggingface_hub import hf_hub_download

def download_qwen_model():
    """下载 Qwen GGUF 模型"""
    
    # 模型保存目录
    models_dir = Path.home() / ".novelai" / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    
    print("=" * 80)
    print("下载 Qwen3-1.7B-Base GGUF 模型")
    print("=" * 80)
    print()
    
    # 模型信息
    repo_id = "mradermacher/Qwen3-1.7B-Base-GGUF"
    filename = "Qwen3-1.7B-Base.Q4_K_M.gguf"
    
    print(f"📦 仓库: {repo_id}")
    print(f"📄 文件: {filename}")
    print(f"📂 保存到: {models_dir}")
    print(f"💾 大小: 约 1.2GB")
    print()
    
    try:
        print("🔄 开始下载...")
        print("⏳ 这可能需要几分钟，请耐心等待...")
        print()
        
        # 下载模型
        model_path = hf_hub_download(
            repo_id=repo_id,
            filename=filename,
            local_dir=models_dir
        )
        
        # 重命名为统一的文件名
        final_path = models_dir / "qwen3-1.7b-base-q4_k_m.gguf"
        if model_path != str(final_path):
            import shutil
            shutil.move(model_path, final_path)
            model_path = str(final_path)
        
        print()
        print("=" * 80)
        print("✅ 下载完成！")
        print(f"📂 模型位置: {model_path}")
        print()
        print("💡 现在可以运行测试脚本:")
        print("   uv run python test_three_stage_extraction.py")
        print("=" * 80)
        
    except Exception as e:
        print()
        print("=" * 80)
        print(f"❌ 下载失败: {e}")
        print()
        print("💡 手动下载步骤:")
        print(f"1. 访问: https://huggingface.co/{repo_id}")
        print(f"2. 下载文件: {filename}")
        print(f"3. 保存到: {models_dir}/{filename}")
        print("=" * 80)
        sys.exit(1)

if __name__ == "__main__":
    download_qwen_model()
