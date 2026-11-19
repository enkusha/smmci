"use client"

import { useTheme } from '@/contexts/ThemeContext'

/** Neutral chart colours (axes, grid, tooltip) for each theme. Brand colours stay the same. */
const CHART_COLORS = {
  light: {
    text: '#1a1f0f',
    axis: '#6b6f5f',
    axisStrong: '#3a3d2f',
    grid: 'rgba(20, 20, 15, 0.08)',
    cursor: 'rgba(20, 20, 15, 0.06)',
    tooltipBg: '#ffffff',
    tooltipBorder: 'rgba(20, 20, 15, 0.12)',
    olive: '#5f6b2c',
    positive: '#7a8a3a',
    neutral: '#9a9e88',
  },
  dark: {
    text: '#ecebe4',
    axis: '#a9ab9c',
    axisStrong: '#d4d5c9',
    grid: 'rgba(240, 240, 230, 0.09)',
    cursor: 'rgba(240, 240, 230, 0.06)',
    tooltipBg: '#2a2c22',
    tooltipBorder: 'rgba(240, 240, 230, 0.16)',
    olive: '#a3b25e',
    positive: '#a3b25e',
    neutral: '#7d806f',
  },
} as const

export function useChartColors() {
  const { theme } = useTheme()
  return CHART_COLORS[theme]
}
