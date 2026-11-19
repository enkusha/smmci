# app/services/password_policy.py
"""
Password strength policy — the single source of the rules that every new
password must pass (sign-up, password reset, change password).

The website mirrors these rules in frontend/lib/password-policy.ts so users
see the result while typing; the server check here is the one that counts.

Required rules:
  1. 8–64 characters, and at most 72 bytes (bcrypt only uses 72 bytes)
  2. at least one uppercase letter, one lowercase letter, one digit and
     one special character
  3. not a common or easily guessed password, also when written with
     digits/symbols around it or in leetspeak (e.g. "P@ssw0rd2024!")
  4. no 4 identical characters in a row, no run of 5 sequential characters
     (12345, abcde, qwert) and at least 5 different characters
  5. does not contain the user's name or the name part of their email

Strength score (0–4) for the meter: Very weak, Weak, Fair, Good, Strong.
A password that passes every rule is at least "Fair".
"""
from __future__ import annotations

import re

MIN_LENGTH = 8
MAX_LENGTH = 64
MAX_BYTES = 72

STRENGTH_LABELS = ("Very weak", "Weak", "Fair", "Good", "Strong")

# Common passwords and easily guessed words, compared after removing leading/
# trailing digits and symbols and undoing leetspeak. Keep in step with
# COMMON_PASSWORDS in frontend/lib/password-policy.ts (a test checks this).
COMMON_PASSWORDS = frozenset("""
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
""".split())

KEYBOARD_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm", "1234567890")

_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t",
                       "@": "a", "$": "s", "!": "i", "|": "i", "+": "t"})


def _normalise(password: str) -> tuple[str, str]:
    """(word with leetspeak undone, letters-only core without leading/trailing digits/symbols)."""
    lowered = password.lower()
    stripped = re.sub(r"^[^a-z]+|[^a-z]+$", "", lowered)
    return lowered.translate(_LEET), re.sub(r"[^a-z]", "", stripped.translate(_LEET))


def _is_common(password: str) -> bool:
    leet, core = _normalise(password)
    letters = re.sub(r"[^a-z]", "", leet)
    # A short word inside a mostly non-Latin/digit/symbol password is not "the password".
    if len(letters) * 2 < len(password):
        letters = ""
    if len(core) * 2 < len(password):
        core = ""
    if any(w in COMMON_PASSWORDS for w in (password.lower(), leet, core, letters) if w):
        return True
    # A common word with only a few characters around it ("Password#77").
    return any(len(w) >= 5 and w in leet and len(password) - len(w) < 5 for w in COMMON_PASSWORDS)


def _has_sequence(password: str, length: int = 5) -> bool:
    p = password.lower()
    for i in range(len(p) - length + 1):
        chunk = p[i:i + length]
        if all(ord(chunk[j + 1]) - ord(chunk[j]) == 1 for j in range(length - 1)):
            return True
        if all(ord(chunk[j]) - ord(chunk[j + 1]) == 1 for j in range(length - 1)):
            return True
        if any(chunk in row or chunk in row[::-1] for row in KEYBOARD_ROWS):
            return True
    return False


def _personal_parts(email: str | None, name: str | None) -> list[str]:
    parts: list[str] = []
    if email and "@" in email:
        local = email.split("@", 1)[0].lower()
        parts += [local] + re.split(r"[._+\-\d]+", local)
    if name:
        parts += re.split(r"\s+", name.lower())
    return sorted({p for p in parts if len(p) >= 4}, key=len, reverse=True)


def password_problems(password: str, *, email: str | None = None, name: str | None = None) -> list[str]:
    """Every rule the password breaks, as user-facing messages (empty list = acceptable)."""
    problems: list[str] = []
    if len(password) < MIN_LENGTH:
        problems.append(f"Password must be at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH or len(password.encode("utf-8")) > MAX_BYTES:
        problems.append(f"Password must be at most {MAX_LENGTH} characters.")
    if not any(c.isupper() for c in password):
        problems.append("Password must contain at least one uppercase letter.")
    if not any(c.islower() for c in password):
        problems.append("Password must contain at least one lowercase letter.")
    if not any(c.isdigit() for c in password):
        problems.append("Password must contain at least one digit.")
    if not any(not c.isalnum() and not c.isspace() for c in password):
        problems.append("Password must contain at least one special character (e.g. ! @ # $ %).")
    if password and _is_common(password):
        problems.append("Password is too common or easy to guess. Choose something less predictable.")
    if re.search(r"(.)\1{3,}", password.lower()):
        problems.append("Password must not repeat the same character 4 or more times in a row.")
    elif _has_sequence(password):
        problems.append("Password must not contain sequences such as 12345, abcde or qwert.")
    if password and len(set(password)) < 5:
        problems.append("Password must contain at least 5 different characters.")
    lowered = password.lower()
    if any(part in lowered for part in _personal_parts(email, name)):
        problems.append("Password must not contain your name or email address.")
    return problems


def first_problem(password: str, *, email: str | None = None, name: str | None = None) -> str | None:
    problems = password_problems(password, email=email, name=name)
    return problems[0] if problems else None


def strength_score(password: str, *, email: str | None = None, name: str | None = None) -> int:
    """0 (very weak) … 4 (strong). Passing every rule gives at least 2 (Fair)."""
    if not password:
        return 0
    if password_problems(password, email=email, name=name):
        variety = sum(bool(re.search(p, password)) for p in (r"[A-Z]", r"[a-z]", r"\d", r"[^A-Za-z0-9\s]"))
        return 1 if len(password) >= MIN_LENGTH and variety >= 3 else 0
    score = 2
    if len(password) >= 12:
        score += 1
    if len(password) >= 16 or (len(password) >= 12 and len(set(password)) >= 10):
        score += 1
    return min(score, 4)


def strength_label(score: int) -> str:
    return STRENGTH_LABELS[max(0, min(score, 4))]
