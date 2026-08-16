import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, RefreshCw, X, CheckCircle2, AlertCircle } from "lucide-react";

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
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-[2px]">
      <div className="mx-4 flex w-full max-w-md flex-col rounded-xl border border-line-1 bg-surface-1 shadow-apple">
        {/* 头部：微信绿条 + 标题 */}
        <div className="h-1 rounded-t-xl bg-[#07C160]" />
        <div className="flex items-center justify-between px-5 py-4">
          <h2 className="text-[15px] font-semibold tracking-tight text-ink-primary">
            {mode === "bind" ? "绑定微信账号" : "微信扫码登录"}
          </h2>
          <button
            onClick={() => onOpenChange(false)}
            className="rounded-md p-1 text-ink-tertiary transition-colors hover:bg-surface-2 hover:text-ink-primary"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-4 p-5">
          {/* 二维码区域 */}
          <div className="flex flex-col items-center">
            {/* 二维码容器：始终渲染，保证 WxLogin SDK 能拿到 ref（时序上不依赖 setState 生效） */}
            <div className="relative flex justify-center overflow-hidden rounded-xl bg-white">
              <div
                ref={qrContainerRef}
                id="wechat-qr-container"
                className="h-[330px] w-[430px] shrink-0"
              />
              {status === "loading" && (
                <div className="absolute inset-0 flex items-center justify-center bg-surface-2">
                  <Loader2 className="h-8 w-8 animate-spin text-ink-tertiary" />
                </div>
              )}
              {status === "error" && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-surface-2">
                  <AlertCircle className="h-10 w-10 text-red-400" />
                  <p className="px-4 text-center text-xs text-ink-secondary">{message}</p>
                </div>
              )}
              {status === "expired" && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-black/60">
                  <AlertCircle className="h-10 w-10 text-white/90" />
                  <p className="text-sm text-white">二维码已过期</p>
                </div>
              )}
              {status === "success" && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-black/40">
                  <CheckCircle2 className="h-12 w-12 text-[#07C160]" />
                  <p className="text-sm font-medium text-white">登录成功</p>
                </div>
              )}
            </div>
          </div>

          {/* 状态提示 */}
          <div className="text-center">
            <p className="text-sm text-ink-secondary">{message}</p>
            {status === "pending" && (
              <>
                <p className="mt-1 text-xs text-ink-tertiary">打开微信「扫一扫」扫描二维码</p>
                <p className="mt-2 text-xs text-ink-tertiary">
                  二维码有效期：{formatTime(expiresIn)}
                </p>
              </>
            )}
          </div>

          {/* 操作 */}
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

          {/* 返回账号密码登录 */}
          <div className="border-t border-line-1 pt-3">
            <button
              onClick={() => onOpenChange(false)}
              className="w-full text-center text-sm text-ink-tertiary transition-colors hover:text-ink-primary"
            >
              使用账号密码登录
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
