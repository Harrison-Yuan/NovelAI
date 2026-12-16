#!/usr/bin/env bash
# ============================================================
# NovelAI 微信授权登录核心能力 - 服务器一键部署脚本
# 部署 backend（认证/微信扫码登录/设备授权）+ PostgreSQL
#
# 用法：
#   ./deploy-auth.sh           部署（构建并启动，缺配置自动生成）
#   ./deploy-auth.sh restart   重建并重启
#   ./deploy-auth.sh down      停止并移除容器
#   ./deploy-auth.sh status    查看运行状态
#   ./deploy-auth.sh logs      跟踪后端日志
# ============================================================
set -euo pipefail

# 异常退出时输出退出码和位置，便于定位
trap 'rc=$?; if [[ $rc -ne 0 ]]; then printf "\033[31m❌ 脚本异常退出（退出码 %s），最近执行行: %s\033[0m\n" "$rc" "$LINENO" >&2; fi' EXIT

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

ENV_FILE=".env.auth"
COMPOSE_FILE="docker-compose.auth.yml"
BACKEND_PORT="$(grep -E '^BACKEND_PORT=' .env.auth.example 2>/dev/null | cut -d'=' -f2 || echo 18888)"

# macOS/Linux sed 原地编辑兼容
if [[ "$(uname)" == "Darwin" ]]; then
  SED_EDIT=(-i '')
else
  SED_EDIT=(-i)
fi

print_ok()  { printf '\033[32m✅ %s\033[0m\n' "$1"; }
print_warn(){ printf '\033[33m⚠️  %s\033[0m\n' "$1"; }
print_err(){ printf '\033[31m❌ %s\033[0m\n' "$1"; }
print_step(){ printf '\n\033[36m==> %s\033[0m\n' "$1"; }

# 读取 .env.auth 中的键值（不存在返回空；pipefail 下保证返回 0，避免 set -e 误杀）
get_kv() {
  local key="$1" value=""
  [[ -f "$ENV_FILE" ]] || { echo ""; return 0; }
  value="$(grep -E "^${key}=" "$ENV_FILE" 2>/dev/null | head -1 | cut -d'=' -f2- || true)"
  echo "$value"
}

# 写入/更新 .env.auth 中的键值
set_kv() {
  local key="$1" value="$2"
  if grep -qE "^${key}=" "$ENV_FILE"; then
    sed "${SED_EDIT[@]}" -E "s|^${key}=.*|${key}=${value}|" "$ENV_FILE"
  else
    printf '%s=%s\n' "$key" "$value" >> "$ENV_FILE"
  fi
}

# 检查环境
check_env() {
  command -v docker >/dev/null 2>&1 || { print_err "未安装 Docker，请先安装：https://docs.docker.com/engine/install/"; exit 1; }
  docker compose version >/dev/null 2>&1 || { print_err "Docker Compose v2 不可用，请升级 Docker"; exit 1; }
  print_ok "Docker: $(docker --version 2>/dev/null)"
  print_ok "Compose: $(docker compose version 2>/dev/null | head -1)"
}

# 初始化并补全配置
init_config() {
  [[ -f "$ENV_FILE" ]] || { cp .env.auth.example "$ENV_FILE"; chmod 600 "$ENV_FILE"; print_ok "已从模板创建 $ENV_FILE"; }

  # 1. JWT 密钥：缺失/占位时自动生成
  local secret_key
  secret_key="$(get_kv AINOVEL_SECRET_KEY)"
  if [[ -z "$secret_key" || "$secret_key" == *"请设置"* ]]; then
    local gen
    gen="$(openssl rand -hex 32)"
    set_kv AINOVEL_SECRET_KEY "$gen"
    print_ok "AINOVEL_SECRET_KEY 已自动生成"
  fi

  # 2. PostgreSQL 密码：缺失/占位时自动生成
  local pg_password
  pg_password="$(get_kv POSTGRES_PASSWORD)"
  if [[ -z "$pg_password" || "$pg_password" == *"请设置"* ]]; then
    local gen
    gen="$(openssl rand -hex 16)"
    set_kv POSTGRES_PASSWORD "$gen"
    print_ok "POSTGRES_PASSWORD 已自动生成"
  fi

  # 3. 微信 AppID 校验
  local app_id
  app_id="$(get_kv AINOVEL_WECHAT_APP_ID)"
  if [[ -z "$app_id" || "$app_id" == *"your_wechat"* || "$app_id" == *"请填写"* ]]; then
    print_err "AINOVEL_WECHAT_APP_ID 未配置，请在 $ENV_FILE 中填写微信开放平台网站应用 AppID"
    exit 1
  fi

  # 4. 微信 AppSecret：缺失/占位时交互输入（无法自动生成）
  local app_secret
  app_secret="${AINOVEL_WECHAT_APP_SECRET:-$(get_kv AINOVEL_WECHAT_APP_SECRET)}"
  if [[ -z "$app_secret" || "$app_secret" == *"请填写"* ]]; then
    if [[ ! -t 0 ]]; then
      print_err "AINOVEL_WECHAT_APP_SECRET 未配置。请编辑 $ENV_FILE 填写，或用环境变量 AINOVEL_WECHAT_APP_SECRET=xxx 传入后重试"
      exit 1
    fi
    echo "需要微信开放平台 AppSecret（管理中心 → 网站应用）："
    if ! read -r -s -t 60 -p "  请输入（60 秒超时）: " app_secret; then
      echo
      print_err "输入超时。请编辑 $ENV_FILE 填写 AINOVEL_WECHAT_APP_SECRET，或用环境变量传入后重试"
      exit 1
    fi
    echo
    if [[ -z "$app_secret" ]]; then
      print_err "未输入 AppSecret，无法部署"
      exit 1
    fi
    set_kv AINOVEL_WECHAT_APP_SECRET "$app_secret"
    print_ok "AINOVEL_WECHAT_APP_SECRET 已配置"
  fi

  # 5. 阿里云镜像仓库密码：缺失/占位时交互输入（用于自动登录拉取后端镜像）
  local aliyun_password
  aliyun_password="${ALIYUN_PASSWORD:-$(get_kv ALIYUN_PASSWORD)}"
  if [[ -z "$aliyun_password" || "$aliyun_password" == *"请填写"* ]]; then
    if [[ ! -t 0 ]]; then
      print_err "ALIYUN_PASSWORD 未配置。请编辑 $ENV_FILE 填写，或用环境变量 ALIYUN_PASSWORD=xxx 传入后重试"
      exit 1
    fi
    echo "需要阿里云容器镜像服务密码（自动登录拉取后端镜像）："
    if ! read -r -s -t 60 -p "  请输入（60 秒超时）: " aliyun_password; then
      echo
      print_err "输入超时。请编辑 $ENV_FILE 填写 ALIYUN_PASSWORD，或用环境变量传入后重试"
      exit 1
    fi
    echo
    if [[ -z "$aliyun_password" ]]; then
      print_err "未输入密码，无法登录镜像仓库"
      exit 1
    fi
    set_kv ALIYUN_PASSWORD "$aliyun_password"
    print_ok "ALIYUN_PASSWORD 已配置"
  fi
}

# 登录阿里云镜像仓库（自动，凭据读取自 .env.auth）
docker_login_aliyun() {
  local aliyun_user aliyun_password
  aliyun_user="$(get_kv ALIYUN_USERNAME)"
  aliyun_password="$(get_kv ALIYUN_PASSWORD)"
  if [[ -z "$aliyun_user" || "$aliyun_user" == *"请填写"* ]]; then
    print_warn "未配置 ALIYUN_USERNAME，跳过镜像仓库登录（拉取私有镜像会失败）"
    return 0
  fi
  if [[ -z "$aliyun_password" || "$aliyun_password" == *"请填写"* ]]; then
    print_warn "未配置 ALIYUN_PASSWORD，跳过镜像仓库登录（拉取私有镜像会失败）"
    return 0
  fi
  echo "$aliyun_password" | sudo docker login \
    --username "$aliyun_user" \
    --password-stdin registry.cn-hangzhou.aliyuncs.com >/dev/null 2>&1 \
    && print_ok "阿里云镜像仓库登录成功" \
    || print_warn "镜像仓库登录失败（sudo 需要密码时请先配置免密，或手动 docker login）"
}

# 获取 compose 服务状态（healthy/starting/unhealthy/exited/running...）
compose_status() {
  local out
  out="$(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" ps --format json "$1" 2>/dev/null)"
  [[ -z "$out" ]] && { echo "?"; return 0; }
  if echo "$out" | grep -q '"Health": *"healthy"'; then echo "healthy"; return 0; fi
  if echo "$out" | grep -q '"Health": *"starting"'; then echo "starting"; return 0; fi
  if echo "$out" | grep -q '"Health": *"unhealthy"'; then echo "unhealthy"; return 0; fi
  echo "$out" | grep -o '"State": *"[^"]*"' | head -1 | cut -d'"' -f4
}

# 等待服务就绪（分服务显示进度，每 5 秒刷新，异常立即提示日志）
wait_healthy() {
  print_step "等待服务就绪（最长 180 秒，每 5 秒刷新进度）..."
  local waited=0
  local last_log_print=0
  while [[ $waited -lt 180 ]]; do
    # 后端已就绪则完成
    local health
    health="$(curl -fsS -m 3 "http://127.0.0.1:${BACKEND_PORT}/health" 2>/dev/null || true)"
    if [[ "$health" == *'"status":"ok"'* || "$health" == *'"status": "ok"'* ]]; then
      echo
      print_ok "后端服务已就绪: http://127.0.0.1:${BACKEND_PORT}/health"
      return 0
    fi

    local pg_status be_status
    pg_status="$(compose_status postgres)"
    be_status="$(compose_status backend)"
    printf "  [%3ss] postgres: %-10s | backend: %-10s\r" "$waited" "$pg_status" "$be_status"

    # backend 异常时立即打印日志定位
    if [[ "$be_status" == "exited" || "$be_status" == "restarting" || "$be_status" == "unhealthy" ]]; then
      echo
      print_err "backend 容器异常（${be_status}），最近日志："
      docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" logs --tail=30 backend 2>/dev/null | tail -30
      return 1
    fi

    # postgres 异常时立即提示
    if [[ "$pg_status" == "exited" || "$pg_status" == "restarting" || "$pg_status" == "unhealthy" ]]; then
      echo
      print_err "postgres 容器异常（${pg_status}），最近日志："
      docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" logs --tail=20 postgres 2>/dev/null | tail -20
      return 1
    fi

    # 每 20 秒顺带打印 backend 日志尾部，观察启动进度
    if (( waited - last_log_print >= 20 )); then
      last_log_print=$waited
      echo
      print_warn "backend 启动中，最近日志："
      docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" logs --tail=5 backend 2>/dev/null | tail -6
    fi

    sleep 5
    waited=$((waited + 5))
  done
  echo
  print_err "等待超时（180 秒）。容器状态："
  docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" ps
  print_err "后端日志尾部："
  docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" logs --tail=30 backend 2>/dev/null | tail -30
  return 1
}

# 检测 Docker Hub 可达性；不可达（中国大陆服务器常见）时自动配置国内镜像加速器
ensure_docker_mirror() {
  if curl -sI -m 5 https://registry-1.docker.io/v2/ >/dev/null 2>&1; then
    return 0  # Docker Hub 可达，无需处理
  fi
  print_warn "Docker Hub 不可达，自动配置国内镜像加速器"
  local daemon_file="/etc/docker/daemon.json"
  local mirror="${DOCKER_MIRROR:-https://docker.m.daocloud.io}"

  if [[ -f "$daemon_file" ]] && grep -q 'registry-mirrors' "$daemon_file" 2>/dev/null; then
    print_warn "daemon.json 已配置 registry-mirrors，跳过（若仍拉取失败请检查加速器地址）"
    return 0
  fi

  mkdir -p /etc/docker
  [[ -f "$daemon_file" ]] && cp "$daemon_file" "${daemon_file}.bak" 2>/dev/null || true

  if command -v python3 >/dev/null 2>&1; then
    python3 - "$mirror" "$daemon_file" <<'PY'
import json, sys
mirror, path = sys.argv[1], sys.argv[2]
try:
    with open(path) as f:
        cfg = json.load(f)
except (FileNotFoundError, json.JSONDecodeError):
    cfg = {}
mirrors = cfg.setdefault("registry-mirrors", [])
if mirror not in mirrors:
    mirrors.append(mirror)
with open(path, "w") as f:
    json.dump(cfg, f, indent=2)
PY
  else
    printf '{\n  "registry-mirrors": ["%s"]\n}\n' "$mirror" > "$daemon_file"
  fi
  print_ok "已写入 ${daemon_file}（原配置备份为 .bak）"

  print_warn "重启 Docker 使配置生效..."
  systemctl restart docker 2>/dev/null || service docker restart 2>/dev/null || true
  sleep 3
}

# 部署（默认从镜像仓库拉取；BUILD=1 时本地构建）
do_deploy() {
  print_step "初始化配置"
  init_config

  print_step "登录阿里云镜像仓库"
  docker_login_aliyun

  print_step "检查 Docker 镜像源（Docker Hub 不可达时自动配置加速器）"
  ensure_docker_mirror

  if [[ "${BUILD:-0}" == "1" ]]; then
    print_step "本地构建并启动容器"
    docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d --build
  else
    print_step "拉取镜像更新（仅下载变化的层，无更新则跳过）"
    docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" pull
    print_step "启动容器"
    docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d
  fi

  wait_healthy

  print_step "验证微信扫码接口"
  local resp
  resp="$(curl -fsS -m 5 -X POST "http://127.0.0.1:${BACKEND_PORT}/api/auth/wechat/qrcode" -H 'Content-Type: application/json' 2>/dev/null || true)"
  if [[ "$resp" == *'"success":true'* && "$resp" == *"qr_code_url"* ]]; then
    print_ok "微信扫码接口正常，二维码 URL 已生成"
    echo "$resp" | python3 -c 'import sys,json; d=json.load(sys.stdin)["data"]; print("  二维码 URL:", d["qr_code_url"][:100] + "...")' 2>/dev/null || true
  else
    print_warn "微信扫码接口验证失败，请检查后端日志: $0 logs"
  fi

  # 验证 Caddy 域名反代（HTTPS 证书自动申请，首次可能需等待 1-2 分钟）
  local domain auth_domain
  auth_domain="$(get_kv AUTH_DOMAIN)"
  [[ -z "$auth_domain" ]] && auth_domain="auth.cosvast.com"
  print_step "验证域名反代 https://$auth_domain"

  # 诊断：域名解析到的 IP（若仍指向旧服务器，Let's Encrypt 验证会失败，证书永远申请不下来）
  local resolved_ip=""
  resolved_ip="$(python3 -c "import socket;print(socket.gethostbyname('$auth_domain'))" 2>/dev/null || true)"
  if [[ -n "$resolved_ip" ]]; then
    print_ok "域名解析: $auth_domain → $resolved_ip"
    print_warn "请确认该 IP 是当前服务器公网 IP（不是旧服务器），否则请先在域名 DNS 处修改 A 记录"
  else
    print_warn "无法解析 ${auth_domain}，请确认域名 DNS 已配置 A 记录指向当前服务器"
  fi

  local https_ok=""
  for i in $(seq 1 12); do
    if curl -fsS -m 5 "https://$auth_domain/health" 2>/dev/null | grep -q '"status":"ok"'; then
      https_ok=1
      print_ok "HTTPS 反代已生效: https://$auth_domain/health"
      break
    fi
    printf "  [%2ds] 等待 Caddy 申请证书并启动 HTTPS...\r" "$((i * 10))"
    sleep 10
  done
  echo
  if [[ -z "$https_ok" ]]; then
    print_err "HTTPS 反代未就绪（$auth_domain → ${resolved_ip:-未知}）。常见原因："
    print_err "  1) A 记录仍指向旧服务器，请先修改 DNS 指向本机"
    print_err "  2) 服务器 80/443 端口未对外开放（安全组/防火墙需放行）"
    print_err "  3) Caddy 证书申请失败，最近日志："
    docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" logs --tail=15 caddy 2>/dev/null | tail -15
  fi

  cat <<EOF

======================================================
部署完成！
- HTTPS 反代已自动配置: https://${auth_domain}（Caddy 自动申请/续期证书）
- 微信扫码接口: https://$auth_domain/api/auth/wechat/qrcode

还需一步外部配置（无法自动化）：
微信开放平台 → 网站应用 → 授权回调域名 填: $auth_domain
======================================================
EOF
}

# 子命令分发
case "${1:-deploy}" in
  deploy)
    check_env
    do_deploy
    ;;
  restart)
    check_env
    docker_login_aliyun
    if [[ "${BUILD:-0}" == "1" ]]; then
      docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d --build --force-recreate
    else
      docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" pull
      docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d --force-recreate
    fi
    wait_healthy
    print_ok "已重建并重启"
    ;;
  down)
    check_env
    docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" down
    print_ok "已停止（数据卷保留，重启不丢数据）"
    ;;
  status)
    check_env
    docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" ps
    ;;
  logs)
    check_env
    docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" logs -f --tail=50 backend
    ;;
  *)
    echo "用法: $0 [deploy|restart|down|status|logs]"
    exit 1
    ;;
esac
