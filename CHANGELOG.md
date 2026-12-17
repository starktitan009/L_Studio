# Changelog

Version numbers: 9.2.1 (this release), then 9.2.2, 9.3.1, 9.3.2 and so on.

## Unreleased
- Renamed from Lawliet Studio to **Lawlite Studio**, with a new "L" logo and app icon. The old data folder (`%LOCALAPPDATA%\LawlietStudio`) is copied to `LawliteStudio` on first run, so chats, documents, settings and saved API keys carry over; the old folder is left untouched. The "Lawliet Dark" theme becomes "Lawlite Dark".
- Startup splash is now a rounded card (corners straighten as it grows to full screen), fades in softly, and uses smoother easing for the grow, logo expand and final fade.
- Fixed the account menu: Settings, Themes, Cloud models & API keys and About now open the matching Settings tab (they were off by one after the Profile tab was added). Tabs are opened by name from now on.
- The intro music file is no longer included; see README > Intro music.

## 9.2.1
- API keys, Tavily and Brave keys are now encrypted at rest (Windows DPAPI, with a Fernet key-file fallback). Old plain-text keys are migrated automatically and removed from settings.json and providers.json.
- Settings > Cloud & API keys: add any number of your own providers (name, base URL, API format, key).
- About: author details, and in-app viewers for the Licence (Apache-2.0), Contributing, Security policy, Privacy & data, Third-party software and Contact.
- Round download button with a count bubble and progress ring; tap it for the download panel.
- Deleting a chat is instant (the slow full backup on every delete is gone) and has a "Don't ask me again" option; the next chat opens automatically.
- Drag and drop fixed: files dropped on the chat are received directly; the overlay can no longer get stuck.
- Smoother cinematic startup (the main window is prepared before the animation, and the animation window no longer uses transparency).
- Profile page redesigned; settings fields sit next to their labels.
- Added: Ollama-not-found helper dialog, PyInstaller spec, Inno Setup installer script, GitHub Actions build, GitHub-ready repository files.

- Rebuilt as a multi-workspace local desktop application.
- Added heuristic model routing and per-category preferred models.
- Added local document knowledge base and retrieval context.
- Added bounded agent mode (retrieval + optional web search; no arbitrary shell execution).
- Added optional DuckDuckGo web search for time-sensitive prompts.
- Added image attachment support for Ollama vision models.
- Added PDF, DOCX, TXT, Markdown, CSV, XLSX and source-code ingestion.
- Added model comparison, projects, settings, backups and monitoring.

## V7
- Real RAG: documents are chunked and embedded with `nomic-embed-text`; hybrid semantic + keyword search; numbered citations and a Sources list under answers. Existing V6 documents are re-indexed automatically on start.
- Thinking panels: reasoning from qwen3 / deepseek-r1 / gpt-oss is shown dimmed while streaming and saved as a collapsible "Show reasoning" block.
- Parallel chats: every chat has its own generation job; switch chats while others keep running (● marks busy chats). Stop button, memory warning before loading a model that will not fit.
- Model compare now runs both models simultaneously.
- Your V6 chats and documents are kept (same data folder).

## V8
- First-run hardware check (CPU, RAM type/speed, GPU/VRAM, SSD, free space) with a recommendation report.
- Model Store: curated catalog, per-PC fit rating and speed estimate, recommended picks, one-click download with progress/ETA, cancel/resume, delete, custom tag download.
- Quant-aware catalog (Q4 and Q8 builds) and optional quantised context-cache memory saver.
- Settings: memory-saver checkbox. Tools menu: Model Store, Hardware check.
- Data folder unchanged, so V6/V7 chats and documents carry over.
- ChatGPT-style UI: new web-based chat renderer, rounded composer with tool toggles, flat sidebar with Recents, neutral dark theme.
- Web search pipeline: Auto/On/Off, model-written queries, page reading, numbered sources, Tavily/Brave optional keys, DuckDuckGo HTML fallback.
- Whole-chat PDF export (code highlighting, maths, sources).
- Drag and drop and paste for files and images, attachment chips, image downscaling.
- KaTeX maths rendering bundled in app/assets.

## Lawlite Studio 9.0
- Renamed to Lawlite Studio with the new L logo, app icon and intro animation; first-run welcome and greeting.
- New flat sidebar with Recents, collapse and auto-hide, profile menu; menu bar replaced by shortcuts.
- Settings rebuilt (General, Appearance, Models & performance, Web search, Cloud & API keys, Data, About). Fixes Settings not opening in V8.
- 16 themes including OLED.
- Models page with per-model stats and Download cards; floating minimisable download manager.
- Model switching unloads the old model and preloads the new one off the UI thread; Ollama polling moved off the UI thread (fixes lag).
- Cloud providers (OpenAI-compatible and Anthropic) in the model picker.
- Data folder moved to LawliteStudio (old data copied automatically).

## Lawlite Studio 9.1
- Cinematic startup with maximise transition and music; fast/off modes and audio controls.
- System prompt carries identity, PC date/time and profile instructions; old "Lohith" names are migrated away.
- Web search: more engines, retries, Wikipedia fallback, results placed before the question, visible failure notice, Test button.
- Sidebar redesign (width setting, projects, smooth slide). Settings expanded to 10 pages with profile picture.
- Models page: stat grid background fixed; speed estimate for custom mixture-of-experts models.
- Enter-to-send option, CPU threads, models kept loaded, chat width, themed title bar.
