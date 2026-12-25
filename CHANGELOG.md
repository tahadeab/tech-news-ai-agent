# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Portable Agent Skill package (`skill/tech-news-digest/`): `SKILL.md`, a standard-library-only RSS/Atom collector with keyword filters, an optional Telegram sender, and report/feed references. Summaries are written by the host agent, so no LLM API key is needed.
- GitHub Actions CI workflow and grouped Dependabot configuration.
- Security policy, issue/PR templates, and README status badges.

### Security
- Enabled secret scanning, push protection, and private vulnerability reporting.
- Protected the default branch against deletion and force pushes.

### Added
- Initial public version: Autonomous bilingual AI agent that aggregates tech news from RSS feeds, summarizes articles with an LLM, and formats reports for Telegram.
