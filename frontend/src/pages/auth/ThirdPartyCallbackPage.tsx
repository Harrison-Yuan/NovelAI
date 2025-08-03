import { useEffect, useState } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { CheckCircle, XCircle, Loader2, ArrowRight, Home } from 'lucide-react';

import { handleThirdPartyCallback, ThirdPartyProvider, THIRD_PARTY_PLATFORMS } from '@/api/auth';
import { cn } from '@/lib/utils';
import Logo from '@/components/common/Logo';
import { Button } from '@/components/ui/button';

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

          // 3秒后自动跳转到工作台
          setTimeout(() => {
            navigate('/workspace');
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
      navigate('/workspace');
    } else {
      navigate('/auth/login');
    }
  };

  const getStatusIcon = () => {
    switch (callbackState.status) {
      case 'loading':
        return <Loader2 className="w-16 h-16 text-blue-500 animate-spin" />;
      case 'success':
        return <CheckCircle className="w-16 h-16 text-green-500" />;
      case 'error':
        return <XCircle className="w-16 h-16 text-red-500" />;
      default:
        return null;
    }
  };

  const getStatusColor = () => {
    switch (callbackState.status) {
      case 'loading':
        return 'text-blue-400';
      case 'success':
        return 'text-green-400';
      case 'error':
        return 'text-red-400';
      default:
        return 'text-gray-400';
    }
  };

  return (
    <div className="flex min-h-screen w-full flex-col items-center justify-center bg-black">
      {/* 背景渐变 */}
      <div className="fixed inset-0 pointer-events-none overflow-hidden">
        <div className="absolute top-0 left-0 right-0 h-[500px] bg-gradient-to-b from-indigo-900/20 to-transparent opacity-50" />
        <div className="absolute bottom-0 left-0 right-0 h-[500px] bg-gradient-to-t from-indigo-900/20 to-transparent opacity-30" />
      </div>
      
      <div className="relative w-full max-w-md px-4">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5 }}
          className="rounded-xl border border-gray-800 bg-gray-900/50 backdrop-blur-sm p-8 text-center"
        >
          {/* Logo */}
          <div className="flex justify-center mb-6">
            <Logo mode="light" />
          </div>

          {/* 状态图标 */}
          <div className="flex justify-center mb-6">
            {getStatusIcon()}
          </div>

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
          <h2 className={cn("text-xl font-semibold mb-4", getStatusColor())}>
            {callbackState.status === 'loading' && '处理中...'}
            {callbackState.status === 'success' && '登录成功！'}
            {callbackState.status === 'error' && '登录失败'}
          </h2>

          <p className="text-gray-300 mb-6 leading-relaxed">
            {callbackState.message}
          </p>

          {/* 新用户欢迎信息 */}
          {callbackState.status === 'success' && callbackState.isNewUser && (
            <div className="bg-green-900/20 border border-green-800 rounded-lg p-4 mb-6">
              <p className="text-green-400 text-sm">
                🎉 账号创建成功！您现在可以开始使用所有功能了
              </p>
            </div>
          )}

          {/* 操作按钮 */}
          <div className="space-y-3">
            {callbackState.status === 'loading' && (
              <div className="text-gray-500 text-sm">
                请稍候，正在为您处理登录信息...
              </div>
            )}

            {callbackState.status === 'success' && (
              <>
                <Button
                  onClick={handleManualNavigation}
                  className="w-full h-12 bg-gradient-to-r from-green-500 to-emerald-500 hover:from-green-600 hover:to-emerald-600 text-white font-medium"
                >
                  进入工作台
                  <ArrowRight className="ml-2 h-4 w-4" />
                </Button>
                <p className="text-gray-500 text-xs">
                  3秒后将自动跳转...
                </p>
              </>
            )}

            {callbackState.status === 'error' && (
              <div className="space-y-3">
                <Button
                  onClick={() => navigate('/auth/login')}
                  className="w-full h-12 bg-gradient-to-r from-indigo-500 to-purple-500 hover:from-indigo-600 hover:to-purple-600 text-white font-medium"
                >
                  重新登录
                </Button>
                <Button
                  onClick={() => navigate('/')}
                  variant="outline"
                  className="w-full h-12 bg-transparent border-gray-600 hover:bg-gray-600/10 text-gray-300"
                >
                  <Home className="mr-2 h-4 w-4" />
                  返回首页
                </Button>
              </div>
            )}
          </div>
        </motion.div>
      </div>
    </div>
  );
} 