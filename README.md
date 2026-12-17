# Lawlite Studio

[Repository](https://github.com/starktitan009/L_Studio) · [Issues](https://github.com/starktitan009/L_Studio/issues) · Apache-2.0 · by Batna Lohith

A private AI workspace for Windows. Chat with models that run **on your own PC** through [Ollama](https://ollama.com), search the web, attach PDFs and images, and optionally use cloud models (OpenAI, Claude, Gemini, Perplexity, OpenRouter and more) from the same window.

> **Fun project.** Security fixes and patches may stop after version **9.3.2**. Contributions in any format are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## Features
- ChatGPT-style interface with 16 themes (dark, light, OLED and more), Recents, Projects and a collapsible sidebar
- Local models through Ollama, with a **Models** page: stats for installed models, download cards for the rest, hardware-aware recommendations
- Fast model switching: picking a model unloads the old one and loads the new one in the background
- **Web search** that reads pages and cites sources, with several engines and fallbacks
- Drag and drop (or paste) PDFs, Word, Excel, text, code and images; export any chat as a PDF
- Knowledge base (search your own documents), model compare, agent mode
- **Cloud models and your own providers**, with API keys **encrypted on your PC** (Windows DPAPI)
- Profile, custom instructions, cinematic startup with optional music, and a lot of settings

## Quick start (Windows 10/11)
1. Install **Python 3.11+** from [python.org](https://www.python.org/downloads/) (tick "Add to PATH") and **Ollama** from [ollama.com/download](https://ollama.com/download).
2. Download this repository as a ZIP, or clone it: `git clone https://github.com/starktitan009/L_Studio.git`
3. Double-click **`START_LAWLITE.bat`**. The first run installs the requirements; later runs open the app straight away.
4. Enter your name, let it scan your hardware, then open **Models** and download a model that suits your PC.

## Build the Windows app
`build\build_windows.bat` creates `dist\LawliteStudio\LawliteStudio.exe` with PyInstaller and, if [Inno Setup](https://jrsoftware.org/isinfo.php) is installed, a `LawliteStudio-Setup-<version>.exe` installer. Pushing a tag such as `v9.2.1` also builds both on GitHub Actions (`.github/workflows/build-windows.yml`) and attaches them to a release.

## Versions
Releases go 9.2.1, 9.2.2, 9.3.1, 9.3.2 and so on. See [CHANGELOG.md](CHANGELOG.md).

## Your data
Chats, documents and settings stay in `%LOCALAPPDATA%\LawliteStudio`. API keys are encrypted in `vault.dat`. Nothing is sent anywhere unless you turn on web search or a cloud provider. Details: [docs/PRIVACY.md](docs/PRIVACY.md).

## Intro music
**No music is bundled with this repository.** The startup works fine without it. If you want a startup sound, use a track you own or have the right to use:
- put it in `personal_audio/` and name it `L_theme.mp3` (it is picked up automatically), or
- pick any audio file in **Settings > Startup & sound** (mp3, wav, ogg, m4a, flac).

The author's own build uses a short fan-made edit of the *Death Note* "L" theme. For reference only, to hear the style of clip it is (not a download source): <https://www.youtube.com/shorts/LNmIZ3Yg3c4>. That audio belongs to its original creators and rights holders; no licence in this repository covers it, all rights remain with them, and it is not included here. If you want that sound, use your own legally obtained copy (for example from the official soundtrack).

Free-to-use alternatives: YouTube Audio Library, Pixabay Music, Free Music Archive (check each track's licence). Anything in `personal_audio/` is git-ignored, so your own track is never uploaded by accident.

## Contributing, security, licence
- [CONTRIBUTING.md](CONTRIBUTING.md): any format is welcome, AI help is fine, please keep core files stable and add new things as new files
- [SECURITY.md](SECURITY.md): how to report a problem and what is (and isn't) promised
- [LICENSE](LICENSE): Apache License 2.0, see also [NOTICE](NOTICE) and [docs/THIRD_PARTY_NOTICES.md](docs/THIRD_PARTY_NOTICES.md)

## Disclaimer
The name "Lawlite" and the blackletter "L" logo are inspired by a character from *Death Note*. Lawlite Studio is an independent fan-made project and is not affiliated with, endorsed by, or sponsored by the creators or publishers of *Death Note*. *Death Note* and all related names, characters, music and artwork are the property of their respective owners, who keep all rights to them. The Apache-2.0 licence in this repository covers only the Lawlite Studio source code, not any third-party material.
