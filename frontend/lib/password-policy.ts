/**
 * Password strength policy, mirrored from app/services/password_policy.py so the
 * user sees the result while typing. The server repeats every check; keep the two
 * files in step (a backend test compares COMMON_PASSWORDS).
 */

export const MIN_LENGTH = 8
export const MAX_LENGTH = 64
const MAX_BYTES = 72

export type PasswordRuleId =
  | 'length'
  | 'uppercase'
  | 'lowercase'
  | 'digit'
  | 'special'
  | 'notCommon'
  | 'noPattern'
  | 'notPersonal'

export interface PasswordRule {
  id: PasswordRuleId
  met: boolean
}

export interface PasswordContext {
  email?: string | null
  name?: string | null
}

// prettier-ignore
export const COMMON_PASSWORDS = new Set(`
password passwd pass word secret letmein welcome welcomeback hello hi
admin administrator root user guest login default test tester demo
qwerty qwertyuiop asdf asdfgh asdfghjkl zxcvbnm azerty abc abcd abcdef
iloveyou loveyou love lover princess prince sunshine shadow monkey dragon
football soccer baseball basketball master superman batman spiderman
starwars trustno freedom whatever michael jessica ashley jordan charlie
computer internet google youtube facebook instagram twitter tiktok
samsung iphone apple windows microsoft
jesus jesusislord jesuschrist christ god godisgood blessed amen
ethiopia ethiopian addis addisababa habesha amhara amharic oromo
selam salam abebe yeshi kebede
smmci hilcoe socialmedia monitoring sentiment brandintel
summer winter spring autumn monday friday january
changeme newpassword mypassword yourpassword passphrase
`.split(/\s+/).filter(Boolean))

const KEYBOARD_ROWS = ['qwertyuiop', 'asdfghjkl', 'zxcvbnm', '1234567890']

const LEET: Record<string, string> = {
  '0': 'o', '1': 'i', '3': 'e', '4': 'a', '5': 's', '7': 't',
  '@': 'a', '$': 's', '!': 'i', '|': 'i', '+': 't',
}

const deLeet = (s: string) => s.replace(/[013457@$!|+]/g, (c) => LEET[c] ?? c)

function isCommon(password: string): boolean {
  const lowered = password.toLowerCase()
  const leet = deLeet(lowered)
  let core = deLeet(lowered.replace(/^[^a-z]+|[^a-z]+$/g, '')).replace(/[^a-z]/g, '')
  let letters = leet.replace(/[^a-z]/g, '')
  // A short word inside a mostly non-Latin/digit/symbol password is not "the password".
  if (letters.length * 2 < charCount(password)) letters = ''
  if (core.length * 2 < charCount(password)) core = ''
  if ([lowered, leet, core, letters].some((w) => w && COMMON_PASSWORDS.has(w))) return true
  for (const w of COMMON_PASSWORDS) {
    if (w.length >= 5 && leet.includes(w) && charCount(password) - w.length < 5) return true
  }
  return false
}

function hasSequence(password: string, length = 5): boolean {
  const p = password.toLowerCase()
  for (let i = 0; i + length <= p.length; i++) {
    const chunk = p.slice(i, i + length)
    let up = true
    let down = true
    for (let j = 0; j < length - 1; j++) {
      const d = chunk.charCodeAt(j + 1) - chunk.charCodeAt(j)
      if (d !== 1) up = false
      if (d !== -1) down = false
    }
    if (up || down) return true
    const rev = chunk.split('').reverse().join('')
    if (KEYBOARD_ROWS.some((row) => row.includes(chunk) || row.includes(rev))) return true
  }
  return false
}

function personalParts({ email, name }: PasswordContext): string[] {
  const parts: string[] = []
  if (email && email.includes('@')) {
    const local = email.split('@')[0].toLowerCase()
    parts.push(local, ...local.split(/[._+\-\d]+/))
  }
  if (name) parts.push(...name.toLowerCase().split(/\s+/))
  return [...new Set(parts.filter((p) => p.length >= 4))]
}

const utf8Length = (s: string) => new TextEncoder().encode(s).length
/** Characters as Python counts them (an emoji is one, not two UTF-16 units). */
const charCount = (s: string) => [...s].length

/** Every rule, with whether the password meets it (order = display order). */
export function passwordRules(password: string, context: PasswordContext = {}): PasswordRule[] {
  const lowered = password.toLowerCase()
  const length = charCount(password)
  return [
    { id: 'length', met: length >= MIN_LENGTH && length <= MAX_LENGTH && utf8Length(password) <= MAX_BYTES },
    { id: 'uppercase', met: /\p{Lu}/u.test(password) },
    { id: 'lowercase', met: /\p{Ll}/u.test(password) },
    { id: 'digit', met: /\p{Nd}/u.test(password) },
    { id: 'special', met: /[^\p{L}\p{N}\s]/u.test(password) },
    { id: 'notCommon', met: password.length > 0 && !isCommon(password) },
    {
      id: 'noPattern',
      met: password.length > 0 && !/(.)\1{3,}/.test(lowered) && !hasSequence(password) && new Set([...password]).size >= 5,
    },
    { id: 'notPersonal', met: !personalParts(context).some((p) => lowered.includes(p)) },
  ]
}

/** 0 very weak … 4 strong. Passing every rule gives at least 2 (fair). */
export function passwordScore(password: string, context: PasswordContext = {}): number {
  if (!password) return 0
  const rules = passwordRules(password, context)
  const length = charCount(password)
  if (rules.some((r) => !r.met)) {
    const variety = ['uppercase', 'lowercase', 'digit', 'special'].filter((id) => rules.find((r) => r.id === id)?.met).length
    return length >= MIN_LENGTH && variety >= 3 ? 1 : 0
  }
  let score = 2
  if (length >= 12) score += 1
  if (length >= 16 || (length >= 12 && new Set([...password]).size >= 10)) score += 1
  return Math.min(score, 4)
}

/** The first rule the password breaks, or null when it is acceptable. */
export function firstBrokenRule(password: string, context: PasswordContext = {}): PasswordRuleId | null {
  return passwordRules(password, context).find((r) => !r.met)?.id ?? null
}
