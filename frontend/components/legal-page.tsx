import Link from 'next/link'
import { ThemeToggle } from '@/components/theme-toggle'
import { Sparkles } from '@/components/ui/icons'
import { LEGAL } from '@/lib/legal'

/** Public, readable layout for the Privacy Policy and Terms of Service. */
export function LegalPage({ title, intro, children }: { title: string; intro: string; children: React.ReactNode }) {
  return (
    <div className="min-h-screen px-4 py-10 sm:px-6">
      <div className="mx-auto max-w-3xl">
        <header className="mb-8 flex items-center justify-between gap-4">
          <Link href="/" className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-emerald-400">
              <Sparkles size={20} className="text-[#fff]" />
            </span>
            <span className="text-lg font-semibold text-white">Social Media Monitoring</span>
          </Link>
          <nav className="flex items-center gap-4 text-sm">
            <Link href="/privacy" className="text-slate-400 hover:text-white">Privacy</Link>
            <Link href="/terms" className="text-slate-400 hover:text-white">Terms</Link>
            <ThemeToggle compact />
          </nav>
        </header>

        <article className="dashboard-panel p-6 sm:p-10">
          <h1 className="text-3xl font-semibold text-white">{title}</h1>
          <p className="mt-2 text-sm text-slate-500">
            Effective {LEGAL.effectiveDate} · Version {LEGAL.version}
          </p>
          <p className="mt-6 leading-7 text-slate-300">{intro}</p>
          <div className="legal-body mt-8 space-y-8 leading-7 text-slate-300">{children}</div>
        </article>

        <footer className="mt-8 text-center text-xs text-slate-500">
          {LEGAL.appName} · Questions:{' '}
          <a href={`mailto:${LEGAL.contactEmail}`} className="underline">{LEGAL.contactEmail}</a>
        </footer>
      </div>
    </div>
  )
}

export function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3">
      <h2 className="text-xl font-semibold text-white">{title}</h2>
      {children}
    </section>
  )
}

export function List({ items }: { items: React.ReactNode[] }) {
  return (
    <ul className="list-disc space-y-1.5 pl-6">
      {items.map((item, i) => (
        <li key={i}>{item}</li>
      ))}
    </ul>
  )
}

export function ExtLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="text-cyan-700 underline hover:text-cyan-500">
      {children}
    </a>
  )
}
