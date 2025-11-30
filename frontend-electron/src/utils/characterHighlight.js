/**
 * 角色高亮工具函数
 * 前端动态高亮方案：根据角色列表动态添加高亮标记
 */
/**
 * 为编辑器内容动态添加角色高亮
 * 使用 TipTap 的 transaction API 遍历文档节点
 * @param editor TipTap 编辑器实例
 * @param characters 角色列表
 */
export function applyCharacterHighlights(editor, characters) {
    if (!editor || !characters || characters.length === 0) {
        return;
    }
    try {
        const { state, view } = editor;
        const { doc } = state;
        let tr = state.tr;
        let markCount = 0;
        // 遍历文档查找角色名称
        doc.descendants((node, pos) => {
            if (!node.isText || !node.text)
                return;
            characters.forEach(character => {
                const text = node.text;
                let index = 0;
                while (index < text.length) {
                    const foundIndex = text.indexOf(character.name, index);
                    if (foundIndex === -1)
                        break;
                    const from = pos + foundIndex;
                    const to = from + character.name.length;
                    // 添加 characterHighlight mark
                    tr = tr.addMark(from, to, editor.schema.marks.characterHighlight.create({
                        characterId: character.id,
                        characterName: character.name,
                    }));
                    markCount++;
                    index = foundIndex + character.name.length;
                }
            });
        });
        // 应用变更（添加 meta 标记，表明这是程序操作）
        if (tr.docChanged) {
            view.dispatch(tr.setMeta('preventSave', true));
        }
    }
    catch (error) {
        console.error('❌ 高亮失败:', error);
    }
}
/**
 * 清除编辑器中的所有角色高亮
 * 使用 transaction API 避免改变光标位置
 * @param editor TipTap 编辑器实例
 */
export function clearCharacterHighlights(editor) {
    if (!editor) {
        return;
    }
    try {
        const { state, view } = editor;
        const { doc } = state;
        let tr = state.tr;
        // 遍历文档移除所有 characterHighlight mark
        doc.descendants((node, pos) => {
            if (!node.isText)
                return;
            const from = pos;
            const to = pos + node.nodeSize;
            tr = tr.removeMark(from, to, editor.schema.marks.characterHighlight);
        });
        // 应用变更（添加 meta 标记，表明这是程序操作）
        if (tr.docChanged) {
            view.dispatch(tr.setMeta('preventSave', true));
        }
    }
    catch (error) {
        console.error('❌ 清除高亮失败:', error);
    }
}
/**
 * 更新编辑器的角色高亮
 * 先清除旧的高亮，再应用新的高亮
 * @param editor TipTap 编辑器实例
 * @param characters 角色列表
 */
export function updateCharacterHighlights(editor, characters) {
    if (!editor) {
        return;
    }
    // 清除旧的高亮
    clearCharacterHighlights(editor);
    // 应用新的高亮
    applyCharacterHighlights(editor, characters);
}
