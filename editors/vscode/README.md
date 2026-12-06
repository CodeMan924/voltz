# Voltz for Visual Studio Code

Syntax highlighting, bracket matching, comment toggling and auto-indent for
`.voltz` files.

## Install from this folder

The simplest route is to package the extension with `vsce` and install the
resulting `.vsix`:

```powershell
cd editors/vscode
npx @vscode/vsce package
code --install-extension voltz-language-1.2.0.vsix
```

For development, open this folder in VS Code and press **F5** to launch an
Extension Development Host, then open any `.voltz` file.

The extension is intentionally tiny: one TextMate grammar and one language
configuration file.
