/**
 * 一次保存没成时，摊在作者眼前的那句话从哪儿来（上线清单 L0-5 第一格）。
 *
 * 背景不是假想：后端 `ChapterStore._backup` 在"旧版存不进版本库"时原先只留一条
 * `logger.warning` 就照常覆盖正文 —— 作者按 ⌘S、界面说存好了，先前那一版已经蒸发。
 * 现在后端改成当场拒（409 `reason=version_backup_failed`），但"拒"要真成立有个前提：
 * **作者得知道自己这次没写进去**。而两条保存通路（⌘S 与 3 秒防抖自动保存）原先
 * 都只 `console.error` 一句，那对作者等于不存在。
 *
 * 所以这个文件只做**搬运**：后端 `detail` 里那句话原样取出来，取不到才用调用方给的兜底。
 * 不在这里另写一句"保存失败，请重试" —— 那句既没回答作者此刻唯一关心的问题
 * （我写的字还在不在），又把 409 那种"照话做就能救回来"的指引抹平成一次盲目重试。
 * 同一句人话在后端只住一处（`project.py:_backup_refusal`），这里换了形状就等于第二套字。
 */

/** 后端 `detail` 的两种形状都要认：
 *  · 字符串 —— 我们自己写的那句中文（`"未打开项目"`）；
 *  · 结构体 —— `{reason, message, ...}`，此时**只许读 message**：
 *    把整个对象当文字显示就是 `[object Object]`，而 `reason` 是代码名，不该上屏。 */
function detailOf(err: unknown): unknown {
  return (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
}

function nonEmpty(value: unknown): string | null {
  return typeof value === 'string' && value.trim() ? value : null
}

/**
 * 取这次保存失败要说给作者的那句话。
 *
 * @param err  axios 抛出的错误（也可能是 undefined / 普通 Error，都不许炸）
 * @param fallback 后端没给人话时用的兜底，由调用方给（它才知道是哪一次动作失败的）
 */
export function saveRejectionText(err: unknown, fallback: string): string {
  const detail = detailOf(err)
  const asText = nonEmpty(detail)
  if (asText) return asText

  const message = nonEmpty((detail as { message?: unknown } | undefined)?.message)
  if (message) return message

  return fallback
}
