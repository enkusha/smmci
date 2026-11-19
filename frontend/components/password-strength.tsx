"use client"

import { Check, X } from '@/components/ui/icons'
import { useLanguage } from '@/contexts/LanguageContext'
import { passwordRules, passwordScore, type PasswordContext, type PasswordRuleId } from '@/lib/password-policy'

const RULE_LABEL_KEYS: Record<PasswordRuleId, string> = {
  length: 'minChars',
  uppercase: 'uppercase',
  lowercase: 'lowercase',
  digit: 'number',
  special: 'special',
  notCommon: 'notCommon',
  noPattern: 'noPattern',
  notPersonal: 'notPersonal',
}

const BAR_COLOURS = ['bg-rose-500', 'bg-rose-400', 'bg-amber-400', 'bg-emerald-400', 'bg-emerald-500']
const TEXT_COLOURS = ['text-rose-700', 'text-rose-700', 'text-amber-700', 'text-emerald-700', 'text-emerald-700']

/** Translated message for the first rule the password breaks, or null when it is acceptable. */
export function passwordProblems(
  password: string,
  t: (key: string, section?: string) => string,
  context: PasswordContext = {},
): string | null {
  const broken = passwordRules(password, context).find((r) => !r.met)
  return broken ? t(RULE_LABEL_KEYS[broken.id], 'signup') : null
}

/** Strength bar + live checklist shown under every "new password" field. */
export function PasswordStrength({ password, context = {} }: { password: string; context?: PasswordContext }) {
  const { t } = useLanguage()
  if (!password) return null

  const rules = passwordRules(password, context)
  const score = passwordScore(password, context)

  return (
    <div className="mt-2 space-y-2" aria-live="polite">
      <div className="flex items-center gap-3">
        <div className="flex flex-1 gap-1" role="meter" aria-valuemin={0} aria-valuemax={4} aria-valuenow={score} aria-label={t('strengthLabel', 'signup')}>
          {[0, 1, 2, 3].map((i) => (
            <span
              key={i}
              className={`h-1.5 flex-1 rounded-full transition-colors ${i < Math.max(score, 1) ? BAR_COLOURS[score] : 'bg-white/10'}`}
            />
          ))}
        </div>
        <span className={`w-24 text-right text-xs font-semibold ${TEXT_COLOURS[score]}`}>{t(`strength${score}`, 'signup')}</span>
      </div>
      <ul className="grid gap-1 sm:grid-cols-2">
        {rules.map((rule) => (
          <li key={rule.id} className="flex items-start gap-1.5 text-xs">
            {rule.met ? (
              <Check size={12} className="mt-0.5 shrink-0 text-emerald-500" />
            ) : (
              <X size={12} className="mt-0.5 shrink-0 text-rose-500" />
            )}
            <span className={rule.met ? 'text-emerald-700' : 'text-slate-500'}>{t(RULE_LABEL_KEYS[rule.id], 'signup')}</span>
          </li>
        ))}
      </ul>
      {score < 3 && <p className="text-xs text-slate-500">{t('strengthHint', 'signup')}</p>}
    </div>
  )
}
