/**
 * Agent Plan API
 */

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8888';

export interface PlanApprovalRequest {
    session_id: string;
    approved: boolean;
    modified_plan?: any[];
}

export const approvePlan = async (request: PlanApprovalRequest): Promise<void> => {
    const token = localStorage.getItem('authToken') || localStorage.getItem('token');

    const response = await fetch(`${API_BASE_URL}/api/agent/plan/approve`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
        },
        body: JSON.stringify(request),
    });

    if (!response.ok) {
        throw new Error(`Failed to approve plan: ${response.statusText}`);
    }
};
