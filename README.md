# PayPad

PayPad is a native Linux scratchpad for inspecting payloads, sending HTTP requests and keeping local request history. It is designed for quick keyboard-driven work on KDE Plasma.

## Features

- **Inspector** detects JSON, escaped JSON, JWTs, literal cURL commands and plain text. Format or minify JSON, examine JWT claims in local time, or import a supported cURL command into an editable request. Clipboard reads require activation or an explicit action. Existing drafts are protected.
- **HTTP Runner** supports GET, POST, PUT, PATCH and DELETE with headers, JSON or raw bodies, basic or bearer authentication, session variables, cancellation and bounded response previews. Adopt a response token explicitly or export a redacted cURL command.
- **History** stores sanitized request records and reviewed snippets locally. Search, favorite, restore, copy or delete entries. Preferences control retention, the request deadline and history privacy.

## Screenshots

The following images are offscreen captures of the actual Qt widgets with empty editors.

![HTTP Runner at the minimum window size, with request and response panes](docs/evidence/v1-runner-minimum.png)

![Preferences for request history, retention and deadline](docs/evidence/v1-preferences.png)

## Requirements and installation

The validated target is Arch Linux, KDE Plasma 6 and Wayland, with Python 3.14 and distribution-provided Qt/PyQt6 6.12.1. The runtime lock records the packages used on that target. Install from the repository root using a regular user account:

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements-lock.txt
./install.sh
~/.local/bin/paypad --version
```

The installer registers a desktop entry and icon, and installs a private application environment under the user data directory. Quit PayPad and rerun the installer to update.

## Usage

Launch PayPad from the application menu or run `~/.local/bin/paypad --runner`. Use `--inspector` to open Inspector and attempt one clipboard read, or `--toggle` to show or hide the window. In Runner, open **Session** to define template values such as `{{BASE_URL}}` and `{{TOKEN}}`. Restoring a request opens a draft for review.

### Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| Super+Shift+P | Toggle PayPad after assigning the KDE shortcut |
| Ctrl+1 / Ctrl+2 / Ctrl+3 | Inspector / HTTP Runner / History |
| Ctrl+Shift+V | Read clipboard into Inspector |
| Ctrl+Shift+F / Ctrl+Shift+M | Prettify / minify JSON |
| Ctrl+L / Ctrl+K | Focus request URL / history search |
| Ctrl+Enter | Send or cancel in Runner |
| Ctrl+Shift+E | Copy a redacted cURL command in Runner |
| Ctrl+, / Ctrl+Q | Preferences / quit |

To configure the global shortcut, add a command in **System Settings → Keyboard → Shortcuts** using the absolute path to your installed launcher followed by `--toggle`. Assign **Meta+Shift+P** (Super+Shift+P). Installation leaves existing KDE shortcuts and autostart settings intact.

## Architecture and privacy

PyQt6 Widgets and QSS provide the desktop shell. Controllers connect the views to Qt-independent parsers, an HTTPX AsyncClient on a dedicated asyncio thread, and a serialized SQLite worker. The application uses per-user local IPC for repeat launches. See the [architecture baseline](docs/ARCHITECTURE.md) and [design system](docs/DESIGN_SYSTEM.md).

History lives at `${XDG_DATA_HOME:-$HOME/.local/share}/paypad/paypad.db`. Settings use `${XDG_CONFIG_HOME:-$HOME/.config}/paypad/settings.ini`. Session secrets stay in memory. History supports redacted, metadata-only and private modes. SQLite files are owner-only and unencrypted. Review snippets before pinning them.

## Testing and known limitations

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q -ra
```

The v1.0.0 release run recorded **48 passed, 5 skipped, and 14 subtests passed**. Five Unix-socket IPC tests were skipped because the sandbox denied AF_UNIX access. HTTPX transport tests used MockTransport. Install, update and uninstall tests used temporary XDG directories.

- Wayland focus and clipboard access depend on compositor policy. Click the window and use **Read clipboard** or paste manually when needed.
- JWT inspection decodes claims without verifying signatures. The cURL importer accepts a literal subset and never executes the command.
- Response previews are bounded to 1 MiB. Cross-origin redirects are blocked. Redacted exports need review before use.
- The runtime snapshot and installer were validated on the Arch configuration above. Other Linux configurations have not been qualified.

## Uninstall

```sh
"${XDG_DATA_HOME:-$HOME/.local/share}/paypad/app/uninstall.sh"
```

Alternatively, run `./uninstall.sh` from the checkout. Both remove managed application files and preserve your database and settings.

## License

PayPad source, original icons, styles and project documentation are distributed under [GPL-3.0-only](LICENSE). This source release references separately installed dependencies. Their licenses continue to apply to those packages.
