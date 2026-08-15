/**
 * 圈子浮层抽屉（非模态）
 *
 * 圈子是"社区浏览 + 社交"场景，与创作工具（大纲/角色/矛盾…）的停靠面板不同，
 * 采用 FloatPanel 非模态浮层：不推挤编辑区，可边写作边刷帖子，可拖宽。
 */
import { CommunityPanel } from './CommunityPanel'
import { FloatPanel } from '@/components/panel/FloatPanel'

interface CommunityDrawerProps {
  onClose: () => void
}

export function CommunityDrawer({ onClose }: CommunityDrawerProps) {
  return (
    <FloatPanel
      onClose={onClose}
      storageKey="novel.communityWidth"
      defaultWidth={480}
      minWidth={360}
      maxWidth={640}
    >
      <CommunityPanel onClose={onClose} />
    </FloatPanel>
  )
}
