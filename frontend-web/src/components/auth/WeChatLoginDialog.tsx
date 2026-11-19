import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, RefreshCw, X, CheckCircle2, AlertCircle, Clock } from "lucide-react";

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
    try {
      const res = mode === "bind" ? await createWechatBindQRCode() : await createWechatQRCode();
      if (!res.success || !res.data) {
        throw new Error(res.message || "获取二维码失败");
      }
      const { session_id, expires_in } = res.data;
      sessionRef.current = session_id;
      setStatus("pending");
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
      <div className="mx-4 flex w-full max-w-[340px] flex-col overflow-hidden rounded-2xl border border-line-1 bg-surface-1 shadow-2xl">
        {/* 标题行：标题 + 关闭 */}
        <div className="flex items-center justify-between px-5 py-3.5">
          <h2 className="text-base font-semibold tracking-tight text-ink-primary">
            {mode === "bind" ? "绑定微信账号" : "微信扫码登录"}
          </h2>
          <button
            onClick={() => onOpenChange(false)}
            className="rounded-md p-1 text-ink-tertiary transition-colors hover:bg-surface-2 hover:text-ink-primary"
            aria-label="关闭"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* 二维码区域：iframe 直接展示，不带任何包裹样式（微信官方渲染内容不可配置） */}
        <div className="flex justify-center">
          <div className="relative overflow-hidden">
            <div
              ref={qrContainerRef}
              id="wechat-qr-container"
              className="min-h-[400px] w-[300px] shrink-0"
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

        {/* 倒计时：仅 pending 显示；其余状态由二维码遮罩反馈（iframe 自带微信文案，不重复） */}
        <div className="flex min-h-[40px] items-center justify-center px-5 py-2">
          {status === "pending" && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-line-1 bg-surface-2 px-3 py-1 text-xs text-ink-tertiary">
              <Clock className="h-3.5 w-3.5" />
              {formatTime(expiresIn)} 后过期
            </span>
          )}
        </div>

        {/* 操作区：刷新 + 使用账号登录（绑定模式为取消绑定） */}
        <div className="flex items-center justify-center gap-6 border-t border-line-1 px-5 py-3">
          <button
            onClick={createQRCode}
            className="inline-flex items-center text-sm text-[#07C160] transition-colors hover:text-[#059652]"
          >
            <RefreshCw className="mr-1.5 h-4 w-4" />
            刷新
          </button>
          <button
            onClick={() => onOpenChange(false)}
            className="text-sm text-ink-tertiary transition-colors hover:text-ink-primary"
          >
            {mode === "bind" ? "取消绑定" : "使用账号密码登录"}
          </button>
        </div>
      </div>
    </div>
  );
}
