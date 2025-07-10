import { Component, ErrorInfo, ReactNode } from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';
import { Button } from '@/components/ui/button';

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
  title?: string;
  description?: string;
  showRetry?: boolean;
  onError?: (error: Error, errorInfo: ErrorInfo) => void;
  onRetry?: () => void;
}

interface State {
  hasError: boolean;
  error: Error | null;
  retryKey: number;
}

/**
 * 轻量级错误边界组件
 * 适用于页面内部分内容的错误处理，不会占用整个页面
 */
class ErrorBoundaryWrapper extends Component<Props, State> {
  public state: State = {
    hasError: false,
    error: null,
    retryKey: 0
  };

  public static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      error,
      retryKey: 0
    };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('ErrorBoundaryWrapper caught an error:', error, errorInfo);
    
    // 调用外部错误处理回调
    if (this.props.onError) {
      this.props.onError(error, errorInfo);
    }
  }

  private handleRetry = () => {
    // 重置错误状态并增加重试计数
    this.setState(prevState => ({
      hasError: false,
      error: null,
      retryKey: prevState.retryKey + 1
    }));
    
    // 调用外部重试回调
    if (this.props.onRetry) {
      this.props.onRetry();
    }
  };

  public render() {
    if (this.state.hasError) {
      // 如果有自定义的fallback UI，使用它
      if (this.props.fallback) {
        return this.props.fallback;
      }

      // 默认的轻量级错误UI
      return (
        <div className="flex flex-col items-center justify-center p-6 bg-red-50 border border-red-200 rounded-lg">
          <AlertCircle className="w-8 h-8 text-red-500 mb-3" />
          
          <h3 className="text-lg font-semibold text-red-800 mb-2">
            {this.props.title || '内容加载失败'}
          </h3>
          
          <p className="text-red-600 text-sm text-center mb-4">
            {this.props.description || '这个部分遇到了问题，请尝试重新加载。'}
          </p>
          
          {this.props.showRetry !== false && (
            <Button
              onClick={this.handleRetry}
              variant="outline"
              size="sm"
              className="flex items-center gap-2 text-red-700 border-red-300 hover:bg-red-100"
            >
              <RefreshCw className="w-4 h-4" />
              重试
            </Button>
          )}
          
          {/* 开发环境下显示错误信息 */}
          {process.env.NODE_ENV === 'development' && this.state.error && (
            <details className="mt-4 w-full">
              <summary className="text-xs text-red-600 cursor-pointer">
                开发模式 - 错误详情
              </summary>
              <pre className="mt-2 text-xs text-red-800 bg-red-100 p-2 rounded overflow-x-auto">
                {this.state.error.message}
                {this.state.error.stack && '\n\n' + this.state.error.stack}
              </pre>
            </details>
          )}
        </div>
      );
    }

    // 使用retryKey作为key来强制重新渲染子组件
    return (
      <div key={this.state.retryKey}>
        {this.props.children}
      </div>
    );
  }
}

export default ErrorBoundaryWrapper; 