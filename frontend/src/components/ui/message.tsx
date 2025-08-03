import React, { createContext, useContext, useState, useCallback, useRef, useEffect } from 'react';
import { createRoot, Root } from 'react-dom/client';
import { 
  CheckCircleIcon, 
  ExclamationCircleIcon, 
  InformationCircleIcon, 
  ExclamationTriangleIcon,
  XMarkIcon
} from '@heroicons/react/24/solid';

// 消息类型
export type MessageType = 'success' | 'error' | 'info' | 'warning' | 'loading';

// 消息配置
export interface MessageConfig {
  content: React.ReactNode;
  duration?: number;
  type?: MessageType;
  key?: string | number;
  className?: string;
  style?: React.CSSProperties;
  onClose?: () => void;
}

// 消息实例
export interface MessageInstance {
  key: string | number;
  content: React.ReactNode;
  duration: number;
  type: MessageType;
  className?: string;
  style?: React.CSSProperties;
  onClose?: () => void;
  timestamp: number;
}

// 消息API类型
export interface MessageApi {
  success: (content: React.ReactNode, duration?: number, onClose?: () => void) => void;
  error: (content: React.ReactNode, duration?: number, onClose?: () => void) => void;
  info: (content: React.ReactNode, duration?: number, onClose?: () => void) => void;
  warning: (content: React.ReactNode, duration?: number, onClose?: () => void) => void;
  loading: (content: React.ReactNode, duration?: number, onClose?: () => void) => void;
  open: (config: MessageConfig) => void;
  destroy: (key?: string | number) => void;
  config: (options: { duration?: number; top?: number; maxCount?: number }) => void;
}

// 默认配置
const defaultConfig = {
  duration: 3000,
  top: 24,
  maxCount: 10,
};

// 消息Context
const MessageContext = createContext<{
  messages: MessageInstance[];
  addMessage: (config: MessageConfig) => void;
  removeMessage: (key: string | number) => void;
  clearMessages: () => void;
} | null>(null);

// 消息图标映射
const MessageIcons: Record<MessageType, React.ComponentType<{ className?: string }>> = {
  success: CheckCircleIcon,
  error: ExclamationCircleIcon,
  info: InformationCircleIcon,
  warning: ExclamationTriangleIcon,
  loading: ({ className }) => (
    <div className={`animate-spin rounded-full border-2 border-blue-500 border-t-transparent ${className}`} />
  ),
};

// 消息样式映射
const MessageStyles: Record<MessageType, string> = {
  success: 'bg-green-50 border-green-200 text-green-800',
  error: 'bg-red-50 border-red-200 text-red-800',
  info: 'bg-blue-50 border-blue-200 text-blue-800',
  warning: 'bg-yellow-50 border-yellow-200 text-yellow-800',
  loading: 'bg-blue-50 border-blue-200 text-blue-800',
};

// 消息图标样式映射
const MessageIconStyles: Record<MessageType, string> = {
  success: 'text-green-500',
  error: 'text-red-500',
  info: 'text-blue-500',
  warning: 'text-yellow-500',
  loading: 'text-blue-500',
};

// 单个消息组件
const MessageItem: React.FC<{
  message: MessageInstance;
  onClose: (key: string | number) => void;
}> = ({ message, onClose }) => {
  const [isVisible, setIsVisible] = useState(false);
  const [isLeaving, setIsLeaving] = useState(false);
  const timerRef = useRef<NodeJS.Timeout>();

  const Icon = MessageIcons[message.type];

  // 启动进入动画
  useEffect(() => {
    const timer = setTimeout(() => setIsVisible(true), 10);
    return () => clearTimeout(timer);
  }, []);

  // 设置自动关闭
  useEffect(() => {
    if (message.duration > 0) {
      timerRef.current = setTimeout(() => {
        handleClose();
      }, message.duration);
    }

    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
    };
  }, [message.duration]);

  const handleClose = useCallback(() => {
    setIsLeaving(true);
    setTimeout(() => {
      onClose(message.key);
      message.onClose?.();
    }, 300); // 等待退出动画完成
  }, [message.key, message.onClose, onClose]);

  return (
    <div
      className={`
        flex items-center px-4 py-3 rounded-lg border shadow-sm mb-2 min-w-[300px] max-w-[500px]
        transform transition-all duration-300 ease-out
        ${MessageStyles[message.type]}
        ${isVisible && !isLeaving ? 'translate-y-0 opacity-100 scale-100' : 'translate-y-[-10px] opacity-0 scale-95'}
        ${isLeaving ? 'translate-x-[100%] opacity-0' : ''}
        ${message.className || ''}
      `}
      style={message.style}
    >
      {/* 消息图标 */}
      <div className="flex-shrink-0 mr-3">
        <Icon className={`w-5 h-5 ${MessageIconStyles[message.type]}`} />
      </div>

      {/* 消息内容 */}
      <div className="flex-1 text-sm font-medium">
        {message.content}
      </div>

      {/* 关闭按钮 */}
      <button
        onClick={handleClose}
        className="flex-shrink-0 ml-3 p-1 rounded-full hover:bg-black/5 transition-colors"
      >
        <XMarkIcon className="w-4 h-4 opacity-60 hover:opacity-100" />
      </button>
    </div>
  );
};

// 消息容器组件
const MessageContainer: React.FC<{
  messages: MessageInstance[];
  onClose: (key: string | number) => void;
}> = ({ messages, onClose }) => {
  if (messages.length === 0) return null;

  return (
    <div
      className="fixed z-[9999] left-1/2 transform -translate-x-1/2 pointer-events-none"
      style={{ top: `${defaultConfig.top}px` }}
    >
      <div className="pointer-events-auto">
        {messages.map((message) => (
          <MessageItem
            key={message.key}
            message={message}
            onClose={onClose}
          />
        ))}
      </div>
    </div>
  );
};

// 消息Provider组件
export const MessageProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [messages, setMessages] = useState<MessageInstance[]>([]);
  const keyRef = useRef(0);

  const addMessage = useCallback((config: MessageConfig) => {
    const key = config.key || ++keyRef.current;
    
    const newMessage: MessageInstance = {
      key,
      content: config.content,
      duration: config.duration ?? defaultConfig.duration,
      type: config.type || 'info',
      className: config.className,
      style: config.style,
      onClose: config.onClose,
      timestamp: Date.now(),
    };

    setMessages(prev => {
      // 如果有相同key的消息，替换它
      const filtered = prev.filter(msg => msg.key !== key);
      const newMessages = [...filtered, newMessage];
      
      // 限制最大消息数量
      if (newMessages.length > defaultConfig.maxCount) {
        return newMessages.slice(-defaultConfig.maxCount);
      }
      
      return newMessages;
    });
  }, []);

  const removeMessage = useCallback((key: string | number) => {
    setMessages(prev => prev.filter(msg => msg.key !== key));
  }, []);

  const clearMessages = useCallback(() => {
    setMessages([]);
  }, []);

  return (
    <MessageContext.Provider value={{ messages, addMessage, removeMessage, clearMessages }}>
      {children}
      <MessageContainer messages={messages} onClose={removeMessage} />
    </MessageContext.Provider>
  );
};

// 使用消息Context的Hook
export const useMessage = () => {
  const context = useContext(MessageContext);
  if (!context) {
    throw new Error('useMessage must be used within a MessageProvider');
  }
  return context;
};

// 创建消息API
const createMessageApi = (addMessage: (config: MessageConfig) => void): MessageApi => {
  const api: MessageApi = {
    success: (content, duration, onClose) => {
      addMessage({ content, duration, onClose, type: 'success' });
    },
    error: (content, duration, onClose) => {
      addMessage({ content, duration, onClose, type: 'error' });
    },
    info: (content, duration, onClose) => {
      addMessage({ content, duration, onClose, type: 'info' });
    },
    warning: (content, duration, onClose) => {
      addMessage({ content, duration, onClose, type: 'warning' });
    },
    loading: (content, duration = 0, onClose) => {
      addMessage({ content, duration, onClose, type: 'loading' });
    },
    open: (config) => {
      addMessage(config);
    },
    destroy: (key) => {
      // 这个方法需要在全局实例中实现
      console.warn('destroy method should be called on global message instance');
    },
    config: (options) => {
      if (options.duration !== undefined) defaultConfig.duration = options.duration;
      if (options.top !== undefined) defaultConfig.top = options.top;
      if (options.maxCount !== undefined) defaultConfig.maxCount = options.maxCount;
    },
  };

  return api;
};

// 全局消息容器管理
class MessageManager {
  private container: HTMLDivElement | null = null;
  private root: Root | null = null;
  private messages: MessageInstance[] = [];
  private keyRef = 0;

  private ensureContainer() {
    if (!this.container) {
      this.container = document.createElement('div');
      this.container.className = 'antd-message-container';
      document.body.appendChild(this.container);
      this.root = createRoot(this.container);
    }
  }

  private render() {
    if (!this.root) return;
    
    this.root.render(
      <MessageContainer 
        messages={this.messages} 
        onClose={(key) => this.removeMessage(key)} 
      />
    );
  }

  addMessage(config: MessageConfig) {
    this.ensureContainer();
    
    const key = config.key || ++this.keyRef;
    
    const newMessage: MessageInstance = {
      key,
      content: config.content,
      duration: config.duration ?? defaultConfig.duration,
      type: config.type || 'info',
      className: config.className,
      style: config.style,
      onClose: config.onClose,
      timestamp: Date.now(),
    };

    // 如果有相同key的消息，替换它
    this.messages = this.messages.filter(msg => msg.key !== key);
    this.messages.push(newMessage);
    
    // 限制最大消息数量
    if (this.messages.length > defaultConfig.maxCount) {
      this.messages = this.messages.slice(-defaultConfig.maxCount);
    }
    
    this.render();
  }

  removeMessage(key: string | number) {
    this.messages = this.messages.filter(msg => msg.key !== key);
    this.render();
    
    // 如果没有消息了，清理容器
    if (this.messages.length === 0) {
      this.cleanup();
    }
  }

  clearMessages() {
    this.messages = [];
    this.cleanup();
  }

  private cleanup() {
    if (this.container && this.container.parentNode) {
      this.root?.unmount();
      this.container.parentNode.removeChild(this.container);
      this.container = null;
      this.root = null;
    }
  }
}

// 全局消息管理器实例
const globalMessageManager = new MessageManager();

// 全局消息API（完全对标antd）
const message: MessageApi = {
  success: (content, duration, onClose) => {
    globalMessageManager.addMessage({ content, duration, onClose, type: 'success' });
  },
  error: (content, duration, onClose) => {
    globalMessageManager.addMessage({ content, duration, onClose, type: 'error' });
  },
  info: (content, duration, onClose) => {
    globalMessageManager.addMessage({ content, duration, onClose, type: 'info' });
  },
  warning: (content, duration, onClose) => {
    globalMessageManager.addMessage({ content, duration, onClose, type: 'warning' });
  },
  loading: (content, duration = 0, onClose) => {
    globalMessageManager.addMessage({ content, duration, onClose, type: 'loading' });
  },
  open: (config) => {
    globalMessageManager.addMessage(config);
  },
  destroy: (key) => {
    if (key) {
      globalMessageManager.removeMessage(key);
    } else {
      globalMessageManager.clearMessages();
    }
  },
  config: (options) => {
    if (options.duration !== undefined) defaultConfig.duration = options.duration;
    if (options.top !== undefined) defaultConfig.top = options.top;
    if (options.maxCount !== undefined) defaultConfig.maxCount = options.maxCount;
  },
};

export default message;
export { message, createMessageApi }; 