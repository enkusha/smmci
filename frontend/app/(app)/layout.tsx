"use client"

import { useEffect, useState } from 'react'
import { useRouter, usePathname } from 'next/navigation'
import { AuthProvider, useAuth } from '@/contexts/AuthContext'
import { WorkspaceProvider } from '@/contexts/WorkspaceContext'
import { MonitoringShell } from '@/components/monitoring-shell'
import { Loader2 } from '@/components/ui/icons'
import { VerifyEmailBanner } from '@/components/account-security'

function AuthGuard({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth()
  const router = useRouter()
  const pathname = usePathname()
  const [mounted, setMounted] = useState(false)

  useEffect(() => {
    setMounted(true)
  }, [])

  useEffect(() => {
    if (!mounted) return
    if (isLoading) return
    if (!user && pathname !== '/login' && pathname !== '/signup') {
      router.push('/login')
    }
  }, [mounted, isLoading, user, pathname, router])

  if (!mounted || isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-950">
        <div className="flex flex-col items-center gap-4">
          <Loader2 size={32} className="animate-spin text-cyan-400" />
          <span className="text-sm text-slate-400">Loading...</span>
        </div>
      </div>
    )
  }

  if (!user) return null

  return (
    <WorkspaceProvider>
      <MonitoringShell>
        <VerifyEmailBanner />
        {children}
      </MonitoringShell>
    </WorkspaceProvider>
  )
}

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <AuthProvider>
      <AuthGuard>{children}</AuthGuard>
    </AuthProvider>
  )
}