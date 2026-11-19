/**
 * 模型清单怎么问（L0-2 b1 的取数时序 + b2 的「关掉弹窗就重问」）。
 *
 * 之所以从 `ChatPanel` 里提出来：用它的人有两个，而版面完全不同——
 *   - `ChatPanel`：AI 面板底下那一行说明 + 模型下拉；**它只在有作品时才挂载**；
 *   - `EmptyEditor`：作者**第一次打开应用**看到的那一屏（还没有作品）。
 * 第二个入口是 b2 补的。判据与措辞都只有一份（后端 + `lib/modelCatalog`），两处各写一遍
 * 「拉取 + 弹窗关闭后重问」的时序，长出的是两份可能不同步的行为——而这类时序坏了不报错，
 * 只是那一行提示停在已经配好 key 的屏幕上。
 *
 * 这里**不判可用性、不写文案**：组装成界面形状的工作全在 `pickerFor` / `needsModelKeySetup`。
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { modelCatalogApi } from '@/api/model-catalog.api'
import { pickerFor, needsModelKeySetup, type InventoryAnswer } from '@/lib/modelCatalog'
import { useModelKeyDialogStore } from '@/stores/modelKeyDialog.store'

/**
 * `selectedModel` 是作者上一次选的那个别名（没有就传 null）——本屏不替他挑默认项，
 * 默认值的产地在后端那一份答复里。
 */
export function useModelInventory(selectedModel: string | null) {
  const [inventory, setInventory] = useState<InventoryAnswer | null>(null)

  const reload = useCallback(async () => {
    try {
      setInventory(await modelCatalogApi.getInventory())
    } catch (error) {
      // 本机后端没答上（还在启动，或这条路没挂）。**留着上一份答案**：一次抖动不该把
      // 已经确认过的东西抹成"不知道"。第一次就失败时 `inventory` 还是 null，那一行说实话。
      console.warn('⚠️ 模型清单没问到:', error instanceof Error ? error.message : error)
    }
  }, [])

  useEffect(() => {
    void reload()
  }, [reload])

  const picker = pickerFor(inventory, selectedModel)
  // 「去配置」那颗按钮：作者在这一屏看到"还没有配置模型 key"，同一屏就该有下一步（b2）
  const needsKey = needsModelKeySetup(inventory)

  const keyDialogOpen = useModelKeyDialogStore((s) => s.open)
  const wasOpenRef = useRef(false)
  // 关掉弹窗就重新问一次清单：后端读的是那份配置文件（不花钱、不出网），而作者刚在里面
  // 粘完 key——不重问的话，这句话会继续挂在**他刚配好的那一屏**上，读起来像没生效。
  useEffect(() => {
    if (wasOpenRef.current && !keyDialogOpen) void reload()
    wasOpenRef.current = keyDialogOpen
  }, [keyDialogOpen, reload])

  return { picker, needsKey, reload }
}
