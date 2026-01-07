/**
 * Casdoor OAuth2 登录 API
 */
import apiClient from './client'

export interface OAuthConfig {
    enabled: boolean
    authorization_url: string
    client_id: string
    org_name: string
    app_name: string
}

export interface TokenResponse {
    access_token: string
    token_type: string
    expires_in: number
    refresh_token?: string
    id_token?: string
}

export interface CasdoorUser {
    sub: string
    name: string
    email?: string
    preferred_username?: string
    picture?: string
    isAdmin?: boolean
}

/**
 * 解析 JWT Token（不验证签名，仅解码）
 */
function parseJwt(token: string): Record<string, unknown> | null {
    try {
        const base64Url = token.split('.')[1]
        const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/')
        const jsonPayload = decodeURIComponent(
            atob(base64)
                .split('')
                .map((c) => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
                .join('')
        )
        return JSON.parse(jsonPayload)
    } catch {
        return null
    }
}

/**
 * OAuth2 相关 API
 */
export const oauthApi = {
    /**
     * 获取 OAuth 配置
     */
    async getConfig(): Promise<OAuthConfig> {
        const response = await apiClient.get<OAuthConfig>('/api/oauth/config')
        return response.data
    },

    /**
     * 生成授权 URL
     */
    getAuthorizationUrl(config: OAuthConfig, redirectUri: string, state?: string): string {
        const params = new URLSearchParams({
            client_id: config.client_id,
            redirect_uri: redirectUri,
            response_type: 'code',
            scope: 'openid profile email',
            state: state || Math.random().toString(36).substring(7)
        })
        return `${config.authorization_url}?${params.toString()}`
    },

    /**
     * 用授权码换取 Token
     */
    async exchangeToken(code: string, redirectUri: string): Promise<TokenResponse> {
        const response = await apiClient.post<TokenResponse>('/api/oauth/token', {
            code,
            redirect_uri: redirectUri
        })
        return response.data
    },

    /**
     * 刷新 Token
     */
    async refreshToken(refreshToken: string): Promise<TokenResponse> {
        const response = await apiClient.post<TokenResponse>('/api/oauth/refresh', null, {
            params: { refresh_token: refreshToken }
        })
        return response.data
    },

    /**
     * 从 id_token 解析用户信息（推荐方式）
     * 
     * Casdoor JWT 格式：
     * - JWT 格式：displayName, avatar, name (用户名)
     * - JWT-Standard 格式：name (显示名), picture, preferred_username
     */
    parseIdToken(idToken: string): CasdoorUser | null {
        const payload = parseJwt(idToken)
        if (!payload) return null

        // 兼容 Casdoor 的两种 Token 格式
        const user: CasdoorUser = {
            sub: (payload.sub as string) || (payload.id as string) || '',
            name: (payload.displayName as string) || (payload.name as string) || (payload.preferred_username as string) || '',
            email: (payload.email as string) || undefined,
            preferred_username: (payload.preferred_username as string) || (payload.name as string) || undefined,
            picture: (payload.picture as string) || (payload.avatar as string) || (payload.permanentAvatar as string) || undefined,
            isAdmin: (payload.isAdmin as boolean) || undefined
        }

        return user
    },

    /**
     * 获取用户信息（通过 API，备用方式）
     */
    async getUserInfo(accessToken: string): Promise<CasdoorUser> {
        const response = await apiClient.get<CasdoorUser>('/api/oauth/userinfo', {
            params: { token: accessToken }
        })
        return response.data
    },

    /**
     * 开始 OAuth 登录流程
     * 重定向到 Casdoor 登录页面
     */
    async startLogin(redirectUri?: string): Promise<void> {
        const config = await this.getConfig()

        if (!config.enabled) {
            throw new Error('OAuth 登录未启用')
        }

        // 默认回调地址
        const callbackUri = redirectUri || `${window.location.origin}/oauth/callback`

        // 保存 state 用于验证
        const state = Math.random().toString(36).substring(7)
        sessionStorage.setItem('oauth_state', state)
        sessionStorage.setItem('oauth_redirect_uri', callbackUri)
        // 保存登录前的页面 URL，用于登录成功后跳转回来
        sessionStorage.setItem('oauth_return_url', window.location.href)

        // 跳转到授权页面
        const authUrl = this.getAuthorizationUrl(config, callbackUri, state)
        window.location.href = authUrl
    },

    /**
     * 处理 OAuth 回调
     * 从 URL 中提取 code，换取 token
     */
    async handleCallback(): Promise<{ accessToken: string; refreshToken?: string; user: CasdoorUser; returnUrl: string }> {
        const urlParams = new URLSearchParams(window.location.search)
        const code = urlParams.get('code')
        const state = urlParams.get('state')
        const error = urlParams.get('error')

        if (error) {
            throw new Error(urlParams.get('error_description') || error)
        }

        if (!code) {
            throw new Error('缺少授权码')
        }

        // 验证 state（防止 CSRF）
        const savedState = sessionStorage.getItem('oauth_state')
        if (state !== savedState) {
            console.warn('State 不匹配，可能存在 CSRF 风险')
            // 在开发环境可以忽略，生产环境应该抛出错误
            // throw new Error('State 验证失败')
        }

        // 获取保存的 redirect_uri
        const redirectUri = sessionStorage.getItem('oauth_redirect_uri') || `${window.location.origin}/oauth/callback`

        // 用 code 换取 token
        const tokenResponse = await this.exchangeToken(code, redirectUri)

        // 优先从 id_token 解析用户信息（避免调用 userinfo 接口）
        let user: CasdoorUser | null = null
        if (tokenResponse.id_token) {
            user = this.parseIdToken(tokenResponse.id_token)
        }

        // 如果 id_token 解析失败，尝试调用 userinfo 接口
        if (!user) {
            try {
                user = await this.getUserInfo(tokenResponse.access_token)
            } catch (e) {
                console.error('获取用户信息失败:', e)
                throw new Error('无法获取用户信息')
            }
        }

        // 获取登录前的页面 URL
        const returnUrl = sessionStorage.getItem('oauth_return_url') || '/'

        // 清理 session storage
        sessionStorage.removeItem('oauth_state')
        sessionStorage.removeItem('oauth_redirect_uri')
        sessionStorage.removeItem('oauth_return_url')

        return {
            accessToken: tokenResponse.access_token,
            refreshToken: tokenResponse.refresh_token,
            user,
            returnUrl
        }
    }
}

export default oauthApi

