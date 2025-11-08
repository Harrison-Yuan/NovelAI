#!/bin/sh

# MinIO 初始化脚本 - 创建必要的 buckets
# 此脚本在 MinIO 容器启动后自动执行

set -e

echo "等待 MinIO 服务启动..."
sleep 10

# 配置 mc (MinIO Client)
mc alias set myminio http://localhost:9000 ${MINIO_ROOT_USER} ${MINIO_ROOT_PASSWORD}

# 创建 buckets
echo "创建 ainovel-public bucket..."
mc mb myminio/ainovel-public --ignore-existing

echo "创建 ainovel-private bucket..."
mc mb myminio/ainovel-private --ignore-existing

# 设置 public bucket 为公开读取
echo "设置 ainovel-public bucket 策略为公开读取..."
mc anonymous set download myminio/ainovel-public

echo "MinIO buckets 初始化完成!"


