/**
 * 命令式弹窗系统（统一设计标准）
 * 替代原生 alert/confirm/prompt，样式遵循 DESIGN_STANDARD tokens
 * 用法：
 *   await confirmDialog({ title: '删除确认', message: '确定删除？', danger: true })
 *   const title = await promptDialog({ title: '新建篇章', placeholder: '篇章标题' })
 *   await messageDialog({ title: '提示', message: '已完成' })
 */
import { create } from 'zustand'
import { useEffect, useRef, useState } from 'react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

type DialogKind = 'confirm' | 'prompt' | 'message'
type DialogType = 'default' | 'danger'

interface FeedbackDialog {
  id: string
  kind: DialogKind
  title: string
  message?: string
  type?: DialogType
  defaultValue?: string
  placeholder?: string
  confirmText?: string
  cancelText?: string
  resolve: (value: unknown) => void
}

interface FeedbackState {
  dialogs: FeedbackDialog[]
  push: (dialog: FeedbackDialog) => void
  remove: (id: string) => void
}

export const useFeedbackStore = create<FeedbackState>((set) => ({
  dialogs: [],
  push: (dialog) => set((s) => ({ dialogs: [...s.dialogs, dialog] })),
  remove: (id) => set((s) => ({ dialogs: s.dialogs.filter((d) => d.id !== id) })),
}))

let dialogSeq = 0
const nextId = () => `feedback-${Date.now()}-${dialogSeq++}`

/** 确认弹窗：返回是否确认 */
export function confirmDialog(opts: {
  title: string
  message?: string
  danger?: boolean
  confirmText?: string
  cancelText?: string
}): Promise<boolean> {
  return new Promise((resolve) => {
    const id = nextId()
    useFeedbackStore.getState().push({
      id,
      kind: 'confirm',
      title: opts.title,
      message: opts.message,
      type: opts.danger ? 'danger' : 'default',
      confirmText: opts.confirmText,
      cancelText: opts.cancelText,
      resolve: (v) => resolve(!!v),
    })
  })
}

/** 输入弹窗：确认返回输入值（未输入为空串），取消返回 null */
export function promptDialog(opts: {
  title: string
  message?: string
  defaultValue?: string
  placeholder?: string
  confirmText?: string
  cancelText?: string
}): Promise<string | null> {
  return new Promise((resolve) => {
    const id = nextId()
    useFeedbackStore.getState().push({
      id,
      kind: 'prompt',
      title: opts.title,
      message: opts.message,
      defaultValue: opts.defaultValue,
      placeholder: opts.placeholder,
      confirmText: opts.confirmText,
      cancelText: opts.cancelText,
      resolve: (v) => resolve(v as string | null),
    })
  })
}

/** 消息弹窗：点确定/关闭后 resolve */
export function messageDialog(opts: {
  title: string
  message?: string
  type?: DialogType
  confirmText?: string
}): Promise<void> {
  return new Promise((resolve) => {
    const id = nextId()
    useFeedbackStore.getState().push({
      id,
      kind: 'message',
      title: opts.title,
      message: opts.message,
      type: opts.type,
      confirmText: opts.confirmText,
      resolve: () => resolve(),
    })
  })
}

function FeedbackDialogItem({ dialog }: { dialog: FeedbackDialog }) {
  const remove = useFeedbackStore((s) => s.remove)
  const [value, setValue] = useState(dialog.defaultValue ?? '')
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (dialog.kind === 'prompt') {
      const t = setTimeout(() => {
        inputRef.current?.focus()
        inputRef.current?.select()
      }, 60)
      return () => clearTimeout(t)
    }
  }, [dialog.kind])

  const close = (result: unknown) => {
    remove(dialog.id)
    dialog.resolve(result)
  }

  const confirm = () => {
    if (dialog.kind === 'prompt') close(value)
    else close(true)
  }

  const cancel = () => {
    if (dialog.kind === 'prompt') close(null)
    else if (dialog.kind === 'confirm') close(false)
    else close(undefined)
  }

  const danger = dialog.type === 'danger'

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) cancel()
      }}
    >
      <DialogContent className="max-w-sm">
        <DialogHeader>
          <DialogTitle>{dialog.title}</DialogTitle>
          {dialog.message && <DialogDescription className="whitespace-pre-wrap">{dialog.message}</DialogDescription>}
        </DialogHeader>

        {dialog.kind === 'prompt' && (
          <Input
            ref={inputRef}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder={dialog.placeholder}
            onKeyDown={(e) => {
              // IME 组合态按 Enter 是上屏候选词，不触发提交
              if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                e.preventDefault()
                confirm()
              }
            }}
          />
        )}

        <DialogFooter className="sm:space-x-2">
          {dialog.kind !== 'message' && (
            <Button variant="ghost" onClick={cancel}>
              {dialog.cancelText || '取消'}
            </Button>
          )}
          <Button
            variant={danger ? 'destructive' : 'default'}
            className={danger ? undefined : 'bg-brand-gradient text-on-brand hover:opacity-90 border-0 shadow-apple'}
            onClick={confirm}
          >
            {dialog.confirmText || (dialog.kind === 'message' ? '知道了' : '确定')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** 全局挂载：渲染所有命令式弹窗（放在 App 根部） */
export function FeedbackHost() {
  const dialogs = useFeedbackStore((s) => s.dialogs)
  return (
    <>
      {dialogs.map((d) => (
        <FeedbackDialogItem key={d.id} dialog={d} />
      ))}
    </>
  )
}
