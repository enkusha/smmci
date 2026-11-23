/**
 * API client with auth headers and base URL configuration.
 * Handles all HTTP communication with the backend.
 */

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || '/api'
// 60 s: on the free hosting plan the API and database sleep when idle, and the
// first request after a pause can take 30-50 s while they wake up.
const REQUEST_TIMEOUT_MS = 60000

export interface ApiError extends Error {
  status: number
  code?: string
}

interface FetchOptions extends RequestInit {
  params?: Record<string, string | number | boolean | undefined>
}

async function fetchWithAuth<T>(endpoint: string, options: FetchOptions = {}): Promise<T> {
  const { params, ...fetchOptions } = options

  // Build URL with query params
  let url = `${API_BASE_URL}${endpoint}`
  if (params) {
    const searchParams = new URLSearchParams()
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined) {
        searchParams.append(key, String(value))
      }
    })
    const queryString = searchParams.toString()
    if (queryString) {
      url += `?${queryString}`
    }
  }

  // Get auth token from cookie
  const token = typeof document !== 'undefined'
    ? document.cookie.split('; ').find(row => row.startsWith('session_token='))?.split('=')[1]
    : undefined

  const headers: HeadersInit = {
    'Content-Type': 'application/json',
    ...(token && { Authorization: `Bearer ${token}` }),
    ...fetchOptions.headers,
  }

  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)
  let response: Response

  try {
    response = await fetch(url, {
      ...fetchOptions,
      headers,
      credentials: 'include',
      signal: fetchOptions.signal ?? controller.signal,
    })
  } catch (err) {
    const error = new Error(
      err instanceof DOMException && err.name === 'AbortError'
        ? 'The server took too long to respond. It may be waking up after a pause — please try again in a moment.'
        : 'Could not reach the API. Check that the backend is running.',
    ) as ApiError
    error.status = 0
    throw error
  } finally {
    clearTimeout(timeoutId)
  }

  if (!response.ok) {
    let message = `API Error: ${response.statusText}`
    let code: string | undefined

    try {
      const data = await response.json()
      if (Array.isArray(data.detail)) {
        message = data.detail
          .map((item: { msg?: string }) => item.msg?.replace(/^Value error, /, ''))
          .filter(Boolean)
          .join(' ')
      } else if (typeof data.detail === 'string') {
        message = data.detail
      } else if (typeof data.message === 'string') {
        message = data.message
      }
      code = data.code || data.detail
    } catch {
      // response was not JSON
    }

    const error = new Error(message) as ApiError
    error.status = response.status
    error.code = code
    throw error
  }

  // Handle empty responses
  const text = await response.text()
  if (!text) return {} as T
  return JSON.parse(text) as T
}

export interface ActiveSession {
  id: string
  created_at: string
  last_seen_at: string
  expires_at: string
  ip_address: string | null
  user_agent: string | null
  current: boolean
}

export interface SessionsResponse {
  sessions: ActiveSession[]
  idle_timeout_minutes: number
}

export const api = {
  // Health check
  health: () => fetchWithAuth<{ status: string; timestamp: string }>('/health'),
  status: () => fetchWithAuth<SystemStatus>('/status'),

  // Auth endpoints
  auth: {
    login: (data: { email: string; password: string }) =>
      fetchWithAuth<{ user: User; token: string }>('/auth/login', { method: 'POST', body: JSON.stringify(data) }),

    register: (data: { email: string; password: string; display_name: string; accept_terms: boolean }) =>
      fetchWithAuth<{ user: User; token: string }>('/auth/register', { method: 'POST', body: JSON.stringify(data) }),

    /** "Skip for now" on the Connect YouTube screen (connecting stays available in Settings). */
    skipYoutubeConnect: async () => {
      const response = await fetchWithAuth<{ user: User }>('/auth/onboarding/skip-youtube', { method: 'POST' })
      return response.user
    },

    logout: () => fetchWithAuth('/auth/logout', { method: 'POST' }),

    me: async () => {
      const response = await fetchWithAuth<{ user: User }>('/auth/me')
      return response.user
    },

    forgotPassword: (email: string) =>
      fetchWithAuth<{ message: string }>('/auth/forgot-password', { method: 'POST', body: JSON.stringify({ email }) }),

    resetPassword: (token: string, newPassword: string) =>
      fetchWithAuth<{ message: string }>('/auth/reset-password', {
        method: 'POST',
        body: JSON.stringify({ token, new_password: newPassword }),
      }),

    verifyEmail: (token: string) =>
      fetchWithAuth<{ message: string }>('/auth/verify-email', { method: 'POST', body: JSON.stringify({ token }) }),

    resendVerification: () =>
      fetchWithAuth<{ message: string }>('/auth/resend-verification', { method: 'POST' }),

    changePassword: (currentPassword: string, newPassword: string) =>
      fetchWithAuth<{ message: string }>('/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      }),

    sessions: () => fetchWithAuth<SessionsResponse>('/auth/sessions'),

    revokeSession: (sessionId: string) =>
      fetchWithAuth<{ message: string }>(`/auth/sessions/${sessionId}`, { method: 'DELETE' }),

    revokeOtherSessions: () =>
      fetchWithAuth<{ message: string; revoked: number }>('/auth/sessions/revoke-others', { method: 'POST' }),
  },

  admin: {
    overview: () => fetchWithAuth<AdminOverview>('/admin/overview'),
    users: (params: { search?: string; status?: AdminUserStatus; limit?: number; offset?: number }) =>
      fetchWithAuth<{ data: AdminUser[]; total: number; limit: number; offset: number }>('/admin/users', { params }),
    action: (userId: string, action: AdminUserAction) =>
      fetchWithAuth<{ message: string }>(`/admin/users/${userId}/${action}`, { method: 'POST' }),
    deleteUser: (userId: string) =>
      fetchWithAuth<{ message: string; workspaces_deleted: number }>(`/admin/users/${userId}`, { method: 'DELETE' }),
    auditLog: (limit = 50) => fetchWithAuth<{ data: AdminAuditEntry[] }>('/admin/audit-log', { params: { limit } }),
  },

  socialAccounts: {
    list: async () => {
      const response = await fetchWithAuth<{ data: SocialAccount[]; count: number }>('/social-accounts')
      return response.data
    },
    connectYoutubeUrl: () => 
  fetchWithAuth<{ url: string }>('/social-accounts/youtube/connect-url')
    .then(r => r.url),
    disconnect: (accountId: string) =>
      fetchWithAuth(`/social-accounts/${accountId}`, { method: 'DELETE' }),
  },

  // Workspace endpoints
  workspaces: {
    list: () => fetchWithAuth<Workspace[]>('/workspaces'),

    get: (id: string) => fetchWithAuth<Workspace>(`/workspaces/${id}`),

    create: (data: { name: string; description?: string }) =>
      fetchWithAuth<Workspace>('/workspaces', { method: 'POST', body: JSON.stringify(data) }),

    update: (id: string, data: Partial<{ name: string; description: string }>) =>
      fetchWithAuth<Workspace>(`/workspaces/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),

    delete: (id: string) => fetchWithAuth(`/workspaces/${id}`, { method: 'DELETE' }),

    getAlertSettings: (workspaceId: string) =>
      fetchWithAuth<WorkspaceAlertSettings>(`/workspaces/${workspaceId}/alert-settings`),

    updateAlertSettings: (workspaceId: string, data: WorkspaceAlertSettingsInput) =>
      fetchWithAuth<WorkspaceAlertSettings>(`/workspaces/${workspaceId}/alert-settings`, { method: 'PATCH', body: JSON.stringify(data) }),

    getBrandProfile: (workspaceId: string) =>
      fetchWithAuth<BrandProfile>(`/workspaces/${workspaceId}/brand-profile`),

    updateBrandProfile: (workspaceId: string, data: BrandProfileInput) =>
      fetchWithAuth<BrandProfile>(`/workspaces/${workspaceId}/brand-profile`, { method: 'PATCH', body: JSON.stringify(data) }),

    addBrandAlias: (workspaceId: string, alias: string) =>
      fetchWithAuth<BrandAlias>(`/workspaces/${workspaceId}/brand-aliases`, { method: 'POST', body: JSON.stringify({ alias }) }),

    updateBrandAlias: (workspaceId: string, aliasId: string, alias: string) =>
      fetchWithAuth<BrandAlias>(`/workspaces/${workspaceId}/brand-aliases/${aliasId}`, { method: 'PATCH', body: JSON.stringify({ alias }) }),

    deleteBrandAlias: (workspaceId: string, aliasId: string) =>
      fetchWithAuth(`/workspaces/${workspaceId}/brand-aliases/${aliasId}`, { method: 'DELETE' }),

    // Sources within workspace
    getSources: (workspaceId: string) =>
      fetchWithAuth<Source[]>(`/workspaces/${workspaceId}/sources`),

    addSource: (workspaceId: string, data: SourceInput) =>
      fetchWithAuth<Source>(`/workspaces/${workspaceId}/sources`, { method: 'POST', body: JSON.stringify(data) }),

    runSourceIngestion: (workspaceId: string, sourceId: string) =>
      fetchWithAuth<SourceIngestionTriggerResponse>(`/workspaces/${workspaceId}/sources/${sourceId}/ingest`, { method: 'POST' }),

    updateSource: (workspaceId: string, sourceId: string, data: Partial<Pick<SourceInput, 'max_videos_per_run' | 'max_comments_per_video' | 'ingest_interval_hours'>>) =>
      fetchWithAuth<Source>(`/workspaces/${workspaceId}/sources/${sourceId}`, { method: 'PATCH', body: JSON.stringify(data) }),

    removeSource: (workspaceId: string, sourceId: string) =>
      fetchWithAuth(`/workspaces/${workspaceId}/sources/${sourceId}`, { method: 'DELETE' }),

    // Dashboard data
    getDashboard: (workspaceId: string) =>
      fetchWithAuth<DashboardSnapshot>(`/workspaces/${workspaceId}/dashboard`),

    getSourcesProgress: (workspaceId: string) =>
      fetchWithAuth<SourceProgress[]>(`/workspaces/${workspaceId}/sources-progress`),

    runAnalysis: (workspaceId: string) =>
      fetchWithAuth<AnalysisRunTriggerResponse>(`/workspaces/${workspaceId}/analysis/run`, { method: 'POST' }),

    reanalyzeWorkspace: (workspaceId: string) =>
      fetchWithAuth<AnalysisRunTriggerResponse>(`/workspaces/${workspaceId}/analysis/reanalyze`, { method: 'POST' }),

    getAnalysisStatus: (workspaceId: string) =>
      fetchWithAuth<AnalysisStatus>(`/workspaces/${workspaceId}/analysis/status`),

    getAnalysisRuns: (workspaceId: string, limit = 5) =>
      fetchWithAuth<AnalysisWorkerRun[]>(`/workspaces/${workspaceId}/analysis/runs`, { params: { limit } }),

    // Analytics
    getAnalytics: (workspaceId: string, params?: { window?: string; platform?: string; start_date?: string; end_date?: string }) =>
      fetchWithAuth<AnalyticsData>(`/workspaces/${workspaceId}/analytics`, { params }),

    getAspects: (workspaceId: string) =>
      fetchWithAuth<Aspect[]>(`/workspaces/${workspaceId}/aspects`),

    addAspect: (workspaceId: string, data: AspectInput) =>
      fetchWithAuth<Aspect>(`/workspaces/${workspaceId}/aspects`, { method: 'POST', body: JSON.stringify(data) }),

    updateAspect: (workspaceId: string, aspectId: string, data: Partial<AspectInput & { is_active: boolean }>) =>
      fetchWithAuth<Aspect>(`/workspaces/${workspaceId}/aspects/${aspectId}`, { method: 'PATCH', body: JSON.stringify(data) }),

    deleteAspect: (workspaceId: string, aspectId: string) =>
      fetchWithAuth(`/workspaces/${workspaceId}/aspects/${aspectId}`, { method: 'DELETE' }),

    getAspectSummaries: (workspaceId: string) =>
      fetchWithAuth<AspectSummary[]>(`/workspaces/${workspaceId}/summaries`),

    getAspectExamples: (workspaceId: string) =>
      fetchWithAuth<AspectSentimentExamples[]>(`/workspaces/${workspaceId}/aspect-examples`),

    // ABSA narrative summaries
    getAbsaSummary: (workspaceId: string, sourceId: string) =>
      fetchWithAuth<AbsaSummary>(`/workspaces/${workspaceId}/sources/${sourceId}/absa-summary`),

    generateAbsaSummary: (workspaceId: string, sourceId: string) =>
      fetchWithAuth<AbsaSummary>(`/workspaces/${workspaceId}/sources/${sourceId}/absa-summary`, { method: 'POST' }),
  },

  // Sources (global)
  sources: {
    list: () => fetchWithAuth<Source[]>('/sources'),
    get: (id: string) => fetchWithAuth<Source>(`/sources/${id}`),
    create: (data: SourceInput) => fetchWithAuth<Source>('/sources', { method: 'POST', body: JSON.stringify(data) }),
    delete: (id: string) => fetchWithAuth(`/sources/${id}`, { method: 'DELETE' }),
  },

  // Alerts
  alerts: {
    list: (workspaceId: string) => fetchWithAuth<Alert[]>(`/workspaces/${workspaceId}/alerts`),
    acknowledge: (workspaceId: string, alertId: string) =>
      fetchWithAuth<Alert>(`/workspaces/${workspaceId}/alerts/${alertId}/acknowledge`, { method: 'POST' }),
    resolve: (workspaceId: string, alertId: string) =>
      fetchWithAuth<Alert>(`/workspaces/${workspaceId}/alerts/${alertId}/resolve`, { method: 'POST' }),
  },

  // Comments/Posts
  comments: {
    list: (
      workspaceId: string,
      params?: {
        page?: number
        limit?: number
        sentiment?: string
        spam?: string
        keyword?: string
        source_id?: string
        sort?: 'recent' | 'confidence'
      },
    ) => fetchWithAuth<PaginatedResponse<Comment>>(`/workspaces/${workspaceId}/comments`, { params }),
  },
}

// Type definitions
export type AdminUserStatus = 'all' | 'active' | 'deactivated' | 'unverified' | 'admins'
export type AdminUserAction = 'deactivate' | 'reactivate' | 'verify' | 'send-password-reset' | 'make-admin' | 'remove-admin'

export interface AdminUser {
  id: string
  email: string
  display_name: string | null
  is_active: boolean
  is_verified: boolean
  is_admin: boolean
  created_at: string
  workspace_count: number
  owned_workspace_count: number
}

export interface AdminOverview {
  users: { total: number; active: number; deactivated: number; verified: number; admins: number; new_7d: number }
  content: {
    workspaces: number; sources: number; sources_active: number; sources_error: number
    videos: number; comments: number; comments_24h: number
  }
  ingestion: { quota_today: number; quota_limit: number; jobs_24h: number; failed_24h: number }
  analysis: { runs_24h: number; failed_24h: number; in_progress: number; worker_running: boolean }
  recent_failures: { kind: 'ingestion' | 'analysis'; code: string | null; message: string | null; created_at: string }[]
}

export interface AdminAuditEntry {
  id: string
  admin_email: string
  action: string
  target_email: string | null
  details: Record<string, unknown>
  created_at: string
}

export interface User {
  id: string
  email: string
  display_name: string | null
  avatar_url: string | null
  is_active: boolean
  is_verified: boolean
  is_admin?: boolean
  created_at: string
  terms_accepted_at?: string | null
  terms_version?: string | null
  youtube_prompt_skipped_at?: string | null
  /** True while the user must still open the e-mail verification link. */
  email_verification_required?: boolean
}

export interface Workspace {
  id: string
  name: string
  description?: string
  owner_id: string
  created_at: string
  updated_at: string
  source_count?: number
  mention_count?: number
}

export interface SocialAccount {
  id: string
  user_id: string
  platform: string
  platform_user_id: string
  platform_username: string | null
  platform_email: string | null
  avatar_url: string | null
  token_type: string
  scope: string | null
  expires_at: string | null
  is_active: boolean
  connected_at: string
  last_refreshed_at: string | null
  disconnected_at: string | null
  created_at: string
  updated_at: string
}

export interface BrandAlias {
  id: string
  workspace_id: string
  alias: string
  created_at: string
}

export interface BrandProfile {
  workspace_id: string
  primary_social_account: SocialAccount | null
  aliases: BrandAlias[]
}

export interface BrandProfileInput {
  primary_social_account_id?: string | null
}

export interface WorkspaceAlertSettings {
  workspace_id: string
  negative_sentiment_pct: number
  low_average_sentiment_score: number
  spam_pct: number
  min_comments: number
  created_at: string
  updated_at: string
}

export interface WorkspaceAlertSettingsInput {
  negative_sentiment_pct?: number
  low_average_sentiment_score?: number
  spam_pct?: number
  min_comments?: number
}

export interface Source {
  id: string
  workspace_id: string
  platform: string
  platform_channel_id: string | null
  channel_url: string
  channel_name: string | null
  channel_thumbnail: string | null
  source_type?: 'channel' | 'video'
  platform_video_id?: string | null
  video_title?: string | null
  status: string
  status_reason: string | null
  ingest_interval_hours: number
  max_videos_per_run: number
  max_comments_per_video: number
  last_ingested_at: string | null
  next_ingest_at: string | null
  post_count?: number
  comment_count?: number
  is_due?: boolean
  created_at: string
  updated_at: string
}

export type SourceStage = 'queued' | 'collecting' | 'analysing' | 'waiting' | 'done' | 'empty' | 'failed'

export interface SourceProgress {
  source_id: string
  stage: SourceStage
  run_error: string | null
  comments_total: number
  comments_analysed: number
  percent: number | null
  analysis_active: boolean
  run_state_at: string | null
}

export interface SourceInput {
  platform: string
  channel_url: string
  ingest_interval_hours?: number
  max_videos_per_run?: number
  max_comments_per_video?: number
}

export interface Aspect {
  id: string
  workspace_id: string
  name: string
  description: string | null
  is_active: boolean
  created_at: string
}

export interface AspectInput {
  name: string
  description?: string
}

export interface AspectSummary {
  aspect_id: string
  aspect_name: string
  source_id: string
  channel_name: string | null
  total_mentions: number
  positive_count: number
  neutral_count: number
  negative_count: number
  avg_score: number | null
  positive_pct: number | null
  negative_pct: number | null
  last_computed_at: string
}

export interface AspectSentimentExample {
  comment_id: string
  aspect_id: string
  aspect_name: string
  sentiment: 'positive' | 'negative' | string
  confidence: number
  score: number
  text: string
  author: string
  source: string | null
  created_at: string | null
}

export interface AspectSentimentExamples {
  aspect_id: string
  aspect_name: string
  positive: AspectSentimentExample | null
  negative: AspectSentimentExample | null
}

export interface AbsaSummary {
  source_id: string
  summary: string
  generated_at: string
  llm_model: string | null
}

export interface SourceIngestionTriggerResponse {
  success: boolean
  message: string
  source_id: string
}

export interface AnalysisRunTriggerResponse {
  success: boolean
  message: string
  workspace_id: string
  run_id: string
}

export interface AnalysisWorkerRun {
  id: string
  workspace_id: string | null
  workspace_name: string | null
  status: 'queued' | 'running' | 'completed' | 'failed' | string
  processed_count: number
  error_message: string | null
  started_at: string | null
  completed_at: string | null
  created_at: string
  updated_at: string
}

export interface AnalysisStatus {
  workspace_id: string
  total_comments: number
  processed_comments: number
  pending_comments: number
  active_run: AnalysisWorkerRun | null
}

export interface SystemStatus {
  status: string
  db: string
  scheduler: {
    enabled: boolean
    running: boolean
    jobs: Array<{
      id: string
      name: string
      next_run_time: string | null
    }>
  }
  sources: {
    total: number
    active: number
    pending_validation: number
    error: number
    due: number
  }
  ingestion: {
    posts: number
    comments: number
    comments_last_24h: number
  }
  analysis: {
    processed_comments: number
    pending_comments: number
  }
  timestamp: string
}

export interface DashboardSnapshot {
  mentions: number
  sentiment: number
  alerts: number
  engagement: number
  trend: number[]
}

export interface AnalyticsData {
  topics: TopicShare[]
  sentiment_breakdown: SentimentItem[]
  trend: TrendPoint[]
  overview: AnalyticsOverview
  sources: SourceAnalytics[]
  aspects: AspectAnalytics[]
}

export interface AnalyticsOverview {
  total_comments: number
  analyzed_comments: number
  pending_comments: number
  analysis_coverage_pct: number
  positive_count: number
  neutral_count: number
  negative_count: number
  average_sentiment_score: number
  spam_count: number
  spam_pct: number
  unique_commenters: number
  active_sources: number
  total_sources: number
  active_alerts: number
  aspects_scored: number
}

export interface SourceAnalytics {
  source_id: string
  channel_name: string | null
  platform: string
  total_comments: number
  analyzed_comments: number
  positive_count: number
  neutral_count: number
  negative_count: number
  average_sentiment_score: number
  spam_count: number
}

export interface AspectAnalytics {
  aspect_id: string
  aspect_name: string
  total_mentions: number
  positive_count: number
  neutral_count: number
  negative_count: number
  avg_score: number
  positive_pct: number
  negative_pct: number
}

export interface TopicShare {
  name: string
  share: number
  mentions: number
}

export interface SentimentItem {
  label: string
  value: number
  color: string
}

export interface TrendPoint {
  label: string
  value: number
}

export interface Alert {
  id: string
  workspace_id: string
  title: string
  message: string
  severity: 'low' | 'medium' | 'high'
  status: 'new' | 'acknowledged' | 'resolved'
  source?: string
  created_at: string
  detail?: string
}

export interface Comment {
  id: string
  author: string
  author_channel_id?: string | null
  platform: string
  text: string
  sentiment: 'positive' | 'neutral' | 'negative'
  sentiment_confidence?: number
  spam_score: number
  topics: string[]
  detected_language?: string
  created_at: string
  like_count?: number
  reply_count?: number
  is_reply?: boolean
  aspect_scores?: CommentAspectScore[]
}

export interface CommentAspectScore {
  aspect_id: string
  aspect_name: string
  sentiment: 'positive' | 'neutral' | 'negative' | string
  confidence: number | null
  score: number
  relevant_span?: string | null
}

export interface PaginatedResponse<T> {
  data: T[]
  total: number
  page: number
  limit: number
  total_pages: number
}

function isBetterAspectExample(
  candidate: AspectSentimentExample,
  current: AspectSentimentExample | null,
) {
  if (!current) return true
  if (candidate.confidence !== current.confidence) {
    return candidate.confidence > current.confidence
  }
  return Math.abs(candidate.score) > Math.abs(current.score)
}

export function deriveAspectExamplesFromComments(comments: Comment[]): AspectSentimentExamples[] {
  const grouped: Record<string, AspectSentimentExamples> = {}

  comments.forEach((comment) => {
    comment.aspect_scores?.forEach((score) => {
      const sentiment = score.sentiment.toLowerCase()
      if (sentiment !== 'positive' && sentiment !== 'negative') return

      const candidate: AspectSentimentExample = {
        comment_id: comment.id,
        aspect_id: score.aspect_id,
        aspect_name: score.aspect_name,
        sentiment,
        confidence: score.confidence ?? Math.abs(score.score ?? 0),
        score: score.score ?? 0,
        text: comment.text,
        author: comment.author,
        source: comment.platform,
        created_at: comment.created_at,
      }

      const current = grouped[score.aspect_id] ?? {
        aspect_id: score.aspect_id,
        aspect_name: score.aspect_name,
        positive: null,
        negative: null,
      }

      if (sentiment === 'positive' && isBetterAspectExample(candidate, current.positive)) {
        current.positive = candidate
      }

      if (sentiment === 'negative' && isBetterAspectExample(candidate, current.negative)) {
        current.negative = candidate
      }

      grouped[score.aspect_id] = current
    })
  })

  return Object.values(grouped)
}

export function mergeAspectExamples(
  primary: AspectSentimentExamples[],
  fallback: AspectSentimentExamples[],
): AspectSentimentExamples[] {
  const grouped = Object.fromEntries(
    primary.map((item) => [item.aspect_id, { ...item }]),
  ) as Record<string, AspectSentimentExamples>

  fallback.forEach((item) => {
    const current = grouped[item.aspect_id] ?? {
      aspect_id: item.aspect_id,
      aspect_name: item.aspect_name,
      positive: null,
      negative: null,
    }

    if (item.positive && isBetterAspectExample(item.positive, current.positive)) {
      current.positive = item.positive
    }

    if (item.negative && isBetterAspectExample(item.negative, current.negative)) {
      current.negative = item.negative
    }

    grouped[item.aspect_id] = current
  })

  return Object.values(grouped)
}

export function aspectExamplesNeedFill(
  aspectIds: string[],
  examples: AspectSentimentExamples[],
) {
  const byAspect = Object.fromEntries(examples.map((item) => [item.aspect_id, item]))
  return aspectIds.some((aspectId) => {
    const item = byAspect[aspectId]
    return !item?.positive || !item?.negative
  })
}
