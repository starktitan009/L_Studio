# Privacy & data

- **Where data lives:** `%LOCALAPPDATA%\LawliteStudio` on your PC: chats (`studio.sqlite3`), documents, settings, hardware profile and the encrypted `vault.dat`.
- **Secrets:** API keys are encrypted (Windows DPAPI where available). See Security.
- **No telemetry:** the app does not send usage data to the author or anyone else.
- **Local models:** prompts stay on your PC and go only to Ollama on `localhost`.
- **Web search (optional):** your search queries are sent to the search engine used (DuckDuckGo and others, Tavily or Brave if you add a key, or Wikipedia as a fallback), and pages are fetched from the sites found.
- **Cloud models (optional):** your messages and any attached images are sent to the provider you choose and handled under that provider's terms and billing.
- **Model downloads:** models are downloaded from the Ollama library by Ollama.
- **Deleting data:** Settings > Data & privacy has "Delete all chats". You can also delete the data folder.
