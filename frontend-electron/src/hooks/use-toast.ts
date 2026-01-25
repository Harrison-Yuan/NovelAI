import { message } from 'antd';

export interface Toast {
  title?: string;
  description?: string;
  variant?: 'default' | 'destructive';
}

export function useToast() {
  const [messageApi, contextHolder] = message.useMessage();

  const toast = ({ title, description, variant }: Toast) => {
    const content = description || title || '';
    
    if (variant === 'destructive') {
      messageApi.error(content);
    } else {
      messageApi.success(content);
    }
  };

  return { toast, contextHolder };
}

