import { useCallback } from 'react';
import { toast as host } from '@/stores/toast.store';
import type { ToastType } from '@/stores/toast.store';

export interface Toast {
  title?: string;
  description?: string;
  variant?: 'default' | 'destructive';
}

/**
 * 把组件那一侧的 `{ title, description, variant }` 翻成宿主收得下的那一句。
 *
 * ⚠️ 这里**不再用** `antd` 的 `message.useMessage()`：那个 hook 返回的 `contextHolder`
 * 必须被渲染进树，`messageApi` 才会真的画东西，而全仓没有任何一处渲染它
 * （三个调用方都只解构 `{ toast }`，`main.tsx` 与 `App.tsx` 挂的是下面这一只
 * `ToastContainer`）。结果是这条路上的提示**一个字都不上屏**：按了发送没反应、
 * 屏幕上没有任何一句话解释为什么没反应。
 *
 * 本应用真正挂着的主机是 `components/ui/toast.tsx` 的 `ToastContainer`（两扇窗口都挂了），
 * 所以这里把它当唯一出口。两句话必须分得开：
 * · `title` 说的是"哪件事"，`description` 说的是"下一步做什么"，两句都要让作者读到 ——
 *   合成一句时丢掉 `description`，等于把"先回到那条对话把它停下"那句指引扔了。
 * · `destructive` 走错误色（作者刚做的一次动作没成）。
 *
 * ⚠️ 非 `destructive` 走 **info 而不是 success**：这一档今天实际装着的是
 * 「请先选择作品」「模型暂不可用」「另一条对话正在运行」这些**拒绝**，
 * 还有「已取消」「关于这段对话」这些**中性通报**，只有「任务完成」勉强算成功。
 * 把它们统一画成绿色对勾，等于对着一次拒绝说"做好了"——那是换了一个更好看的宿主
 * 来讲同一类假话。要区分成功，得让调用方明说，不在这里猜。
 */
function toHost(message: string, type: ToastType, duration?: number) {
  return host[type](message, duration);
}

/**
 * ⚠️ `toast` 的身份必须稳定：它会被放进 useCallback / useEffect 的依赖里。
 * 此前它每次渲染都是新闭包，JobsStrip 的轮询链就因此炸成请求风暴——
 * `apply = useCallback(..., [toast])` 每渲染换一次身份 → `useEffect(..., [apply])`
 * 每渲染重挂载一次 → 每次重挂载立刻发一次 /api/jobs → 回包 setJobs 又是一次渲染。
 * 现在它只关在一个模块级函数上，身份与 antd 那把 useMemo 出来的 messageApi 同寿。
 */
export function useToast() {
  const toast = useCallback(({ title, description, variant }: Toast) => {
    const titleText = (title || '').trim();
    const detail = (description || '').trim();
    const message = titleText && detail ? `${titleText}：${detail}` : titleText || detail;
    if (!message) return;

    toHost(message, variant === 'destructive' ? 'error' : 'info');
  }, []);

  /** 兼容旧签名：调用方曾经被鼓励渲染它，今天没有那一样东西要渲染了。 */
  return { toast, contextHolder: null };
}
