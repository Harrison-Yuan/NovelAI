/**
 * 结果弹窗组件
 * 
 * 点击 ResultCard 后弹出，从 API 加载完整 Markdown 内容并渲染。
 */

import { useState, useEffect } from 'react'
import { X, Loader2, FileText, Copy, Check } from 'lucide-react'
import { agentResultApi } from '@/api/agent-result.api'
import './result-modal.css'

interface ResultModalProps {
    resultId: string
    sessionId: string
    title: string
    onClose: () => void
}

export function ResultModal({ resultId, sessionId, title, onClose }: ResultModalProps) {
    const [content, setContent] = useState<string>('')
    const [isLoading, setIsLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)
    const [copied, setCopied] = useState(false)

    useEffect(() => {
        const loadContent = async () => {
            try {
                setIsLoading(true)
                const res = await agentResultApi.getResult(resultId, sessionId)
                if (res.success) {
                    setContent(res.content)
                } else {
                    setError('加载失败')
                }
            } catch (err: any) {
                setError(err?.message || '加载失败')
            } finally {
                setIsLoading(false)
            }
        }
        loadContent()
    }, [resultId, sessionId])

    const handleCopy = async () => {
        try {
            await navigator.clipboard.writeText(content)
            setCopied(true)
            setTimeout(() => setCopied(false), 2000)
        } catch { /* ignore */ }
    }

    // 点击背景关闭
    const handleBackdropClick = (e: React.MouseEvent) => {
        if (e.target === e.currentTarget) {
            onClose()
        }
    }

    // ESC 关闭
    useEffect(() => {
        const handleKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onClose()
        }
        window.addEventListener('keydown', handleKeyDown)
        return () => window.removeEventListener('keydown', handleKeyDown)
    }, [onClose])

    return (
        <div className="result-modal-backdrop" onClick={handleBackdropClick}>
            <div className="result-modal">
                {/* 头部 */}
                <div className="result-modal__header">
                    <div className="result-modal__header-left">
                        <FileText className="result-modal__header-icon" />
                        <h3 className="result-modal__title">{title}</h3>
                    </div>
                    <div className="result-modal__header-actions">
                        <button
                            className="result-modal__action-btn"
                            onClick={handleCopy}
                            title="复制内容"
                        >
                            {copied ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
                        </button>
                        <button
                            className="result-modal__close-btn"
                            onClick={onClose}
                            title="关闭"
                        >
                            <X className="w-4 h-4" />
                        </button>
                    </div>
                </div>

                {/* 内容 */}
                <div className="result-modal__content">
                    {isLoading ? (
                        <div className="result-modal__loading">
                            <Loader2 className="result-modal__spinner" />
                            <span>加载中…</span>
                        </div>
                    ) : error ? (
                        <div className="result-modal__error">
                            ❌ {error}
                        </div>
                    ) : (
                        <div className="result-modal__markdown">
                            <pre className="result-modal__pre">{content}</pre>
                        </div>
                    )}
                </div>
            </div>
        </div>
    )
}
