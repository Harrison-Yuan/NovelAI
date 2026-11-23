/**
 * 「这个账号是不是已经绑过微信」的唯一判据 —— 界面上的「绑定微信」入口要不要出现靠它。
 *
 * 首选账号维度的 `wechat_bound`：认证响应里由后端给（登录 / 刷新 / 设备授权都会带）。
 * 但它要等认证服务部署新版本才存在，所以这里再退一步认**邮箱约定**：
 * 微信扫码新建的账号，后端 `wechat_login._find_or_create_user` 发的是
 * `wx_<openid>@wechat.local` 伪邮箱。
 *
 * ⚠️ 邮箱只是兜底，不是主判据：普通邮箱账号后来扫码绑定微信时，邮箱上看不出任何痕迹，
 * 只有 `wechat_bound` 认得出来。两个都不中 ⇒ 视为没绑定。
 */

export interface WechatIdentity {
  /** 账号是否绑过微信（认证响应带出；旧服务端没有这一格） */
  wechat_bound?: boolean
  /** 登录邮箱；微信扫码新建的账号是 `wx_<openid>@wechat.local` */
  email?: string | null
}

export function isWechatBound(user: WechatIdentity | null | undefined): boolean {
  if (!user) return false
  if (user.wechat_bound === true) return true
  const email = (user.email || '').trim().toLowerCase()
  return email.startsWith('wx_') && email.endsWith('@wechat.local')
}
