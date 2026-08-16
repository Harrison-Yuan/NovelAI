import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, RefreshCw, CheckCircle2, AlertCircle, Clock } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  createWechatQRCode,
  createWechatBindQRCode,
  getCurrentUser,
  getWechatLoginStatus,
  type WechatLoginStatusData,
} from "@/api/auth";
import type { UserInfo } from "@/types/api";

type LoginStatus = "loading" | "pending" | "success" | "expired" | "error";

interface WeChatLoginDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** 登录/绑定成功回调（登录模式已保存 token，参数为用户信息） */
  onSuccess: (user: UserInfo) => void;
  /** login（扫码登录，默认）/ bind（绑定微信到已登录账号） */
  mode?: "login" | "bind";
}

const POLL_INTERVAL = 2000; // 轮询间隔（毫秒）

/**
 * 微信扫码登录/绑定对话框
 * 后端创建二维码会话 → WxLogin SDK 渲染二维码 → 轮询状态 → 成功后完成登录/绑定
 */
export function WeChatLoginDialog({
  open,
  onOpenChange,
  onSuccess,
  mode = "login",
}: WeChatLoginDialogProps) {
  const [status, setStatus] = useState<LoginStatus>("loading");
  const [message, setMessage] = useState("");
  const [expiresIn, setExpiresIn] = useState(0);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const countdownRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const sessionRef = useRef<string>("");
  const qrContainerRef = useRef<HTMLDivElement | null>(null);
  const wxScriptLoadedRef = useRef(false);

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
    if (countdownRef.current) {
      clearInterval(countdownRef.current);
      countdownRef.current = null;
    }
  }, []);

  const finishLogin = useCallback(
    (data: WechatLoginStatusData) => {
      stopPolling();
      setStatus("success");
      // bind 模式不签发 token（用户本就已登录），仅确认绑定结果
      if (mode === "bind") {
        setMessage("绑定成功");
        setTimeout(() => {
          onOpenChange(false);
          const currentUser = JSON.parse(localStorage.getItem("user") || "null");
          onSuccess(currentUser as UserInfo);
        }, 800);
        return;
      }
      setMessage("登录成功");
      if (data.access_token) localStorage.setItem("token", data.access_token);
      if (data.refresh_token) localStorage.setItem("refresh_token", data.refresh_token);
      if (data.user) localStorage.setItem("user", JSON.stringify(data.user));
      // 稍作停留展示成功状态后完成登录
      setTimeout(() => {
        if (data.user) {
          onSuccess(data.user);
        } else {
          getCurrentUser().then((res) => {
            if (res.success && res.data) {
              localStorage.setItem("user", JSON.stringify(res.data));
              onSuccess(res.data);
            } else {
              onOpenChange(false);
            }
          });
        }
      }, 800);
    },
    [mode, onOpenChange, onSuccess, stopPolling]
  );

  const startCountdown = useCallback(
    (seconds: number) => {
      setExpiresIn(seconds);
      countdownRef.current = setInterval(() => {
        setExpiresIn((prev) => {
          if (prev <= 1) {
            stopPolling();
            setStatus("expired");
            setMessage("二维码已过期，请刷新");
            return 0;
          }
          return prev - 1;
        });
      }, 1000);
    },
    [stopPolling]
  );

  const startPolling = useCallback(
    (sessionId: string) => {
      pollRef.current = setInterval(async () => {
        try {
          const res = await getWechatLoginStatus(sessionId);
          if (!res.success || !res.data) return;
          const data = res.data;
          // bind 模式成功无 token/user，仅 status=success
          if (data.status === "success" && (mode === "bind" || data.user)) {
            finishLogin(data);
          } else if (data.status === "expired") {
            stopPolling();
            setStatus("expired");
            setMessage("二维码已过期，请刷新");
          }
        } catch {
          // 轮询失败不中断，下次继续
        }
      }, POLL_INTERVAL);
    },
    [finishLogin, mode, stopPolling]
  );

  // 动态加载微信官方 WxLogin SDK（渲染二维码 iframe，self_redirect 使扫码后 iframe 自身跳转）
  const loadWxLoginScript = useCallback(() => {
    return new Promise<void>((resolve) => {
      if ((window as any).WxLogin || wxScriptLoadedRef.current) {
        wxScriptLoadedRef.current = true;
        resolve();
        return;
      }
      const script = document.createElement("script");
      script.src = "https://res.wx.qq.com/connect/zh_CN/htmledition/js/wxLogin.js";
      script.async = true;
      script.onload = () => {
        wxScriptLoadedRef.current = true;
        resolve();
      };
      script.onerror = () => {
        wxScriptLoadedRef.current = true;
        resolve();
      };
      document.head.appendChild(script);
    });
  }, []);

  // 渲染二维码（官方 SDK：self_redirect=true 让 iframe 内部跳转回调，规避跨域 SecurityError）
  const renderWechatQR = useCallback(
    async (qr: { appid: string; redirect_uri: string; session_id: string }) => {
      if (!qrContainerRef.current) return;
      await loadWxLoginScript();
      const WxLogin = (window as any).WxLogin;
      if (!WxLogin) {
        setStatus("error");
        setMessage("微信登录组件加载失败，请刷新重试");
        return;
      }
      qrContainerRef.current.innerHTML = "";
      new WxLogin({
        self_redirect: true,
        id: "wechat-qr-container",
        appid: qr.appid,
        scope: "snsapi_login",
        redirect_uri: encodeURIComponent(qr.redirect_uri),
        state: qr.session_id,
        style: "black",
        href: "",
      });
    },
    [loadWxLoginScript]
  );

  const createQRCode = useCallback(async () => {
    stopPolling();
    setStatus("loading");
    setMessage(mode === "bind" ? "正在生成绑定二维码..." : "正在生成二维码...");
    try {
      const res = mode === "bind" ? await createWechatBindQRCode() : await createWechatQRCode();
      if (!res.success || !res.data) {
        throw new Error(res.message || "获取二维码失败");
      }
      const { session_id, expires_in } = res.data;
      sessionRef.current = session_id;
      setStatus("pending");
      setMessage(mode === "bind" ? "请使用微信扫一扫完成绑定" : "请使用微信扫一扫登录");
      startPolling(session_id);
      startCountdown(expires_in);
      renderWechatQR(res.data);
    } catch (err: any) {
      setStatus("error");
      setMessage(err.message || "生成二维码失败");
    }
  }, [mode, renderWechatQR, startCountdown, startPolling, stopPolling]);

  // 打开时创建二维码；关闭时清理
  useEffect(() => {
    if (open) {
      createQRCode();
    } else {
      stopPolling();
      sessionRef.current = "";
      // 清空二维码容器（关闭后重开时重新渲染）
      if (qrContainerRef.current) qrContainerRef.current.innerHTML = "";
    }
    return stopPolling;
  }, [open, createQRCode, stopPolling]);

  if (!open) return null;

  const formatTime = (s: number) => {
    const m = Math.floor(s / 60);
    const sec = s % 60;
    return `${m}:${sec.toString().padStart(2, "0")}`;
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm">
      <div className="mx-4 flex w-full max-w-[380px] flex-col overflow-hidden rounded-2xl border border-line-1 bg-surface-1 shadow-2xl">
        {/* 品牌头部：微信绿渐变 + 图标 + 标题 */}
        <div className="bg-gradient-to-r from-[#07C160] to-[#02994f] px-6 pb-5 pt-6">
          <div className="flex items-center gap-3.5">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-white/15 ring-1 ring-white/25 backdrop-blur-sm">
              <svg viewBox="0 0 24 24" className="h-6 w-6" fill="#fff" aria-hidden="true">
                <path d="M8.691 2.188C3.891 2.188 0 5.476 0 9.53c0 2.212 1.17 4.203 3.002 5.55a.59.59 0 0 1 .213.665l-.39 1.48c-.019.07-.048.141-.048.213 0 .163.13.295.29.295a.326.326 0 0 0 .167-.054l1.903-1.114a.864.864 0 0 1 .717-.098 10.16 10.16 0 0 0 2.837.403c.276 0 .543-.027.811-.05a6.127 6.127 0 0 1-.24-1.704c0-3.572 3.354-6.47 7.49-6.47.322 0 .638.026.949.055C17.552 4.906 13.506 2.188 8.691 2.188zm-2.63 4.826c.562 0 1.018.462 1.018 1.032 0 .57-.456 1.032-1.018 1.032-.563 0-1.019-.462-1.019-1.032 0-.57.456-1.032 1.019-1.032zm6.281 0c.563 0 1.019.462 1.019 1.032 0 .57-.456 1.032-1.019 1.032-.562 0-1.018-.462-1.018-1.032 0-.57.456-1.032 1.018-1.032zM23.99 14.869c0-3.126-3.056-5.661-6.827-5.661-3.77 0-6.826 2.535-6.826 5.661 0 3.127 3.056 5.662 6.826 5.662a7.89 7.89 0 0 0 2.408-.37.72.72 0 0 1 .597.083l1.619.948a.28.28 0 0 0 .362-.04.285.285 0 0 0 .066-.197l-.003-.048-.334-1.243a.504.504 0 0 1 .187-.562A5.4 5.4 0 0 0 23.99 14.87zm-9.225-.966c-.464 0-.84-.38-.84-.85 0-.468.376-.849.84-.849.464 0 .84.381.84.85 0 .469-.376.849-.84.849zm4.797 0c-.464 0-.84-.38-.84-.85 0-.468.376-.849.84-.849.464 0 .84.381.84.85 0 .469-.376.849-.84.849z" />
              </svg>
            </div>
            <div>
              <h2 className="text-base font-semibold tracking-tight text-white">
                {mode === "bind" ? "绑定微信账号" : "微信扫码登录"}
              </h2>
              <p className="mt-0.5 text-xs text-white/80">
                {mode === "bind" ? "绑定后可用微信扫码直接登录" : "无需注册，扫一扫即可安全登录"}
              </p>
            </div>
          </div>
        </div>

        <div className="space-y-4 p-6">
          {/* 二维码区域：白底卡片承载官方 SDK iframe */}
          <div className="flex justify-center">
            <div className="relative overflow-hidden rounded-xl border border-line-1 bg-white p-2 shadow-inner">
              <div
                ref={qrContainerRef}
                id="wechat-qr-container"
                className="h-[400px] w-[300px] shrink-0"
              />
              {status === "loading" && (
                <div className="absolute inset-0 flex items-center justify-center bg-surface-2/90 backdrop-blur-sm">
                  <div className="flex flex-col items-center gap-2.5">
                    <Loader2 className="h-7 w-7 animate-spin text-[#07C160]" />
                    <span className="text-xs text-ink-tertiary">正在生成二维码...</span>
                  </div>
                </div>
              )}
              {status === "error" && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 bg-surface-2/95 backdrop-blur-sm">
                  <div className="flex h-12 w-12 items-center justify-center rounded-full bg-red-500/10">
                    <AlertCircle className="h-6 w-6 text-red-400" />
                  </div>
                  <p className="max-w-[220px] px-4 text-center text-xs leading-relaxed text-ink-secondary">
                    {message}
                  </p>
                </div>
              )}
              {status === "expired" && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 bg-black/65 backdrop-blur-sm">
                  <AlertCircle className="h-10 w-10 text-white/90" />
                  <p className="text-sm font-medium text-white">二维码已过期</p>
                </div>
              )}
              {status === "success" && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 bg-black/45 backdrop-blur-[2px]">
                  <div className="flex h-14 w-14 items-center justify-center rounded-full bg-[#07C160] shadow-lg shadow-[#07C160]/30">
                    <CheckCircle2 className="h-7 w-7 text-white" />
                  </div>
                  <p className="text-sm font-medium text-white">{message}</p>
                </div>
              )}
            </div>
          </div>

          {/* 状态提示 */}
          <div className="min-h-[52px] text-center">
            <p className="text-sm font-medium text-ink-primary">{message}</p>
            {status === "pending" && (
              <div className="mt-2.5 flex items-center justify-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-line-1 bg-surface-2 px-3 py-1 text-xs text-ink-tertiary">
                  <Clock className="h-3.5 w-3.5" />
                  {formatTime(expiresIn)} 后过期
                </span>
              </div>
            )}
          </div>

          {/* 操作：过期/出错时刷新 */}
          {(status === "expired" || status === "error") && (
            <Button
              onClick={createQRCode}
              variant="outline"
              className="w-full border-[#07C160]/40 text-[#07C160] hover:bg-[#07C160]/10 hover:text-[#07C160]"
            >
              <RefreshCw className="mr-2 h-4 w-4" />
              刷新二维码
            </Button>
          )}

          {/* 底部：登录模式回账号密码登录；绑定模式取消绑定 */}
          <div className="border-t border-line-1 pt-3.5">
            <button
              onClick={() => onOpenChange(false)}
              className="w-full text-center text-sm text-ink-tertiary transition-colors hover:text-ink-primary"
            >
              {mode === "bind" ? "取消绑定" : "使用账号密码登录"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
