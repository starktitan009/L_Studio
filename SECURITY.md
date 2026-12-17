# Security policy

**Lawlite Studio is a fun, personal project.** Security fixes and patches are provided on a best-effort basis and **may stop at some point after version 9.3.2**. After that, the project is open for anyone to fork and carry on. Contributions in any format are welcome (see Contributing).

## Reporting a vulnerability
Please **do not** open a public issue for something exploitable. Email **starkitdashboard@gmail.com** with:
- what you found and the version (9.2.1 or other),
- steps to reproduce,
- the impact you expect.

Replies are not guaranteed to be fast. If a fix is made it will go into the next patch release (for example 9.2.2, 9.3.1, 9.3.2).

## Versions
| Version line | Status |
|---|---|
| 9.2.x | Fixes on a best-effort basis |
| 9.3.1 – 9.3.2 | Last planned patch releases |
| After 9.3.2 | No security releases promised |

## How the app protects your data
- **API keys** (cloud providers, Tavily, Brave) are encrypted at rest in `vault.dat`. On Windows they use DPAPI, so only your Windows account on this PC can decrypt them. They are never written to `settings.json`, backups or logs.
- **Chats, documents and settings** are stored locally in `%LOCALAPPDATA%\LawliteStudio`. They are **not** encrypted by the app. Use Windows BitLocker or a protected user account if the PC is shared.
- **Network use:** local models go through Ollama on your PC. The app only contacts the internet for things you turn on: web search, cloud models, and model downloads.
- **Model output and web pages are untrusted.** Output is shown as escaped markdown, not run as code.
- The app does not collect telemetry.

## What is out of scope
Problems in Ollama, Qt, cloud providers or your operating system should be reported to those projects.
