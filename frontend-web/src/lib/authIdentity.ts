/**
 * 「这个账号是不是已经绑过微信」的唯一判据 —— 界面上的「绑定微信」入口要不要出现靠它。
 *
 * 与桌面端 `frontend-electron/src/lib/authIdentity.ts` 同一条判据：
 * 首选账号维度的 `wechat_bound`（认证响应带出）；服务端还没部署这一格时，
 * 退回邮箱约定 —— 微信扫码新建的账号，后端 `wechat_login._find_or_create_user`
 * 发的是 `wx_<openid>@wechat.local` 伪邮箱。
 *
 * ⚠️ 邮箱只是兜底：普通邮箱账号后来扫码绑定微信时，邮箱上看不出痕迹。
 */
import type { UserInfo } from '@/types/api';

export function isWechatBound(
  user: Pick<UserInfo, 'email' | 'wechat_bound'> | null | undefined
): boolean {
  if (!user) return false;
  if (user.wechat_bound === true) return true;
  const email = (user.email || '').trim().toLowerCase();
  return email.startsWith('wx_') && email.endsWith('@wechat.local');
}
