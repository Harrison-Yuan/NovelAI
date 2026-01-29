/**
 * 结果审核卡片组件
 * 
 * 🔥 REVIEW 阶段：显示执行结果，让用户审核
 */

import React from 'react';
import { ResultReviewRequestEvent } from '@/types/agent';
import { CheckCircle2, XCircle, Eye, ThumbsUp, ThumbsDown, Edit3 } from 'lucide-react';

interface ResultReviewCardProps {
    review: ResultReviewRequestEvent;
    sessionId: string;
    onApprove?: () => void;
    onReject?: () => void;
    onModify?: () => void;
}

const ResultReviewCard: React.FC<ResultReviewCardProps> = ({
    review,
    sessionId,
    onApprove,
    onReject,
    onModify,
}) => {
    const [isLoading, setIsLoading] = React.useState(false);
    const [showPreview, setShowPreview] = React.useState(false);

    const handleAction = async (action: 'approve' | 'reject' | 'modify') => {
        setIsLoading(true);
        try {
            const response = await fetch(`/api/agent/${sessionId}/review`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ action }),
            });

            if (response.ok) {
                if (action === 'approve') onApprove?.();
                else if (action === 'reject') onReject?.();
                else onModify?.();
            }
        } catch (error) {
            console.error('Review action failed:', error);
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="border border-yellow-200 dark:border-yellow-800 rounded-lg p-4 bg-yellow-50 dark:bg-yellow-950">
            {/* 标题 */}
            <div className="flex items-center gap-2 mb-3">
                <Eye className="w-5 h-5 text-yellow-600 dark:text-yellow-400" />
                <h3 className="font-medium text-yellow-900 dark:text-yellow-100">
                    📋 执行结果审核
                </h3>
            </div>

            {/* 执行摘要 */}
            <div className="flex items-center gap-4 mb-4 text-sm">
                <div className="flex items-center gap-1">
                    <CheckCircle2 className="w-4 h-4 text-green-500" />
                    <span className="text-green-700 dark:text-green-300">
                        成功: {review.success_count}
                    </span>
                </div>
                <div className="flex items-center gap-1">
                    <XCircle className="w-4 h-4 text-red-500" />
                    <span className="text-red-700 dark:text-red-300">
                        失败: {review.fail_count}
                    </span>
                </div>
                <span className="text-gray-500 dark:text-gray-400">
                    共 {review.total_steps} 步
                </span>
            </div>

            {/* 步骤结果列表 */}
            <div className="space-y-2 mb-4">
                {review.results.map((result, index) => (
                    <div
                        key={index}
                        className={`flex items-center gap-2 p-2 rounded text-sm ${result.success
                                ? 'bg-green-100 dark:bg-green-900/30'
                                : 'bg-red-100 dark:bg-red-900/30'
                            }`}
                    >
                        {result.success ? (
                            <CheckCircle2 className="w-4 h-4 text-green-500 flex-shrink-0" />
                        ) : (
                            <XCircle className="w-4 h-4 text-red-500 flex-shrink-0" />
                        )}
                        <span className="font-medium capitalize">{result.type}</span>
                        <span className="text-gray-600 dark:text-gray-400 truncate flex-1">
                            {result.summary}
                        </span>
                    </div>
                ))}
            </div>

            {/* 预览切换 */}
            <button
                onClick={() => setShowPreview(!showPreview)}
                className="text-sm text-blue-600 dark:text-blue-400 hover:underline mb-3"
            >
                {showPreview ? '隐藏详情' : '查看详情'}
            </button>

            {/* 预览内容 */}
            {showPreview && (
                <div className="mb-4 p-3 bg-white dark:bg-gray-800 rounded border border-gray-200 dark:border-gray-700 max-h-60 overflow-y-auto">
                    <pre className="text-xs text-gray-700 dark:text-gray-300 whitespace-pre-wrap font-mono">
                        {review.preview}
                    </pre>
                </div>
            )}

            {/* 操作按钮 */}
            <div className="flex items-center gap-2">
                <button
                    onClick={() => handleAction('approve')}
                    disabled={isLoading}
                    className="flex items-center gap-1 px-4 py-2 bg-green-600 hover:bg-green-700 text-white rounded-md disabled:opacity-50 transition-colors"
                >
                    <ThumbsUp className="w-4 h-4" />
                    批准
                </button>

                <button
                    onClick={() => handleAction('modify')}
                    disabled={isLoading}
                    className="flex items-center gap-1 px-4 py-2 bg-yellow-600 hover:bg-yellow-700 text-white rounded-md disabled:opacity-50 transition-colors"
                >
                    <Edit3 className="w-4 h-4" />
                    修改
                </button>

                <button
                    onClick={() => handleAction('reject')}
                    disabled={isLoading}
                    className="flex items-center gap-1 px-4 py-2 bg-red-600 hover:bg-red-700 text-white rounded-md disabled:opacity-50 transition-colors"
                >
                    <ThumbsDown className="w-4 h-4" />
                    拒绝
                </button>
            </div>
        </div>
    );
};

export default ResultReviewCard;
