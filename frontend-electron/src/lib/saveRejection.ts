/**
 * 一次保存没成时，摊在作者眼前的那句话从哪儿来（上线清单 L0-5 第一格）。
 *
 * 背景不是假想：后端 `ChapterStore._backup` 在"旧版存不进版本库"时原先只留一条
 * `logger.warning` 就照常覆盖正文 —— 作者按 ⌘S、界面说存好了，先前那一版已经蒸发。
 * 现在后端改成当场拒（409 `reason=version_backup_failed`），但"拒"要真成立有个前提：
 * **作者得知道自己这次没写进去**。而两条保存通路（⌘S 与 3 秒防抖自动保存）原先
 * 都只 `console.error` 一句，那对作者等于不存在。
 *
 * 所以这个文件只做**搬运**：后端写给人看的那一句原样取出来，取不到才用调用方给的兜底。
 * 不在这里另写一句"保存失败，请重试" —— 那句既没回答作者此刻唯一关心的问题
 * （我写的字还在不在），又把 409 那种"照话做就能救回来"的指引抹平成一次盲目重试。
 * 同一句人话在后端只住一处（`project.py:_backup_refusal`），这里换了形状就等于第二套字。
 *
 * ⚠️ 读的是哪个键，是量出来的不是猜的（2026-10-22）：全仓 HTTP 异常都过
 * `app/core/exceptions.py::http_exception_handler`，它把响应整成
 * `{success, code, message, data}` —— **响应里根本没有 `detail` 这个键**
 * （`detail` 是端点内部那个中间对象，出了处理器就不存在了）。
 * 这一版之前这里读的是 `response.data.detail`，于是它**永远**落进兜底句：
 * `_backup_refusal_text` 特意分开的两种被拒（"腾出空间再来" vs "先整体备份、别再按 ⌘S"）
 * 一次也没到过作者眼前，而本文件的测试当时正拿一个"假装有 detail"的形状自证为绿。
 * 判据要打在真正送达客户端的那一份上（同 `tests/test_entitlement_gate.py::denied_text`）。
 */

/** 送达客户端的那一份里，能给作者读的那一句在 `message`。 */
function messageOf(err: unknown): unknown {
  return (err as { response?: { data?: { message?: unknown } } })?.response?.data?.message
}

/** 结构化附注（`reason` 这类代码名）在 `data.data`，与 `message` 分家，界面不许念它。 */
function reasonOf(err: unknown): unknown {
  return (err as { response?: { data?: { data?: { reason?: unknown } } } })?.response?.data?.data
    ?.reason
}

function nonEmpty(value: unknown): string | null {
  return typeof value === 'string' && value.trim() ? value : null
}

/**
 * 这次保存是被「磁盘已经不是你所依据的那一版」拦下来的吗？
 *
 * 必须与 `version_backup_failed` 分开放：那一种"再试一次"多半能成（腾出磁盘即可），
 * 这一种**再试一万次也不会成** —— 它要的是作者做一次选择（追平磁盘 / 明说要用自己这份覆盖），
 * 不是又一次点击保存。混为一谈的后果有具体形状：3 秒防抖会撞同一堵墙撞到你把提示关掉。
 */
export function isExternalModification(err: unknown): boolean {
  return reasonOf(err) === 'external_modification'
}

/**
 * 取这次保存失败要说给作者的那句话。
 *
 * @param err  axios 抛出的错误（也可能是 undefined / 普通 Error，都不许炸）
 * @param fallback 后端没给人话时用的兜底，由调用方给（它才知道是哪一次动作失败的）
 */
export function saveRejectionText(err: unknown, fallback: string): string {
  // `data.reason` 那一族代码名**不许**在这里变成屏幕上的字：客户端要分支请读它，
  // 要说话请说 message。两者混用的代价本仓量过一次（dict repr 直接上了屏）。
  return nonEmpty(messageOf(err)) ?? fallback
}
