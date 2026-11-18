"use client"

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import Link from 'next/link'
import { BrainCircuit, BarChart3, ShieldAlert, Globe2, ArrowRight, Sparkles } from '@/components/ui/icons'
import { useAuth } from '@/contexts/AuthContext'
import { useLanguage } from '@/contexts/LanguageContext'

const features = [
  {
    icon: BrainCircuit,
    title: 'Multimodal Intelligence',
    description: 'Fuse text and vision analysis for deeper sentiment understanding. Our AI processes images, video frames, and text together for complete audience insights.',
  },
  {
    icon: BarChart3,
    title: 'Aspect-Based Sentiment',
    description: 'Drill into sentiment by topic. Understand what customers really think about your battery life, customer service, or pricing - not just overall scores.',
  },
  {
    icon: ShieldAlert,
    title: 'Real-Time Alerting',
    description: 'Detect sentiment spikes, spam bursts, and anomalous activity the moment they happen. Never miss a crisis or an opportunity.',
  },
  {
    icon: Globe2,
    title: 'Multi-Platform',
    description: 'Monitor YouTube, Instagram, and Facebook from one unified workspace. Aggregate insights across all your social channels without the tab switching.',
  },
]

export default function LandingPage() {
  const { user, isLoading } = useAuth()
  const { language, setLanguage, t } = useLanguage()
  const router = useRouter()
  const [mounted, setMounted] = useState(false)

  useEffect(() => {
    setMounted(true)
  }, [])

  useEffect(() => {
    if (mounted && !isLoading && user) {
      router.push('/dashboard')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mounted, isLoading, user])

  // Show nothing while checking auth to prevent flash
  if (!mounted || isLoading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-cyan-400 border-t-transparent" />
      </div>
    )
  }

  // Already authenticated - will redirect
  if (user) {
    return null
  }

  return (
    <div className="min-h-screen bg-slate-950">
      {/* Top Floating Header with Language Switcher */}
      <header className="absolute top-0 left-0 right-0 z-50 flex justify-end p-6 max-w-7xl mx-auto">
        <button
          type="button"
          onClick={() => setLanguage(language === "en" ? "am" : "en")}
          className="inline-flex items-center gap-2 rounded-2xl border border-white/10 bg-white/5 px-4 py-2.5 text-xs font-semibold text-slate-200 transition-all hover:bg-white/10 hover:text-white"
          title={language === "en" ? "Switch to Amharic" : "ወደ እንግሊዝኛ ቀይር"}
        >
          <Globe2 size={16} className="text-cyan-700" />
          <span>{language === "en" ? "EN" : "አማ"}</span>
        </button>
      </header>

      {/* Hero Section */}
      <section className="relative min-h-[90vh] flex items-center justify-center overflow-hidden">
        {/* Radial gradient background */}
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_top_right,_rgba(249,115,22,0.08),_transparent_40%),radial-gradient(circle_at_bottom_left,_rgba(128,140,68,0.08),_transparent_35%)] pointer-events-none" />

        {/* Subtle grid pattern */}
        <div className="absolute inset-0 bg-[linear-gradient(rgba(20,20,15,0.04)_1px,_transparent_1px),linear-gradient(90deg,_rgba(20,20,15,0.04)_1px,_transparent_1px)] bg-[size:64px_64px]" />

        <div className="relative z-10 mx-auto max-w-5xl px-6 py-24 text-center">
          <div className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-4 py-2 text-sm text-slate-300 backdrop-blur-sm">
            <Sparkles size={14} className="text-cyan-400" />
            <span>{t('badge', 'landing')}</span>
          </div>

          <h1 className="mt-8 text-5xl font-medium tracking-tight text-white sm:text-6xl lg:text-7xl">
            {t('title1', 'landing')}
            <br />
            <span className="bg-gradient-to-r from-cyan-400 to-emerald-400 bg-clip-text text-transparent">{t('title2', 'landing')}</span>
          </h1>

          <p className="mx-auto mt-8 max-w-2xl text-lg leading-8 text-slate-300">
            {t('desc', 'landing')}
          </p>

          <div className="mt-12 flex flex-col sm:flex-row items-center justify-center gap-4">
            <Link
              href="/signup"
              className="inline-flex items-center gap-2 rounded-2xl bg-cyan-400 px-8 py-4 text-base font-semibold text-[#fff] shadow-lg shadow-cyan-500/25 transition-all hover:bg-cyan-300 hover:shadow-cyan-400/30"
            >
              {t('getStarted', 'landing')}
              <ArrowRight size={18} />
            </Link>
            <Link
              href="/login"
              className="inline-flex items-center gap-2 rounded-2xl border border-white/20 bg-white/5 px-8 py-4 text-base font-semibold text-white backdrop-blur-sm transition-all hover:bg-white/10"
            >
              {t('signIn', 'landing')}
            </Link>
          </div>

          {/* Platform badges */}
          <div className="mt-16 flex flex-wrap items-center justify-center gap-6 text-sm text-slate-400">
            <span className="flex items-center gap-2">
              <svg viewBox="0 0 24 24" className="h-5 w-5 fill-current" aria-hidden="true">
                <path d="M19.615 3.184c-3.604-.246-11.631-.245-15.23 0-3.897.266-4.356 2.62-4.385 8.816.029 6.185.484 8.549 4.385 8.816 3.6.245 11.626.246 15.23 0 3.897-.266 4.356-2.62 4.385-8.816-.029-6.185-.484-8.549-4.385-8.816zm-10.615 12.816v-8l8 3.993-8 4.007z"/>
              </svg>
              YouTube
            </span>
            <span className="flex items-center gap-2">
              <svg viewBox="0 0 24 24" className="h-5 w-5 fill-current" aria-hidden="true">
                <path d="M12 2.163c3.204 0 3.584.012 4.85.07 3.252.148 4.771 1.691 4.919 4.919.058 1.265.069 1.645.069 4.849 0 3.205-.012 3.584-.069 4.849-.149 3.225-1.664 4.771-4.919 4.919-1.266.058-1.644.07-4.85.07-3.204 0-3.584-.012-4.849-.07-3.26-.149-4.771-1.699-4.919-4.92-.058-1.265-.07-1.644-.07-4.849 0-3.204.013-3.583.07-4.849.149-3.227 1.664-4.771 4.919-4.919 1.266-.057 1.645-.069 4.849-.069zm0-2.163c-3.259 0-3.667.014-4.947.072-4.358.2-6.78 2.618-6.98 6.98-.059 1.281-.073 1.689-.073 4.948 0 3.259.014 3.668.072 4.948.2 4.358 2.618 6.78 6.98 6.98 1.281.058 1.689.072 4.948.072 3.259 0 3.668-.014 4.948-.072 4.354-.2 6.782-2.618 6.979-6.98.059-1.28.073-1.689.073-4.948 0-3.259-.014-3.667-.072-4.947-.196-4.354-2.617-6.78-6.979-6.98-1.281-.059-1.69-.073-4.949-.073zm0 5.838c-3.403 0-6.162 2.759-6.162 6.162s2.759 6.163 6.162 6.163 6.162-2.759 6.162-6.163c0-3.403-2.759-6.162-6.162-6.162zm0 10.162c-2.209 0-4-1.79-4-4 0-2.209 1.791-4 4-4s4 1.791 4 4c0 2.21-1.791 4-4 4zm6.406-11.845c-.796 0-1.441.645-1.441 1.44s.645 1.44 1.441 1.44c.795 0 1.439-.645 1.439-1.44s-.644-1.44-1.439-1.44z"/>
              </svg>
              Instagram
            </span>
            <span className="flex items-center gap-2">
              <svg viewBox="0 0 24 24" className="h-5 w-5 fill-current" aria-hidden="true">
                <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z"/>
              </svg>
              Facebook
            </span>
          </div>
        </div>

        {/* Bottom gradient fade */}
        <div className="absolute bottom-0 left-0 right-0 h-32 bg-gradient-to-t from-slate-950 to-transparent" />
      </section>

      {/* Features Section */}
      <section className="relative px-6 py-24">
        <div className="mx-auto max-w-6xl">
          <div className="text-center">
            <span className="section-label">{t('featuresLabel', 'landing')}</span>
            <h2 className="mt-4 text-3xl font-medium text-white sm:text-4xl">
              {t('featuresTitle', 'landing')}
            </h2>
          </div>

          <div className="mt-16 grid gap-6 md:grid-cols-2">
            {features.map((feature, idx) => {
              const Icon = feature.icon

              return (
                <div
                  key={feature.title}
                  className="dashboard-panel p-6 transition-all hover:border-cyan-400/20"
                >
                  <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-cyan-400/10 text-cyan-400">
                    <Icon size={24} />
                  </div>
                  <h3 className="mt-5 text-xl font-medium text-white">{t(`feature${idx + 1}Title`, 'landing')}</h3>
                  <p className="mt-3 text-sm leading-6 text-slate-300">{t(`feature${idx + 1}Desc`, 'landing')}</p>
                </div>
              )
            })}
          </div>
        </div>
      </section>

      {/* CTA Section */}
      <section className="relative px-6 py-24">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,_rgba(128,140,68,0.08),_transparent_50%)]" />
        <div className="relative mx-auto max-w-3xl text-center">
          <h2 className="text-3xl font-medium text-white sm:text-4xl">
            {t('ctaTitle', 'landing')}
          </h2>
          <p className="mx-auto mt-4 max-w-xl text-lg text-slate-300">
            {t('ctaDesc', 'landing')}
          </p>
          <Link
            href="/signup"
            className="mt-8 inline-flex items-center gap-2 rounded-2xl bg-cyan-400 px-8 py-4 text-base font-semibold text-[#fff] shadow-lg shadow-cyan-500/25 transition-all hover:bg-cyan-300 hover:shadow-cyan-400/30"
          >
            {t('ctaButton', 'landing')}
            <ArrowRight size={18} />
          </Link>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-white/10 px-6 py-12">
        <div className="mx-auto max-w-6xl">
          <div className="flex flex-col items-center justify-between gap-4 sm:flex-row">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-emerald-400">
                <Sparkles size={20} className="text-[#fff]" />
              </div>
              <span className="text-xl font-semibold text-white">{t('footerBrand', 'landing')}</span>
            </div>
            <p className="text-sm text-slate-400">
              {t('footerDesc', 'landing')}
            </p>
          </div>
        </div>
      </footer>
    </div>
  )
}