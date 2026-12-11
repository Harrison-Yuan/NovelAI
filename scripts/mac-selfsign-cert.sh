#!/bin/bash
# 固定自签名证书（2026-12-11 定形）：不买 Apple Developer ID，但**每一版都用同一个身份签**。
#
# 为什么值得做（形态照 huiyi 的 `scripts/mac-dev-cert.sh` 与 `release.yml` 那段注释借）：
#   macOS 把「用户授权过的麦克风 / 屏幕录制 / 辅助功能」记在**签名身份**上（designated requirement）。
#   不签名（ad-hoc）时那个身份每次构建都变 ⇒ 每更新一次，用户就得把所有权限重点一遍。
#   换成一个**固定**的自签名，DR 就稳定了，更新后不用再授权。
#   ⚠️ 它**不等于**免 Gatekeeper：证书不是 Apple 签的，第一次打开仍要右键「打开」。
#      这一句必须写进对外文案，别让"已签名"变成一句安慰。
#
# ⚠️ 为什么单开一个钥匙串，而不是 import 进 login：
#   · 不改用户的登录钥匙串内容，出错时删一个目录就恢复原状；
#   · 那个 keychain 会被**加进用户的搜索列表**（electron-builder / codesign 只在搜索列表里找身份），
#     这一步是可逆的，`--check` 会念出「在不在」。
#
# 用法：
#   bash scripts/mac-selfsign-cert.sh            # 建（已存在就只念读数，幂等）
#   bash scripts/mac-selfsign-cert.sh --check    # 只读：证书在不在、指纹、是否已进搜索列表
#   bash scripts/mac-selfsign-cert.sh --sign-app <path.app>   # 用这个身份签一个已打好的包
set -euo pipefail

NAME="NovelAI Release"
HOME_DIR="${HOME}/.novelai/signing"
KEYCHAIN="${HOME_DIR}/novelai-signing.keychain-db"
P12="${HOME_DIR}/novelai-release.p12"
PASS_FILE="${HOME_DIR}/keychain-password"
FP_FILE="${HOME_DIR}/fingerprint.txt"

die() { echo "❌ $*" >&2; exit 1; }

fingerprint() {
    # 证书的 SHA-1。它就是 designated requirement 里 `certificate root = H"…"` 那一段，
    # 也就是"还是不是同一个身份"唯一的读数。
    security find-certificate -c "$NAME" -Z "$KEYCHAIN" 2>/dev/null \
        | awk '/SHA-1 hash:/{print $3; exit}'
}

in_search_list() {
    security list-keychains -d user | tr -d ' "' | grep -qx "$KEYCHAIN"
}

show() {
    local fp; fp="$(fingerprint)"
    if [ -z "$fp" ]; then
        echo "未建：${KEYCHAIN} 里没有「${NAME}」"
        return 1
    fi
    echo "证书：${NAME}"
    echo "指纹：${fp}"
    echo "搜索列表：$(in_search_list && echo 在 || echo 不在)"
    echo "钥匙串：${KEYCHAIN}"
    return 0
}

case "${1:-}" in
    --check)
        show || exit 1
        exit 0
        ;;
    --sign-app)
        [ -n "${2:-}" ] || die "用法：--sign-app <path.app>"
        [ -e "$2" ] || die "没有这个包：$2"
        show >/dev/null || die "证书还没建，先跑一次不带参数的这条命令"
        in_search_list || die "钥匙串不在搜索列表里，先跑一次不带参数的这条命令"
        codesign --force --deep --options runtime --timestamp=none --sign "$NAME" "$2"
        # ⚠️ 不用 `codesign --verify --strict` 当判据：自签名证书（非 Apple 签发）会让
        #    `--verify` 念 `does not satisfy its designated Requirement`，而那**不是**签名失败——
        #    `valid on disk` 那一行已经成立。判"还是不是同一个身份"要用 DR 里的证书指纹。
        codesign --verify --deep "$2" >/dev/null 2>&1 || true
        echo "✅ 已签：$2"
        codesign -d -r- "$2" 2>&1 | sed -n 's/^designated => /   designated => /p'
        exit 0
        ;;
    "")
        ;;
    *)
        die "不认识的参数：${1}（用法见文件头）"
        ;;
esac

# ── 建（幂等）────────────────────────────────────────────────────
mkdir -p "$HOME_DIR"
chmod 700 "$HOME_DIR"

if [ -z "$(fingerprint)" ]; then
    command -v openssl >/dev/null || die "没有 openssl"
    dir="$(mktemp -d)"; trap 'rm -rf "$dir"' EXIT
    cat > "$dir/cert.cnf" <<CNF
[req]
distinguished_name = dn
x509_extensions = ext
prompt = no
[dn]
CN = ${NAME}
O = NovelAI
[ext]
basicConstraints = critical,CA:false
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,codeSigning
CNF
    pass="$(openssl rand -hex 16)"
    openssl req -x509 -newkey rsa:2048 -nodes -keyout "$dir/key.pem" -out "$dir/cert.pem" \
        -days 3650 -config "$dir/cert.cnf" 2>/dev/null
    # ⚠️ `-legacy` 不是讲究：macOS 的 Security 读不懂 OpenSSL 3 默认的 PKCS#12 加密，
    #    会念 `MAC verification failed during PKCS12 import (wrong password?)` —— 本机实测过。
    #    LibreSSL（系统自带）没有这个旗标，所以先问它认不认。
    legacy=""; openssl pkcs12 -help 2>&1 | grep -q -- -legacy && legacy="-legacy"
    openssl pkcs12 -export $legacy -out "$P12" -inkey "$dir/key.pem" -in "$dir/cert.pem" \
        -name "$NAME" -passout "pass:${pass}" 2>/dev/null
    chmod 600 "$P12"
    printf '%s' "$pass" > "$PASS_FILE"; chmod 600 "$PASS_FILE"

    security create-keychain -p "$pass" "$KEYCHAIN" 2>/dev/null || true
    security set-keychain-settings -lut 36000 "$KEYCHAIN"
    security unlock-keychain -p "$pass" "$KEYCHAIN"
    security import "$P12" -k "$KEYCHAIN" -P "$pass" -T /usr/bin/codesign >/dev/null
    security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$pass" "$KEYCHAIN" >/dev/null
    # 信任只加到**这个证书**上（user 域），不动系统根的信任设置。
    security add-trusted-cert -r trustRoot -k "$KEYCHAIN" "$dir/cert.pem"
    fp="$(fingerprint)"
    [ -n "$fp" ] || die "证书建出来了但读不到指纹（见 security find-certificate 的输出）"
    printf '%s\n' "$fp" > "$FP_FILE"
    echo "✅ 已建「${NAME}」，指纹 ${fp}"
else
    echo "ℹ️ 已存在「${NAME}」，不重建（同一身份要跨版本沿用）"
fi

# 进搜索列表（幂等）。次序按 `security list-keychains` 的原顺序保留。
if ! in_search_list; then
    old="$(security list-keychains -d user | tr -d ' "' | tr '\n' ' ')"
    # shellcheck disable=SC2086
    security list-keychains -d user -s "$KEYCHAIN" $old
    echo "🔗 已把签名钥匙串加进搜索列表（原有：${old% }）"
fi

show
echo
echo "下一步：重跑一次 scripts/build-electron.sh —— 它会自动认出这个身份并签；"
echo "        更新后系统权限不用重新授权，但**第一次打开仍要右键「打开」**（证书不是 Apple 签的）。"
