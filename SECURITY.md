# Security Policy — NaukriSaathi

## Supported Versions

NaukriSaathi is under active development. Security fixes are applied to the
current production version only.

## Reporting a Vulnerability

If you discover a security issue, please report it **privately** — do not
open a public GitHub issue for security matters.

**Contact:**
- Email: **privexchat@gmail.com**
- Subject: `[SECURITY] NaukriSaathi — <brief description>`

Please include:
- A clear description of the vulnerability
- Steps to reproduce, with as much detail as possible
- The potential impact (data exposure, payment bypass, etc.)
- Your contact details for follow-up

I aim to acknowledge valid reports within **72 hours** and will keep you
informed of remediation progress. Reporters who follow this policy will be
credited (with permission) once the issue is fixed. There is no formal bug
bounty at this time.

## Ground rules

Please stick to **passive discovery** — things you notice as a normal user
of the bot or by reading the published source code. Do not actively scan,
fuzz, brute-force credentials, or attempt to exploit live systems: real
workers' and employers' personal data lives behind them, and unauthorised
access to computer systems is an offence under the IT Act, 2000 (India)
and equivalent laws elsewhere. If you want to test something more invasive,
email first and ask — written authorisation for good-faith research is
realistic to get.

## Scope

**In scope:**
- Authentication or authorisation bypass in the bot or admin panel
- Payment flow vulnerabilities (Razorpay integration)
- Data exposure affecting worker or employer records (PII leakage)
- Webhook spoofing or injection vulnerabilities
- Prompt-injection paths that reach beyond the intended extraction output
- Access to the private verification-ID storage bucket

**Out of scope:**
- Theoretical or unverified vulnerabilities
- Issues requiring physical access to infrastructure
- Social engineering
- Denial-of-service attacks
- Issues in third-party services (WhatsApp, Razorpay, Supabase, Groq) —
  report those to the respective vendors

---

*NaukriSaathi — built by Hemansh · privexchat@gmail.com*
