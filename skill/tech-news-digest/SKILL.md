---
name: tech-news-digest
description: Fetches the latest technology news from public RSS feeds and writes a polished bilingual (Arabic + English) daily digest with per-article summaries, highlights, and source links. Use when the user asks for a daily tech news report, a tech news digest, an AI or startup news roundup, or a summary of today's technology headlines in Arabic, English, or both.
when_to_use: |
  - User asks for a daily or weekly technology news report, digest, or roundup
  - User wants today's tech, AI, or startup headlines summarized in Arabic and/or English
  - User wants the report saved as a Markdown file, optionally delivered to Telegram
  - Do NOT use for open-ended web research that is not about recent news
---

# Tech News Digest — التقرير التقني اليومي

Turn live RSS feeds into a readable, bilingual daily brief. The bundled Python
script collects and filters articles; **you (the agent)** write the summaries
and the highlights, so the user needs no LLM API key.

## What the user gets

- A Markdown report named `tech-news-digest-YYYY-MM-DD.md` saved in the working directory
- Highlights (3–5 sentences) in English and Arabic
- Every article summarized in 2–3 sentences per language, with its source and link
- Optional Telegram delivery (only when the user asks and provides a bot token)

## Defaults (use these unless the user says otherwise)

| Setting | Default |
|---|---|
| Languages | Both English and Arabic |
| Time window | Last 24 hours |
| Max articles | 20 (max 10 per feed) |
| Feeds | TechCrunch, The Verge, Wired, Ars Technica, Hacker News |
| Filters | None (all topics) |

## Workflow

1. **Clarify scope only when needed.** If the user did not specify language,
   window, topic filters, or number of articles, go ahead with the defaults.
   Accept requests such as "only AI and security", "last 48 hours", "10
   articles", "Arabic only", or "use these feeds: ...".

2. **Collect articles.** Run the bundled script from the folder that contains
   this `SKILL.md` (use `python3` on Linux/macOS, `python` on Windows):

   ```bash
   python3 scripts/fetch_news.py --hours 24 --max 20 --output articles.json
   ```

   Useful options: `--include ai,openai` / `--exclude crypto,sponsored`,
   `--max-per-feed 10`, `--feed "Name=https://example.com/feed/"` (repeatable),
   `--now 2026-01-15T08:00:00Z` (reproducible window). Run
   `python3 scripts/fetch_news.py --help` for the full list.

   The script prints JSON to stdout and writes the same JSON to `--output`.
   Each article has `source`, `title`, `description`, `link`, and `published`.
   If a feed fails, the script warns on stderr and continues with the rest.

   **If Python or the script is not available** (for example, a hosted agent
   that only loads this Markdown file), fetch each feed URL with your own web
   fetch tool, extract the item title, link, publication date, and short
   description, apply the window and filters yourself, and continue from step 3.

3. **Read the articles.** Work only from the collected titles, descriptions,
   and links. Never open every article unless the user asks for deeper research.

4. **Summarize.** For each article write:
   - **English:** 2–3 concise sentences covering the main idea and why it matters.
   - **Arabic:** 2–3 sentences in clear Modern Standard Arabic.
   - Do not invent facts, numbers, or quotes that are not in the source text.
   - Keep product names, company names, and links unchanged.
   - If the description is empty or very short, state only what the headline
     reports; do not guess details.

   Then write highlights in both languages: 3–5 sentences describing the main
   trends across today's articles (not a list of every headline).

5. **Assemble the report.** Follow `references/report-template.md` exactly.
   Group articles by source and keep the order returned by the script
   (newest first for dated items). Use the report date from the script output
   (UTC date unless the user asks for another timezone).

6. **Save the report** as `tech-news-digest-YYYY-MM-DD.md` in the current
   working directory, or at a path the user names. Tell the user the file path
   and show a short preview (title, highlights, and article count).

7. **Optional Telegram delivery.** Only when the user asks to send the report
   to Telegram. The user must provide their own bot token and chat ID through
   environment variables so the secret is never written into a file:

   ```bash
   TELEGRAM_BOT_TOKEN="..." TELEGRAM_CHAT_ID="..." \
     python3 scripts/send_telegram.py tech-news-digest-YYYY-MM-DD.md
   ```

   Never hardcode, echo, or save the token. If the variables are missing, ask
   the user for them or skip delivery. Use `--dry-run` to preview the message
   parts without sending anything.

## Rules

- Do not modify the bundled scripts unless the user asks.
- Do not install packages; the scripts use only the Python standard library.
- Keep the report readable: no raw HTML, no walls of text, always keep links.
- If zero articles match the window and filters, say so clearly and suggest a
  wider `--hours` window or removing filters; do not fabricate a report.
- Reply to the user in the language they used, even though the report is bilingual.
