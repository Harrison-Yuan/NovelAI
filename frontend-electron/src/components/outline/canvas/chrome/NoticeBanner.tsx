/**
 * 视图层 · 落盘下落那一条横幅
 *
 * 两句都是**真话**才画：
 * · `refused` = 这一次没写进去（调用方那句话**原样**端出来 —— 409 是"先刷新"、400 是"是哪一格"，
 *   话里有话，替用户改写它就是把线索抹掉）；
 * · `saved` = 这一次写进去了。
 *
 * ⚠️ 上一版只画 `refused`，那句"已写入"根本没地方显示 —— 一条永远看不见的读数就是一条零读者影子
 * （它甚至让人以为成功也被处理过了）。现在两种都画，成功那一句走 `aria-live`，
 * 用读屏软件的人也听得见"刚写进去了"。
 */
import { AlertTriangle, Check } from 'lucide-react'
import type { ReactNode } from 'react'

import type { CanvasNotice } from '../types.ts'

interface NoticeBannerProps {
  notice: CanvasNotice | null
  /** 调用方那块说明（本项目 = 那三句真话：没这份文件 / 读不出来 / 没格子放）画在上面，两者不抢同一行。 */
  header?: ReactNode
}

export function NoticeBanner({ notice, header }: NoticeBannerProps) {
  return (
    <>
      {header}
      {notice && (
        <div
          className={
            'oc-notice ' + (notice.kind === 'refused' ? 'oc-notice-refused' : 'oc-notice-saved')
          }
          aria-live="polite"
        >
          {notice.kind === 'refused' ? (
            <AlertTriangle className="oc-ic-sm" />
          ) : (
            <Check className="oc-ic-sm" />
          )}
          <span>{notice.text}</span>
        </div>
      )}
    </>
  )
}
