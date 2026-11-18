export class ApiError extends Error {
  status: number
  detail: string

  constructor(status: number, detail: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? '/backend-api'

function withWorkspace(path: string, workspaceId?: string | null) {
  if (!workspaceId) return path
  const separator = path.includes('?') ? '&' : '?'
  return `${path}${separator}workspace_id=${encodeURIComponent(workspaceId)}`
}

type RequestOptions = Omit<RequestInit, 'body'> & {
  body?: unknown
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers = new Headers(options.headers)

  if (options.body !== undefined) {
    headers.set('Content-Type', 'application/json')
  }

  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...options,
    headers,
    credentials: 'include',
    cache: 'no-store',
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  })

  if (!response.ok) {
    let detail = response.statusText

    try {
      const payload = await response.json()
      if (typeof payload.detail === 'string') {
        detail = payload.detail
      } else if (Array.isArray(payload.detail)) {
        detail = payload.detail
          .map((item: unknown) => {
            if (typeof item === 'string') return item
            if (item && typeof item === 'object' && 'msg' in item) return String(item.msg)
            return null
          })
          .filter(Boolean)
          .join(' ')
      } else if (payload.message) {
        detail = String(payload.message)
      }
    } catch {
      // Keep the HTTP status text when the backend returns an empty body.
    }

    throw new ApiError(response.status, detail)
  }

  if (response.status === 204) {
    return undefined as T
  }

  return response.json() as Promise<T>
}

export type Workspace = {
  id: string
  owner_id: string
  name: string
  description: string | null
  is_active: boolean
  created_at: string
  updated_at: string
  role: string
}

export type Source = {
  id: string
  workspace_id: string
  platform: string
  platform_channel_id: string | null
  channel_url: string
  channel_name: string | null
  channel_thumbnail: string | null
  status: string
  status_reason: string | null
  ingest_interval_hours: number
  max_videos_per_run: number
  max_comments_per_video: number
  last_ingested_at: string | null
  next_ingest_at: string | null
  created_at: string
  updated_at: string
}

export type Aspect = {
  id: string
  workspace_id: string
  name: string
  description: string | null
  is_active: boolean
  created_at: string
}

export type AspectSummary = {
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

export type AspectEvidence = {
  aspect_id: string
  aspect_name: string
  sentiment_label: 'positive' | 'neutral' | 'negative'
  comment_id: string
  comment_text: string
  author_name: string | null
  comment_published_at: string | null
  sentiment_score: number
  confidence: number | null
  relevant_span: string | null
  source_id: string
  channel_name: string | null
  post_id: string | null
  post_title: string | null
  platform_post_id: string | null
}

export type Alert = {
  id: string
  workspace_id: string
  source_id: string
  alert_type: string
  title: string
  message: string
  severity: string
  status: string
  avg_sentiment: number
  threshold: number
  window_hours: number
  sample_size: number
  acknowledged_at: string | null
  created_at: string
  channel_name: string | null
  channel_url: string | null
  workspace_name: string | null
}

export type Health = {
  status: string
  db: string
  timestamp: string
}

export type User = {
  id: string
  email: string
  display_name: string | null
  avatar_url: string | null
  is_active: boolean
  is_verified: boolean
  created_at: string
}

export type DashboardInsights = {
  metrics: {
    mentions: number
    sentiment: number
    alerts: number
    engagement: number
    trend: number[]
  }
  topics: Array<{ name: string; share: number; mentions: number }>
  sources: Array<{
    id: string
    name: string
    platform: string
    status: string
    frequency: string
    last_ingestion: string
  }>
}

export type AnalyticsInsights = {
  trend: Array<{ label: string; value: number }>
  sentiment_breakdown: Array<{ label: string; value: number }>
  top_topics: Array<{ name: string; share: number; mentions: number }>
  trend_lift: string
  coverage_score: number
  topic_variety: number
  signal_quality: string
}

export type CommentInsight = {
  id: string
  author: string
  platform: string
  sentiment: 'positive' | 'neutral' | 'negative'
  raw_sentiment: 'positive' | 'neutral' | 'negative' | null
  sentiment_confidence: number | null
  spam_score: number
  topics: string[]
  text: string
  timestamp: string | null
  source: string | null
  subject_name: string | null
  subject_type: string | null
  subject_confidence: number | null
  post_title: string | null
  analysis_model_version: string | null
  rationale: string | null
  aspects: Array<{
    aspect: string
    sentiment: 'positive' | 'neutral' | 'negative'
    score: number | null
    confidence: number | null
    relevance_confidence: number | null
    evidence: string | null
  }>
}

export type IngestionResult = {
  success: boolean
  items_fetched: number
  items_saved: number
  api_calls_made: number
  quota_units_used: number
  error_code: string | null
  error_message: string | null
  partial: boolean
}

export type SourceIngestionResponse = {
  success: boolean
  message: string
  videos: IngestionResult
  comment_runs: IngestionResult[]
}

export const api = {
  health: () => request<Health>('/health'),
  me: () => request<{ success: boolean; user: User }>('/auth/me'),
  login: (body: { email: string; password: string }) =>
    request<{ success: boolean; message: string; user: User }>('/auth/login', { method: 'POST', body }),
  register: (body: { email: string; password: string; display_name?: string }) =>
    request<{ success: boolean; message: string; user: User }>('/auth/register', { method: 'POST', body }),
  logout: () => request<{ success: boolean; message: string }>('/auth/logout', { method: 'POST' }),
  workspaces: () => request<Workspace[]>('/workspaces'),
  createWorkspace: (body: { name: string; description?: string }) =>
    request<Workspace>('/workspaces', { method: 'POST', body }),
  deleteWorkspace: (workspaceId: string) =>
    request<void>(`/workspaces/${workspaceId}`, { method: 'DELETE' }),
  sources: (workspaceId: string) => request<Source[]>(`/workspaces/${workspaceId}/sources`),
  addSource: (workspaceId: string, body: {
    channel_url: string
    platform: string
    ingest_interval_hours: number
    max_videos_per_run: number
    max_comments_per_video: number
  }) => request<Source>(`/workspaces/${workspaceId}/sources`, { method: 'POST', body }),
  deleteSource: (workspaceId: string, sourceId: string) =>
    request<void>(`/workspaces/${workspaceId}/sources/${sourceId}`, { method: 'DELETE' }),
  aspects: (workspaceId: string) => request<Aspect[]>(`/workspaces/${workspaceId}/aspects`),
  createAspect: (workspaceId: string, body: { name: string; description?: string }) =>
    request<Aspect>(`/workspaces/${workspaceId}/aspects`, { method: 'POST', body }),
  updateAspect: (workspaceId: string, aspectId: string, body: { name?: string; description?: string; is_active?: boolean }) =>
    request<Aspect>(`/workspaces/${workspaceId}/aspects/${aspectId}`, { method: 'PATCH', body }),
  deleteAspect: (workspaceId: string, aspectId: string) =>
    request<void>(`/workspaces/${workspaceId}/aspects/${aspectId}`, { method: 'DELETE' }),
  aspectSummaries: (workspaceId: string) => request<AspectSummary[]>(`/workspaces/${workspaceId}/summaries`),
  aspectEvidence: (workspaceId: string) => request<AspectEvidence[]>(`/workspaces/${workspaceId}/evidence`),
  runSourceIngestion: (body: { source_id: string; max_videos?: number; max_comments_per_video?: number }) =>
    request<SourceIngestionResponse>('/ingestion/source', { method: 'POST', body }),
  alerts: (workspaceId?: string | null) => request<{ success: boolean; data: Alert[]; count: number }>(withWorkspace('/alerts', workspaceId)),
  acknowledgeAlert: (alertId: string) =>
    request<{ success: boolean; message: string }>(`/alerts/${alertId}/acknowledge`, { method: 'POST' }),
  dashboard: (workspaceId?: string | null) => request<DashboardInsights>(withWorkspace('/insights/dashboard', workspaceId)),
  analytics: (workspaceId?: string | null, window = '7d', platform = 'all') =>
    request<AnalyticsInsights>(withWorkspace(`/insights/analytics?window=${encodeURIComponent(window)}&platform=${encodeURIComponent(platform)}`, workspaceId)),
  comments: (workspaceId?: string | null) => request<{ data: CommentInsight[]; count: number; summary: string }>(withWorkspace('/insights/comments', workspaceId)),
}
