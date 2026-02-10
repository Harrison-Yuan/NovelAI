/**
 * 前端 SSE 事件处理 - 新架构
 * 
 * 统一的事件监听和处理逻辑，替代旧的分散式事件监听。
 */

// ==================== 类型定义 ====================

/**
 * SSE 事件统一格式
 */
interface SSEEvent {
  type: 'status' | 'thought' | 'stream' | 'artifact' | 'interrupt' | 'error' | 'complete';
  agent: 'Supervisor' | 'Ghostwriter' | 'LoreKeeper' | 'Architect' | 'Polisher';
  content: string;
  metadata?: {
    // status 元数据
    progress?: number;
    phase?: string;
    node_id?: string;
    
    // thought 元数据
    step_name?: string;
    is_streaming?: boolean;
    tool_name?: string;
    
    // stream 元数据
    chunk_id?: string;
    is_final?: boolean;
    word_count?: number;
    
    // artifact 元数据
    artifact_type?: 'outline' | 'character' | 'worldview' | 'chapter';
    artifact_id?: string;
    format?: 'json' | 'markdown' | 'text';
    
    // interrupt 元数据
    reason?: string;
    requires_input?: boolean;
    options?: Array<{id: string; label: string; description?: string}>;
    
    // error 元数据
    error_type?: string;
    traceback?: string;
    
    // complete 元数据
    success?: boolean;
    summary?: string;
  };
  timestamp: string;
}

/**
 * Agent 图标映射
 */
const AGENT_ICONS: Record<SSEEvent['agent'], string> = {
  'Supervisor': '🤵',
  'Ghostwriter': '✍️',
  'LoreKeeper': '📚',
  'Architect': '🏗️',
  'Polisher': '✨'
};

/**
 * Agent 颜色映射
 */
const AGENT_COLORS: Record<SSEEvent['agent'], string> = {
  'Supervisor': '#3b82f6',  // blue
  'Ghostwriter': '#8b5cf6',  // purple
  'LoreKeeper': '#10b981',   // green
  'Architect': '#f59e0b',    // amber
  'Polisher': '#ec4899'      // pink
};

// ==================== SSE 连接管理 ====================

/**
 * SSE 连接管理器
 */
class SSEConnectionManager {
  private eventSource: EventSource | null = null;
  private handlers: Map<string, (event: SSEEvent) => void> = new Map();
  
  /**
   * 连接到 SSE 端点
   */
  connect(url: string): void {
    if (this.eventSource) {
      this.disconnect();
    }
    
    this.eventSource = new EventSource(url);
    
    // 监听所有事件类型
    const eventTypes: SSEEvent['type'][] = [
      'status', 'thought', 'stream', 'artifact', 'interrupt', 'error', 'complete'
    ];
    
    eventTypes.forEach(type => {
      this.eventSource!.addEventListener(type, (e: MessageEvent) => {
        try {
          const event: SSEEvent = JSON.parse(e.data);
          this.handleEvent(event);
        } catch (error) {
          console.error(`[SSE] 解析事件失败 (${type}):`, error);
        }
      });
    });
    
    // 连接错误处理
    this.eventSource.onerror = (error) => {
      console.error('[SSE] 连接错误:', error);
      this.disconnect();
    };
    
    console.log('[SSE] 已连接:', url);
  }
  
  /**
   * 断开连接
   */
  disconnect(): void {
    if (this.eventSource) {
      this.eventSource.close();
      this.eventSource = null;
      console.log('[SSE] 已断开连接');
    }
  }
  
  /**
   * 注册事件处理器
   */
  on(eventType: SSEEvent['type'], handler: (event: SSEEvent) => void): void {
    this.handlers.set(eventType, handler);
  }
  
  /**
   * 处理事件
   */
  private handleEvent(event: SSEEvent): void {
    console.log(`[SSE] ${event.type} from ${event.agent}:`, event.content.substring(0, 50));
    
    const handler = this.handlers.get(event.type);
    if (handler) {
      handler(event);
    }
  }
}

// ==================== UI 组件更新函数 ====================

/**
 * 更新进度条
 */
function updateProgressBar(progress: number, phase?: string): void {
  const progressBar = document.querySelector('.progress-bar') as HTMLElement;
  const progressText = document.querySelector('.progress-text') as HTMLElement;
  
  if (progressBar) {
    progressBar.style.width = `${progress}%`;
    progressBar.setAttribute('aria-valuenow', progress.toString());
  }
  
  if (progressText && phase) {
    progressText.textContent = phase;
  }
}

/**
 * 更新状态文本
 */
function updateStatusText(text: string, agent: SSEEvent['agent']): void {
  const statusEl = document.querySelector('.status-text') as HTMLElement;
  if (statusEl) {
    const icon = AGENT_ICONS[agent];
    const color = AGENT_COLORS[agent];
    statusEl.innerHTML = `<span style="color: ${color}">${icon} ${text}</span>`;
  }
}

/**
 * 添加思考步骤
 */
function addThinkingStep(event: SSEEvent): void {
  const thinkingPanel = document.querySelector('.thinking-panel') as HTMLElement;
  if (!thinkingPanel) return;
  
  const stepId = `${event.agent}-${event.metadata?.step_name || 'default'}`;
  let stepElement = document.getElementById(stepId);
  
  if (!stepElement) {
    // 创建新步骤
    stepElement = document.createElement('div');
    stepElement.id = stepId;
    stepElement.className = 'thinking-step';
    stepElement.innerHTML = `
      <div class="step-header">
        <span class="agent-icon" style="color: ${AGENT_COLORS[event.agent]}">
          ${AGENT_ICONS[event.agent]}
        </span>
        <span class="agent-name">${event.agent}</span>
        ${event.metadata?.step_name ? `<span class="step-name">${event.metadata.step_name}</span>` : ''}
        ${event.metadata?.tool_name ? `<span class="tool-name">🔧 ${event.metadata.tool_name}</span>` : ''}
      </div>
      <div class="step-content">${event.content}</div>
    `;
    thinkingPanel.appendChild(stepElement);
  } else if (event.metadata?.is_streaming) {
    // 流式更新
    const contentEl = stepElement.querySelector('.step-content');
    if (contentEl) {
      contentEl.textContent += event.content;
    }
  } else {
    // 替换内容
    const contentEl = stepElement.querySelector('.step-content');
    if (contentEl) {
      contentEl.textContent = event.content;
    }
  }
  
  // 滚动到最新步骤
  stepElement.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

/**
 * 追加流式内容
 */
function appendStreamContent(content: string, wordCount?: number): void {
  const contentArea = document.querySelector('.content-area') as HTMLElement;
  if (!contentArea) return;
  
  // 追加内容
  contentArea.textContent += content;
  
  // 更新字数
  if (wordCount !== undefined) {
    const wordCountEl = document.querySelector('.word-count') as HTMLElement;
    if (wordCountEl) {
      wordCountEl.textContent = `${wordCount} 字`;
    }
  }
  
  // 自动滚动到底部
  contentArea.scrollTop = contentArea.scrollHeight;
}

/**
 * 渲染产物
 */
function renderArtifact(event: SSEEvent): void {
  const artifactPanel = document.querySelector('.artifact-panel') as HTMLElement;
  if (!artifactPanel) return;
  
  const artifactType = event.metadata?.artifact_type || 'unknown';
  const format = event.metadata?.format || 'text';
  
  // 创建产物卡片
  const card = document.createElement('div');
  card.className = 'artifact-card';
  card.innerHTML = `
    <div class="artifact-header">
      <span class="artifact-icon">${getArtifactIcon(artifactType)}</span>
      <span class="artifact-title">${getArtifactTitle(artifactType)}</span>
      <span class="artifact-agent" style="color: ${AGENT_COLORS[event.agent]}">
        ${AGENT_ICONS[event.agent]} ${event.agent}
      </span>
    </div>
    <div class="artifact-content ${format}">
      ${formatArtifactContent(event.content, format)}
    </div>
  `;
  
  artifactPanel.appendChild(card);
}

/**
 * 显示审核对话框
 */
function showReviewDialog(event: SSEEvent): void {
  const dialog = document.createElement('div');
  dialog.className = 'review-dialog';
  dialog.innerHTML = `
    <div class="dialog-overlay"></div>
    <div class="dialog-content">
      <div class="dialog-header">
        <h3>⏸️ ${event.content}</h3>
        ${event.metadata?.reason ? `<p class="dialog-reason">${event.metadata.reason}</p>` : ''}
      </div>
      <div class="dialog-body">
        <div class="review-options">
          ${(event.metadata?.options || []).map(opt => `
            <button class="review-option" data-option-id="${opt.id}">
              ${opt.label}
              ${opt.description ? `<span class="option-desc">${opt.description}</span>` : ''}
            </button>
          `).join('')}
        </div>
      </div>
    </div>
  `;
  
  // 添加事件监听
  dialog.querySelectorAll('.review-option').forEach(btn => {
    btn.addEventListener('click', (e) => {
      const optionId = (e.currentTarget as HTMLElement).dataset.optionId;
      handleReviewResponse(optionId!);
      dialog.remove();
    });
  });
  
  document.body.appendChild(dialog);
}

/**
 * 显示错误
 */
function showError(event: SSEEvent): void {
  const errorPanel = document.querySelector('.error-panel') as HTMLElement;
  if (!errorPanel) {
    console.error('[Error]', event.content);
    return;
  }
  
  const errorEl = document.createElement('div');
  errorEl.className = 'error-message';
  errorEl.innerHTML = `
    <div class="error-header">
      <span class="error-icon">❌</span>
      <span class="error-type">${event.metadata?.error_type || 'Error'}</span>
    </div>
    <div class="error-content">${event.content}</div>
    ${event.metadata?.traceback ? `
      <details class="error-traceback">
        <summary>查看详情</summary>
        <pre>${event.metadata.traceback}</pre>
      </details>
    ` : ''}
  `;
  
  errorPanel.appendChild(errorEl);
}

/**
 * 显示完成状态
 */
function showCompletion(event: SSEEvent): void {
  const statusEl = document.querySelector('.status-text') as HTMLElement;
  if (statusEl) {
    const icon = event.metadata?.success ? '✅' : '⚠️';
    statusEl.innerHTML = `<span>${icon} ${event.content}</span>`;
  }
  
  // 更新进度条到 100%
  updateProgressBar(100);
  
  // 显示摘要
  if (event.metadata?.summary) {
    const summaryEl = document.querySelector('.completion-summary') as HTMLElement;
    if (summaryEl) {
      summaryEl.textContent = event.metadata.summary;
    }
  }
}

// ==================== 辅助函数 ====================

function getArtifactIcon(type: string): string {
  const icons: Record<string, string> = {
    'outline': '📋',
    'character': '👤',
    'worldview': '🌍',
    'chapter': '📖'
  };
  return icons[type] || '📄';
}

function getArtifactTitle(type: string): string {
  const titles: Record<string, string> = {
    'outline': '章节大纲',
    'character': '角色设定',
    'worldview': '世界观',
    'chapter': '章节内容'
  };
  return titles[type] || '产物';
}

function formatArtifactContent(content: string, format: string): string {
  if (format === 'markdown') {
    // 使用 markdown 渲染库（如 marked.js）
    // return marked(content);
    return `<pre>${content}</pre>`; // 简化版
  } else if (format === 'json') {
    try {
      const obj = JSON.parse(content);
      return `<pre>${JSON.stringify(obj, null, 2)}</pre>`;
    } catch {
      return `<pre>${content}</pre>`;
    }
  } else {
    return `<pre>${content}</pre>`;
  }
}

function handleReviewResponse(optionId: string): void {
  // 发送审核响应到后端
  fetch('/api/agent/review', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ option: optionId })
  }).then(response => {
    if (response.ok) {
      console.log('[Review] 响应已发送:', optionId);
    }
  }).catch(error => {
    console.error('[Review] 发送失败:', error);
  });
}

// ==================== 主入口 ====================

/**
 * 初始化 SSE 连接
 */
export function initializeSSE(sessionId: string): SSEConnectionManager {
  const manager = new SSEConnectionManager();
  
  // 注册事件处理器
  manager.on('status', (event) => {
    updateProgressBar(event.metadata?.progress || 0, event.metadata?.phase);
    updateStatusText(event.content, event.agent);
  });
  
  manager.on('thought', (event) => {
    addThinkingStep(event);
  });
  
  manager.on('stream', (event) => {
    appendStreamContent(event.content, event.metadata?.word_count);
  });
  
  manager.on('artifact', (event) => {
    renderArtifact(event);
  });
  
  manager.on('interrupt', (event) => {
    showReviewDialog(event);
  });
  
  manager.on('error', (event) => {
    showError(event);
  });
  
  manager.on('complete', (event) => {
    showCompletion(event);
  });
  
  // 连接到 SSE 端点
  const url = `/api/agent/stream?session_id=${sessionId}`;
  manager.connect(url);
  
  return manager;
}

// ==================== 使用示例 ====================

/*
// 在你的应用中使用：

import { initializeSSE } from './sse-handler';

// 发送请求并建立 SSE 连接
async function sendMessage(message: string) {
  const response = await fetch('/api/agent/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message })
  });
  
  const { session_id } = await response.json();
  
  // 初始化 SSE 连接
  const sseManager = initializeSSE(session_id);
  
  // 在适当的时候断开连接
  window.addEventListener('beforeunload', () => {
    sseManager.disconnect();
  });
}
*/

