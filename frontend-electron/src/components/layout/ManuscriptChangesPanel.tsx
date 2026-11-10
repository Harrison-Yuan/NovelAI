/**
 * 左侧栏「稿件改动」面板 —— 全书那一本"哪些笔还没处置、最近动过哪几章"的账。
 *
 * 为什么作者需要它：AI 改已有章节是**当场落盘**的，落盘的同时登记一条未处置改动。
 * 这本账不是"还悬在门外等写入"的清单，而是**每一笔**改动的必经出口 —— 作者不打开
 * 那一章，就不知道自己读到的那几段已经是 AI 的版本了；收下还是退回，也只有对着
 * 正文里那一处才能判断。这一格给的是"哪几章有这样的账、各几处"的入口。
 *
 * 计数一律以后端为准：pending_hunks 与读侧注解、正文里那套内联审阅同出一个函数，
 * 前端不另算一遍 —— 两套算法迟早数出两个数，而作者信的是他看见的那个。
 * （键名仍叫 `pending_*`：那是后端契约，含义已经换成"未处置"。）
 *
 * 面板刻意不做"一键处理全部"：一处改动要不要，只有对着那一段的作者能判断；
 * 批量出口在编辑器顶部那条操作条上，射程是"当前这一章"。
 *
 * 展开区里还有**第二栏**（「最近动过的地基文件」）：AI 对大纲/角色/矛盾/伏笔/设定/手稿
 * 那些非正文物件的改动，按时间窗（`recent_days`）跨会话聚合。那一栏是**纯只读**的 ——
 * 没有待审、没有角标、没有按钮，也**不进** `pending_hunks_total`：它买到的只有"跨轮回看"。
 * 为什么只做这一件事、三件相邻的事为什么刻意不做，写在下面渲染处的那段注释与后端
 * `app/services/world_bible/changes.py::describe_recent_asset_changes` 的函数头上。
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { ChevronDown, ChevronRight, GitCommitHorizontal } from 'lucide-react'
import { projectApi, type ChapterChangesOverview } from '@/api/project.api'
import { useNovelStore } from '@/stores/novel.store'
import { useProposalStore } from '@/stores/proposal.store'
import { cn } from '@/lib/utils'

function relativeTime(iso: string): string {
  const then = new Date(iso).getTime()
  if (!Number.isFinite(then)) return ''
  const mins = Math.floor((Date.now() - then) / 60000)
  if (mins < 1) return '刚刚'
  if (mins < 60) return `${mins} 分钟前`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours} 小时前`
  return `${Math.floor(hours / 24)} 天前`
}

export function ManuscriptChangesPanel() {
  const { currentNovel, currentChapter, openChapter, lastOpenedProjectPath } = useNovelStore()
  const [open, setOpen] = useState(false)
  const [data, setData] = useState<ChapterChangesOverview | null>(null)
  // 拉不到就当没有：这本账是提示性的，绝不该为它拦住写作，也不该弹错误打扰作者
  const [failed, setFailed] = useState(false)

  // 只认最后一次请求的返回：换作品时旧作品的账晚到会盖成新作品的数字
  const seqRef = useRef(0)

  const load = useCallback(async () => {
    const seq = ++seqRef.current
    try {
      const res = await projectApi.getChapterChanges()
      if (seq !== seqRef.current) return
      setData(res)
      setFailed(false)
    } catch (error) {
      if (seq !== seqRef.current) return
      console.error('[changes] 读取全书改动失败:', error)
      setData(null)
      setFailed(true)
    }
  }, [])

  // 换作品 / 增删章节后刷新；换章也刷 —— 作者多半是在某一章里把这些改动处理完的
  useEffect(() => {
    if (!lastOpenedProjectPath) {
      setData(null)
      return
    }
    void load()
  }, [lastOpenedProjectPath, currentNovel?.chapters.length, currentChapter?.id, load])

  // 本章未处置处数一变（作者在正文里点了收下/退回），全书这本账就旧了 → 重取。
  // 不这么接就得为它发明一套事件：store 里已经有这份真相，直接看它。
  const pendingHere = useProposalStore((s) => s.proposals.reduce((n, p) => n + p.hunks.length, 0))
  const prevPendingRef = useRef<number | null>(null)
  useEffect(() => {
    const prev = prevPendingRef.current
    prevPendingRef.current = pendingHere
    // 首帧不取（上面的换作品/换章已经取过），数字没变也不取
    if (prev === null || prev === pendingHere || !lastOpenedProjectPath) return
    void load()
  }, [pendingHere, lastOpenedProjectPath, load])

  const chapters = data?.chapters || []
  const total = data?.pending_hunks_total || 0
  // 地基文件那一栏：`undefined`（旧后端不返回这个字段）与 `[]`（读过了，真的没动过）
  // 是两件事 —— 前者整块不显示，后者说一句人话。不许在这里 `|| []` 把两者并成一格，
  // 那等于替旧后端说"最近没动过"，而它根本没说这句话。
  const assets = data?.assets

  return (
    <div className="border-b flex-shrink-0">
      <button
        onClick={() => {
          const next = !open
          setOpen(next)
          if (next) void load() // 展开即重取：顶栏处理完的改动，不该在这里还挂着旧数
        }}
        title={
          total
            ? `${chapters.length} 章共有 ${total} 处未处置改动 —— 打开那一章，逐处「收下」或「退回」`
            : '稿件改动：没有未处置的改动'
        }
        className="w-full flex items-center gap-2 px-3 py-2 text-[13px] transition-colors hover:bg-accent"
      >
        {open ? (
          <ChevronDown className="h-3.5 w-3.5 flex-shrink-0 text-muted-foreground" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 flex-shrink-0 text-muted-foreground" />
        )}
        <GitCommitHorizontal className="h-3.5 w-3.5 flex-shrink-0 text-muted-foreground" />
        <span className="flex-1 text-left">稿件改动</span>
        {/* 琥珀角标 = 全书还悬着几处；0 就不显示，常驻的 0 只是噪声 */}
        {total > 0 && (
          <span className="min-w-[16px] h-4 px-1 rounded-full bg-warning text-[10px] leading-4 text-on-brand text-center tabular-nums">
            {total > 99 ? '99+' : total}
          </span>
        )}
      </button>

      {open && (
        <div className="max-h-40 overflow-y-auto pb-1">
          {failed && (
            <div className="px-3 py-2 text-xs text-muted-foreground">暂时读不到改动账目</div>
          )}
          {!failed && !chapters.length && (
            <div className="px-3 py-2 text-xs text-muted-foreground">
              没有未处置的改动，最近也没改过哪一章
            </div>
          )}
          {chapters.map((ch) => (
            <button
              key={ch.chapter_id}
              onClick={() => openChapter(ch.chapter_id)}
              className={cn(
                'w-full flex items-center gap-2 px-3 py-1.5 text-left text-[13px] transition-colors hover:bg-accent',
                currentChapter?.id === ch.chapter_id && 'bg-accent'
              )}
            >
              <span className="w-8 flex-shrink-0 text-right text-xs font-semibold tabular-nums text-muted-foreground/60">
                {ch.order}
              </span>
              <span className="flex-1 truncate">{ch.title}</span>
              {ch.pending_hunks > 0 ? (
                <span className="flex-shrink-0 text-[11px] text-warning tabular-nums">
                  {ch.pending_hunks} 处未处置
                </span>
              ) : (
                // ⚠️ 这一支刻意**不带主语**（不写"AI 改过"也不写"你改过"）：
                // GET /chapters/changes 只交一个 mtime，作者的手改与 AI 的落盘在它身上
                // 同形。响应里没有归属这一档，前端就不许造第二套判据去猜是谁 ——
                // 宁可只说"改过"，也不给作者一个编出来的主语。
                <span
                  className="flex-shrink-0 text-[11px] text-muted-foreground"
                  title={`最后修改：${ch.updated_at}（这一份账不区分是人改的还是 AI 改的）`}
                >
                  {relativeTime(ch.updated_at)}改过
                </span>
              )}
            </button>
          ))}

          {/* ── 最近动过的地基文件（只读的一栏）──────────────────────────────
              AI 对大纲/角色/矛盾/伏笔/设定/世界圣经手稿的改动。三件相邻的事刻意**不做**
              （作者的定形，不是漏做）：不拦（这些是结构化 json，AI 在一轮里要反复读它，
              扣着不写会让它读到旧设定）、不记已读未读（所以这一栏**不许有角标**：红点式
              提示已被证明会变成没人看的噪声，窗口用"最近 N 天"代替游标）、不整体撤回
              （退一条设定会牵出"要不要连带退掉基于它写的正文"那个未定形的问题）。
              于是这一栏买到的只有一件事：**跨轮回看**。
              折叠标题那个琥珀角标仍只数 `pending_hunks_total`：那一格是"等你逐处收下或
              退回的处数"，把不需要处置的条数加进去，那个数字就变成谎话。
              取数只走上面那个 `load()`（展开、换作品、换章、本章处置数变化），没有轮询 ——
              它读的是跨会话的事件流，成本上界写在后端函数头上（按文件 mtime 整条筛掉旧会话）。 */}
          {assets !== undefined && (
            <div className="mt-1 border-t border-line-1">
              {assets.length ? (
                <>
                  <div className="px-3 pb-1 pt-1.5 text-[11px] text-muted-foreground">
                    最近动过的地基文件
                  </div>
                  {assets.map((a) => (
                    <div
                      key={a.path}
                      className="flex items-center gap-2 px-3 py-1 text-left text-[13px]"
                      title={`${a.path}（改动已经生效；这一栏只给看，没有可处置的东西）`}
                    >
                      <span className="flex-1 truncate">{a.label}</span>
                      <span className="flex-shrink-0 text-[11px] tabular-nums text-muted-foreground">
                        {a.writes} 处
                      </span>
                      <span className="flex-shrink-0 text-[11px] text-muted-foreground">
                        {relativeTime(a.last_at)}
                      </span>
                    </div>
                  ))}
                </>
              ) : (
                <div className="px-3 py-2 text-xs text-muted-foreground">
                  最近 AI 没动过地基文件
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
