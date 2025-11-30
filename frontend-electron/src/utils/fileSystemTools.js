/**
 * 文件系统工具 - 通过 Electron IPC 安全地操作本地文件
 *
 * 这些工具可以被 Agent 调用，用于创建章节、保存草稿等
 */
export class FileSystemTools {
    static get api() {
        if (typeof window !== 'undefined' && window.electronAPI) {
            return window.electronAPI.file;
        }
        throw new Error('Electron API not available');
    }
    /**
     * 创建新章节文件
     */
    static async createChapter(options) {
        const filename = `${options.novelTitle}_第${options.chapterNumber}章_${options.chapterTitle}.txt`;
        return await this.api.create({
            filename,
            content: options.content,
            needConfirm: options.needConfirm ?? true,
        });
    }
    /**
     * 保存草稿
     */
    static async saveDraft(options) {
        const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
        const filename = `draft_${options.title}_${timestamp}.txt`;
        return await this.api.create({
            filename,
            content: options.content,
            needConfirm: false, // 草稿自动保存到用户目录
        });
    }
    /**
     * 导出小说到文件
     */
    static async exportNovel(options) {
        const format = options.format || 'txt';
        const filename = `${options.novelTitle}.${format}`;
        // 组合所有章节
        let content = `${options.novelTitle}\n${'='.repeat(50)}\n\n`;
        for (const chapter of options.chapters) {
            if (format === 'md') {
                content += `# 第${chapter.number}章 ${chapter.title}\n\n`;
                content += `${chapter.content}\n\n---\n\n`;
            }
            else {
                content += `第${chapter.number}章 ${chapter.title}\n\n`;
                content += `${chapter.content}\n\n${'─'.repeat(50)}\n\n`;
            }
        }
        return await this.api.create({
            filename,
            content,
            needConfirm: true,
        });
    }
    /**
     * 读取文件内容
     */
    static async readFile(filePath) {
        return await this.api.read({ filePath });
    }
    /**
     * 更新文件内容
     */
    static async updateFile(filePath, content) {
        return await this.api.update({ filePath, content });
    }
    /**
     * 列出所有草稿
     */
    static async listDrafts() {
        return await this.api.list();
    }
}
/**
 * Agent 工具注册 - 将文件操作注册为 Agent 可调用的工具
 */
export const fileSystemAgentTools = {
    create_chapter: {
        name: 'create_chapter',
        description: '创建新的小说章节文件',
        parameters: {
            novelTitle: { type: 'string', description: '小说标题' },
            chapterNumber: { type: 'number', description: '章节号' },
            chapterTitle: { type: 'string', description: '章节标题' },
            content: { type: 'string', description: '章节内容' },
        },
        execute: async (params) => {
            return await FileSystemTools.createChapter(params);
        },
    },
    save_draft: {
        name: 'save_draft',
        description: '保存草稿到本地',
        parameters: {
            title: { type: 'string', description: '草稿标题' },
            content: { type: 'string', description: '草稿内容' },
        },
        execute: async (params) => {
            return await FileSystemTools.saveDraft(params);
        },
    },
    export_novel: {
        name: 'export_novel',
        description: '将完整小说导出为文件',
        parameters: {
            novelTitle: { type: 'string', description: '小说标题' },
            chapters: { type: 'array', description: '章节列表' },
            format: { type: 'string', description: '格式: txt 或 md', default: 'txt' },
        },
        execute: async (params) => {
            return await FileSystemTools.exportNovel(params);
        },
    },
};
