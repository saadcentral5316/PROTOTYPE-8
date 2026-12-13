NEXORA STUDIO 4.1 — AI PROVIDER SETUP
====================================

AI is an optional live integration. The application never bundles an API key,
never sends it to browser JavaScript, and never stores it in SQLite.

Windows PowerShell (for this terminal session only):

  $env:OPENAI_API_KEY = "YOUR_PROVIDER_API_KEY"
  $env:OPENAI_MODEL = "gpt-4o-mini"
  .\START_NEXORA_WEBSITE.bat

If you prefer a persistent user environment variable, use Windows Environment
Variables settings. Avoid putting the key in the website source, ZIP, screenshots,
Git repository, or messages. Restart the terminal after changing environment
variables. A provider account and billable API access may be required.

Optional OpenAI-compatible settings:
  OPENAI_BASE_URL  defaults to https://api.openai.com/v1
  OPENAI_MODEL     defaults to gpt-4o-mini

The AI endpoint uses /chat/completions. Some providers may use a different API
shape and may need an adapter. The app sends the user's prompt and a small set of
aggregate workspace counts/totals (lead count, new lead count, active/overdue
projects, open tasks, unpaid INR invoice total, expenses INR total). It does not
send client names, email addresses, message history, uploaded files, or passwords.

AI can draft text and offer suggestions only. It cannot create or update records,
send email/WhatsApp, collect payments, or take other actions. Verify all generated
content before using it. API calls can incur provider charges.

If no key is configured, the AI chat returns a clear setup error. Rule-based
business insights remain available without a provider key.
