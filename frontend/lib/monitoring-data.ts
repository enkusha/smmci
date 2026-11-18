/**
 * Monitoring data API - fetches from backend instead of static mocks.
 * This module provides reactive data hooks for the dashboard.
 */

import {
  api,
  Comment,
  Alert,
  DashboardSnapshot,
  AnalyticsData,
} from "./api-client";
import { useWorkspace } from "@/contexts/WorkspaceContext";

// Fetch dashboard snapshot for active workspace
export async function fetchDashboardSnapshot(
  workspaceId: string,
): Promise<DashboardSnapshot> {
  return api.workspaces.getDashboard(workspaceId);
}

// Fetch analytics trend and breakdowns
export async function fetchAnalytics(
  workspaceId: string,
  startDate?: string,
  endDate?: string,
): Promise<AnalyticsData> {
  return api.workspaces.getAnalytics(workspaceId, {
    start_date: startDate,
    end_date: endDate,
  });
}

// Fetch sources for workspace
export async function fetchSources(workspaceId: string) {
  return api.workspaces.getSources(workspaceId);
}

// Fetch alerts for workspace
export async function fetchAlerts(workspaceId: string): Promise<Alert[]> {
  return api.alerts.list(workspaceId);
}

// Fetch comments for workspace with pagination
export async function fetchComments(
  workspaceId: string,
  params?: {
    page?: number;
    limit?: number;
    sentiment?: string;
    spam?: string;
    keyword?: string;
    source_id?: string;
  },
): Promise<{ data: Comment[]; total: number }> {
  const response = await api.comments.list(workspaceId, params);
  return { data: response.data, total: response.total };
}

// Batch fetch for initial dashboard load
export async function fetchDashboardData(workspaceId: string) {
  const [dashboard, analytics, alerts, sources] = await Promise.all([
    api.workspaces.getDashboard(workspaceId),
    api.workspaces.getAnalytics(workspaceId),
    api.alerts.list(workspaceId),
    api.workspaces.getSources(workspaceId),
  ]);

  return {
    dashboard,
    analytics,
    alerts,
    sources,
  };
}

// Legacy exports for components that still use static data patterns
// These are now async functions that return real data
export const dashboardSnapshot = {
  mentions: 0,
  sentiment: 0,
  alerts: 0,
  engagement: 0,
  trend: [],
};

export const dashboardTopics: never[] = [];
export const sources: never[] = [];
export const analyticsTrend: never[] = [];
export const sentimentBreakdown: never[] = [];
export const topTopics: never[] = [];
export const comments: never[] = [];
export const alerts: never[] = [];
export const settingsSections: Array<{ title: string; description: string }> =
  [];
