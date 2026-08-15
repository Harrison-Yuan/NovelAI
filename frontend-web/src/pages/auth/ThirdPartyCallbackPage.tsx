import { useEffect, useState } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { CheckCircle2, XCircle, Loader2, ArrowRight, Home } from 'lucide-react';

import { handleThirdPartyCallback, ThirdPartyProvider, THIRD_PARTY_PLATFORMS } from '@/api/auth';
import AuthShell from '@/components/common/AuthShell';
import { Button } from '@/components/ui/button';
import { fadeUp } from '@/lib/motion';

type CallbackStatus = 'loading' | 'success' | 'error';

interface CallbackState {
  status: CallbackStatus;
  message: string;
  isNewUser?: boolean;
  userInfo?: any;
}

export default function ThirdPartyCallbackPage() {
  const { provider } = useParams<{ provider: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [callbackState, setCallbackState] = useState<CallbackState>({
    status: 'loading',
    message: '正在处理登录信息...'
  });

  // 验证provider是否支持
  const isValidProvider = provider && ['wechat', 'qq'].includes(provider);
  const platformInfo = isValidProvider ? THIRD_PARTY_PLATFORMS[provider as 'wechat' | 'qq'] : null;

  useEffect(() => {
    const processCallback = async () => {
      if (!isValidProvider) {
        setCallbackState({
          status: 'error',
          message: '不支持的登录方式'
        });
        return;
      }

      const code = searchParams.get('code');
      const state = searchParams.get('state');

      if (!code) {
        setCallbackState({
          status: 'error',
          message: '授权失败，未获取到授权码'
        });
        return;
      }

      try {
        setCallbackState({
          status: 'loading',
          message: `正在验证${platformInfo?.name}授权...`
        });

        const response = await handleThirdPartyCallback(
          provider as ThirdPartyProvider,
          code,
          state || undefined
        );

        if (response.success && response.data) {
          // 保存token
          localStorage.setItem('token', response.data.access_token);
          if (response.data.refresh_token) {
            localStorage.setItem('refresh_token', response.data.refresh_token);
          }

          setCallbackState({
            status: 'success',
            message: response.data.is_new_user
              ? `欢迎加入！您的${platformInfo?.name}账号已成功注册并登录`
              : `欢迎回来！${platformInfo?.name}登录成功`,
            isNewUser: response.data.is_new_user,
            userInfo: response.data.user_info
          });

          // 3秒后自动跳转到首页
          setTimeout(() => {
            navigate('/');
          }, 3000);
        } else {
          throw new Error(response.message || '登录失败');
        }
      } catch (error: any) {
        console.error('第三方登录回调处理失败:', error);
        setCallbackState({
          status: 'error',
          message: error.message || `${platformInfo?.name}登录失败，请重试`
        });
      }
    };

    processCallback();
  }, [provider, searchParams, navigate, isValidProvider, platformInfo]);

  const handleManualNavigation = () => {
    if (callbackState.status === 'success') {
      navigate('/');
    } else {
      navigate('/auth/login');
    }
  };

  const getStatusIcon = () => {
    switch (callbackState.status) {
      case 'loading':
        return <Loader2 className="w-14 h-14 text-brand-400 animate-spin" />;
      case 'success':
        return <CheckCircle2 className="w-14 h-14 text-green-400" />;
      case 'error':
        return <XCircle className="w-14 h-14 text-red-400" />;
      default:
        return null;
    }
  };

  const getStatusTitle = () => {
    switch (callbackState.status) {
      case 'loading':
        return '处理中...';
      case 'success':
        return '登录成功！';
      case 'error':
        return '登录失败';
      default:
        return '';
    }
  };

  const getStatusColor = () => {
    switch (callbackState.status) {
      case 'loading':
        return 'text-brand-400';
      case 'success':
        return 'text-green-400';
      case 'error':
        return 'text-red-400';
      default:
        return 'text-ink-secondary';
    }
  };

  return (
    <AuthShell title={getStatusTitle()}>
      <motion.div
        initial="hidden"
        animate="visible"
        variants={fadeUp}
        custom={0}
        className="flex flex-col items-center text-center"
      >
        {/* 状态图标 */}
        <div className="mb-6">{getStatusIcon()}</div>

        {/* 平台信息 */}
        {platformInfo && (
          <div className="flex items-center justify-center gap-3 mb-4">
            <img
              src={platformInfo.icon}
              alt={`${platformInfo.name}图标`}
              className="w-8 h-8 object-contain"
              onError={(e) => {
                const target = e.target as HTMLImageElement;
                target.style.display = 'none';
              }}
            />
            <span
              className="text-lg font-medium"
              style={{ color: platformInfo.color }}
            >
              {platformInfo.name}登录
            </span>
          </div>
        )}

        {/* 状态消息 */}
        <h2 className={cnStatus(getStatusColor())}>{getStatusTitle()}</h2>
        <p className="text-ink-secondary text-sm leading-relaxed mb-6">
          {callbackState.message}
        </p>

        {/* 新用户欢迎信息 */}
        {callbackState.status === 'success' && callbackState.isNewUser && (
          <div className="bg-green-500/10 border border-green-500/20 rounded-xl p-4 mb-6 w-full">
            <p className="text-green-400 text-sm">
              🎉 账号创建成功！您现在可以开始使用所有功能了
            </p>
          </div>
        )}

        {/* 操作按钮 */}
        <div className="space-y-3 w-full">
          {callbackState.status === 'loading' && (
            <div className="text-ink-tertiary text-sm">
              请稍候，正在为您处理登录信息...
            </div>
          )}

          {callbackState.status === 'success' && (
            <>
              <Button
                onClick={handleManualNavigation}
                variant="gradient"
                size="xl"
                className="w-full rounded-full"
              >
                进入首页
                <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
              <p className="text-ink-tertiary text-xs">
                3秒后将自动跳转...
              </p>
            </>
          )}

          {callbackState.status === 'error' && (
            <div className="space-y-3">
              <Button
                onClick={() => navigate('/auth/login')}
                variant="gradient"
                size="xl"
                className="w-full rounded-full"
              >
                重新登录
              </Button>
              <Button
                onClick={() => navigate('/')}
                variant="outline"
                size="xl"
                className="w-full rounded-full border-line-2 text-white hover:bg-surface-3 hover:text-white"
              >
                <Home className="mr-2 h-4 w-4" />
                返回首页
              </Button>
            </div>
          )}
        </div>
      </motion.div>
    </AuthShell>
  );
}

function cnStatus(color: string) {
  return `text-xl font-semibold mb-4 ${color}`;
}
