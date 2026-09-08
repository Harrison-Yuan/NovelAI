/**
 * 「一条没送出去的话」与「作者此刻输入框里的内容」怎么共处 —— 纯函数，React 进不来。
 *
 * 背景：发送时输入框是立刻清空的（那句话由后端写进事件流、再由投影带回来，
 * 前端不自己画气泡）。所以一旦请求根本没到服务端（连接被拒 / 499 / 后端重启空窗挂到超时），
 * 那句话就只剩作者手里这一份 —— 不退回输入框等于悄悄吞掉它。
 *
 * 唯一的取舍是「作者已经另起一句在打了」：这时把上一条塞回去会吃掉刚打的字，
 * 那是拿一个已知的丢失换一个更贵的丢失。所以这种情况只喊不改。
 */

export type UnsentPlan =
  /** 输入框空着（或只有空白）：把原文放回输入框，作者可以直接重发 */
  | { kind: 'restore'; text: string }
  /** 输入框里已经有新的一句：一个字都不许盖，只能另外说一声 */
  | { kind: 'keep' }

export function planUnsentRestore(currentInput: string, unsent: string): UnsentPlan {
  if (currentInput.trim()) return { kind: 'keep' }
  return { kind: 'restore', text: unsent }
}

/**
 * 这一轮该不该按「没送出去」处理。
 *
 * 判据只有一个：**一帧都没收到**。
 * 收到过帧的属于「跑到一半断了」—— 后端还在写那条流，把原文退回去只会诱导作者
 * 再发一遍，让同一句话长出两轮。
 */
export function isUnsentFailure(gotFirstFrame: boolean): boolean {
  return !gotFirstFrame
}
