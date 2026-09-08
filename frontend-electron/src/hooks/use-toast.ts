import { useCallback } from 'react';
import { message } from 'antd';

export interface Toast {
  title?: string;
  description?: string;
  variant?: 'default' | 'destructive';
}

/**
 * ⚠️ `toast` 的身份必须稳定：它会被放进 useCallback / useEffect 的依赖里。
 * 此前它每次渲染都是新闭包，JobsStrip 的轮询链就因此炸成请求风暴——
 * `apply = useCallback(..., [toast])` 每渲染换一次身份 → `useEffect(..., [apply])`
 * 每渲染重挂载一次 → 每次重挂载立刻发一次 /api/jobs → 回包 setJobs 又是一次渲染。
 * antd 的 messageApi 本身是 useMemo(() => ..., []) 出来的，keyed 在它上面就是稳定的。
 */
export function useToast() {
  const [messageApi, contextHolder] = message.useMessage();

  const toast = useCallback(({ title, description, variant }: Toast) => {
    const content = description || title || '';

    if (variant === 'destructive') {
      messageApi.error(content);
    } else {
      messageApi.success(content);
    }
  }, [messageApi]);

  return { toast, contextHolder };
}
