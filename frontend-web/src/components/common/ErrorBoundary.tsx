import { Component, ErrorInfo, ReactNode } from 'react';
import { AlertTriangle, Home, RefreshCw, ChevronDown, ChevronUp } from 'lucide-react';
import { Button } from '@/components/ui/button';

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
  onError?: (error: Error, errorInfo: ErrorInfo) => void;
}

interface State {
  hasError: boolean;
  error: Error | null;
  errorInfo: ErrorInfo | null;
  showDetails: boolean;
}

class ErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
    error: null,
    errorInfo: null,
    showDetails: false
  };

  public static getDerivedStateFromError(error: Error): State {
    // 更新state，使下一次渲染能够显示降级后的UI
    return {
      hasError: true,
      error,
      errorInfo: null,
      showDetails: false
    };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    // 记录错误信息
    console.error('ErrorBoundary caught an error:', error, errorInfo);
    
    // 更新状态以包含错误信息
    this.setState({
      error,
      errorInfo,
      hasError: true,
      showDetails: false
    });

    // 调用外部错误处理回调
    if (this.props.onError) {
      this.props.onError(error, errorInfo);
    }

    // 可以在这里添加错误日志上报
    this.logErrorToService(error, errorInfo);
  }

  private logErrorToService = (error: Error, errorInfo: ErrorInfo) => {
    // 这里可以集成错误监控服务，如Sentry, LogRocket等
    try {
      const errorData = {
        message: error.message,
        stack: error.stack,
        componentStack: errorInfo.componentStack,
        timestamp: new Date().toISOString(),
        userAgent: navigator.userAgent,
        url: window.location.href
      };
      
      // 发送到错误监控服务
      // 这里暂时只打印到控制台
      console.group('🚨 Error Report');
      console.error('Error:', error);
      console.error('Error Info:', errorInfo);
      console.error('Error Data:', errorData);
      console.groupEnd();
      
    } catch (logError) {
      console.error('Error logging failed:', logError);
    }
  };

  private handleRetry = () => {
    // 重置错误状态，重新尝试渲染
    this.setState({
      hasError: false,
      error: null,
      errorInfo: null,
      showDetails: false
    });
  };

  private handleGoHome = () => {
    // 返回主页
    window.location.href = '/';
  };

  private handleReload = () => {
    // 重新加载页面
    window.location.reload();
  };

  private toggleDetails = () => {
    this.setState(prev => ({ showDetails: !prev.showDetails }));
  };

  public render() {
    if (this.state.hasError) {
      // 如果有自定义的fallback UI，使用它
      if (this.props.fallback) {
        return this.props.fallback;
      }

      // 默认的错误UI
      return (
        <div className="min-h-screen bg-gray-50 flex flex-col items-center justify-center p-4">
          <div className="max-w-md w-full bg-white rounded-lg shadow-lg p-6 text-center">
            {/* 错误图标 */}
            <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
              <AlertTriangle className="w-8 h-8 text-red-600" />
            </div>
            
            {/* 错误标题 */}
            <h1 className="text-xl font-semibold text-gray-900 mb-2">
              哎呀，出了点问题！
            </h1>
            
            {/* 错误描述 */}
            <p className="text-gray-600 mb-6">
              应用遇到了一个意外错误。请不要担心，这不会影响您的数据。
            </p>
            
            {/* 操作按钮 */}
            <div className="flex flex-col sm:flex-row gap-3 mb-4">
              <Button
                onClick={this.handleRetry}
                className="flex-1 flex items-center justify-center gap-2"
              >
                <RefreshCw className="w-4 h-4" />
                重试
              </Button>
              
              <Button
                onClick={this.handleGoHome}
                variant="outline"
                className="flex-1 flex items-center justify-center gap-2"
              >
                <Home className="w-4 h-4" />
                返回主页
              </Button>
            </div>
            
            {/* 重新加载按钮 */}
            <Button
              onClick={this.handleReload}
              variant="ghost"
              size="sm"
              className="text-gray-500 hover:text-gray-700"
            >
              重新加载页面
            </Button>
            
            {/* 错误详情切换 */}
            <div className="mt-6 border-t pt-4">
              <button
                onClick={this.toggleDetails}
                className="flex items-center justify-center gap-2 text-sm text-gray-500 hover:text-gray-700 transition-colors mx-auto"
              >
                {this.state.showDetails ? '隐藏' : '显示'}技术详情
                {this.state.showDetails ? 
                  <ChevronUp className="w-4 h-4" /> : 
                  <ChevronDown className="w-4 h-4" />
                }
              </button>
              
              {/* 错误详情 */}
              {this.state.showDetails && (
                <div className="mt-4 p-4 bg-gray-100 rounded-lg text-left">
                  <div className="text-sm">
                    <h3 className="font-semibold text-gray-900 mb-2">错误信息:</h3>
                    <p className="text-red-600 mb-3 font-mono text-xs break-all">
                      {this.state.error?.message || '未知错误'}
                    </p>
                    
                    {this.state.error?.stack && (
                      <details className="mb-3">
                        <summary className="font-semibold text-gray-900 cursor-pointer hover:text-gray-700">
                          错误堆栈
                        </summary>
                        <pre className="mt-2 text-xs text-gray-600 overflow-x-auto whitespace-pre-wrap">
                          {this.state.error.stack}
                        </pre>
                      </details>
                    )}
                    
                    {this.state.errorInfo?.componentStack && (
                      <details>
                        <summary className="font-semibold text-gray-900 cursor-pointer hover:text-gray-700">
                          组件堆栈
                        </summary>
                        <pre className="mt-2 text-xs text-gray-600 overflow-x-auto whitespace-pre-wrap">
                          {this.state.errorInfo.componentStack}
                        </pre>
                      </details>
                    )}
                  </div>
                </div>
              )}
            </div>
            
            {/* 帮助信息 */}
            <div className="mt-6 text-xs text-gray-500">
              <p>如果问题持续存在，请尝试清除浏览器缓存或联系技术支持。</p>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}

export default ErrorBoundary; 