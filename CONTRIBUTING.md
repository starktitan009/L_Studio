# Contributing

Thanks for wanting to help with Lawlite Studio! This is a fun project, so the rules are light.

## You can contribute in any format
Code, bug reports, ideas, themes, translations, documentation, screenshots, tests, or a fork of your own. Using AI tools to help is fine. I only ask that you read and test what you submit.

## Please keep the core stable
The core files make the app work, and small changes there can break a lot:
`main.py`, `config.py`, `storage.py`, `vault.py`, `chatview.py`, `worker.py`, `providers.py`.

- Please **don't rewrite or reformat core files**.
- **Add new things as new files or modules** (for example a new page, theme, provider or tool) and connect them with the smallest hook you can.
- If a core change is really needed, open an issue first so we can talk about it.
- Match the existing style and keep changes focused.

## How to submit
1. Fork the repository (https://github.com/starktitan009/L_Studio) and create a branch.
2. Make your change and run the app (`START_LAWLITE.bat`) to check it.
3. Open a pull request that says what changed and why.

## Licence
By contributing you agree that your contribution is licensed under the Apache License 2.0, the same as the project.

## Questions
Open an issue at https://github.com/starktitan009/L_Studio/issues or email starkitdashboard@gmail.com.
