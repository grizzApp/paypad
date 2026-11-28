# PayPad — Architecture Baseline v1.0 (approved)

## Scope and constraints
Offline API & Webhook Scratchpad / Mini-Insomnia GUI Lite. Arch Linux, KDE Plasma 6, Wayland primary, X11 secondary if available. Offline means local inspection, history and snippets; remote requests require a network. v1 sends webhook requests, not an incoming HTTP listener. No account, telemetry or cloud sync. One active request. Frameless resizable window 860×520, tray, single instance, keyboard-first. See DESIGN_SYSTEM.md.

## Stack and module responsibilities
Python 3; PyQt6 Qt Widgets and QSS; httpx.AsyncClient; asyncio in dedicated QThread; sqlite3; dataclasses; stdlib json/base64/datetime/shlex/difflib; QSyntaxHighlighter, QClipboard, QSystemTrayIcon, QLocalServer/QLocalSocket, QSettings; pytest and pytest-qt. PyQt6 license must be reviewed before proprietary distribution (PySide6 alternative requires owner approval).

Target structure (create incrementally):
- `main.py`, `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `requirements-lock.txt`, `install.sh`, `uninstall.sh`, `README.md`, `.gitignore`
- `ui/`: main_window.py, theme.py, shortcuts.py, widgets/, views/, dialogs/
- `core/`: models.py, enums.py, exceptions.py, validators.py, formatters.py, redaction.py, parsers/
- `controllers/`: app_controller.py, inspector_controller.py, request_controller.py, history_controller.py
- `services/`: http_service.py, http_worker.py, clipboard_service.py, session_service.py, ipc_service.py, tray_service.py
- `data/`: database.py, migrations/, repositories/
- `resources/`: icons/, styles/dark.qss, desktop/paypad.desktop
- `tests/`: unit/, integration/, ui/, fixtures/
- `docs/`: architecture, design system, progress, changelog

UI delegates to controllers, which coordinate core, services and repositories. UI never calls HTTP or SQL directly. Core independent of Qt. Keep dependency direction simple; no over-engineering.

## Smart Inspector
On explicit invocation via KDE shortcut, show/activate existing window, then read text clipboard once when active. Detect cURL, JWT (including Bearer prefix), JSON, escaped JSON string, else plain text. Do not automatically overwrite a dirty draft or send a request. Manual paste/read fallback. No hidden clipboard polling. Limit parsing to 1 MiB; background work for large data. Never persist clipboard automatically.
- JWT: decode header/payload base64url safely; show iat/exp/nbf in local time, expiration status Not expired/Expired/Unknown and separate Signature not verified. Handle malformed claims and tokens; never label decoded token cryptographically valid. Copy header/payload/raw; Use as Bearer Token only on user action.
- JSON: validate with clear parsing errors; prettify 2/4 spaces, minify, unescape JSON string, highlighting, copy and explicit pin.
- cURL: parse text without execution. Support -X/--request, -H/--header, -d/--data, --data-raw, inline --data-binary, --json, --url, -u/--user, -L; support URL positional argument and infer method where appropriate. Warn for unsupported/ambiguous flags, shell syntax, file references, multiple transfers; prevent silent semantics changes. No subprocess, expansion, file reads or @file. Import into editable request, never auto-send. Export safely quoted cURL with template or redacted secrets by default; clearly disclose that redacted export needs values filled in.

## HTTP Runner and session
GET/POST/PUT/PATCH/DELETE; URL autocomplete from localhost/loopback history; Body (None/JSON/Raw), Headers (enabled/key/value), Auth (None/Bearer/Basic). Response body and headers, status code, elapsed ms, bytes received, copy. Distinguish truncated preview and actual observed bytes; never claim total size if not fully read. Detect top-level JSON string `token` or `access_token`; one-click explicit use, confirm replacement of existing token. `{{TOKEN}}`, `{{BASE_URL}}`, `{{API_KEY}}`, custom variables. Resolve before request, block unresolved placeholders, preserve templates in history where feasible. Default local session and environment scope; secret values memory-only, clear on quit. Confirm credential reuse across origins. No persistent cookies; prevent implicit cookie reuse between requests. Default HTTP(S) only, verify TLS, redirects off, no automatic retries, trust_env off; redirects explicitly enabled must not leak credentials across origins. Connect 5s, read/write 15s, overall deadline 30s, one request. Stream response with 1 MiB preview/read bound, bounded decoded bytes; handle binary content as unsupported preview/metadata. Status 4xx/5xx are completed transport responses; connection/DNS/TLS/timeout errors are failed. State: Idle → Validating → Sending → Completed/Failed/Cancelled; immutable request snapshot, prevent double send and ignore stale completion. Send becomes Cancel. No implication that cancel rolls back server-side effects.

## Concurrency and lifecycle
Qt main thread owns UI, clipboard, controller and tray. Dedicated HTTP QThread hosts asyncio event loop, reusable AsyncClient created/closed on that loop, thread-safe submission/cancellation via run_coroutine_threadsafe or call_soon_threadsafe. Do not rely on Qt queued slots inside a thread without a running Qt event loop. Results delivered via Qt signals to main thread. Dedicated database worker owns connection; serialized access. Bound work and gracefully cancel/drain/close on shutdown. Esc/close hide to tray, Quit terminates; if no tray available provide a safe visible fallback. QLocalServer/QLocalSocket per-user IPC, minimal activation messages, handle stale socket and simultaneous starts safely. On Wayland, activation/positioning depend on compositor; use activation path supported by KDE/Qt, KDE Window Rules optional, never claim forced positioning/focus works untested. Shortcut defaults Meta+Shift+P, subject to conflicts. Manual paste fallback when clipboard unavailable.

## SQLite schema
Schema version via PRAGMA user_version; migrations transactional; foreign keys on; WAL; parameterized queries; dedicated writer. Timestamps Unix UTC; local display. Integer booleans default 0, check constraints as appropriate. Index history timestamp/pin, environment variable uniqueness. No SQLite encryption claim.

- request_history: id INTEGER PK, title TEXT nullable, method TEXT NOT NULL, url_template TEXT NOT NULL, request_headers TEXT (JSON redacted), request_body TEXT nullable redacted, auth_type TEXT, response_status INTEGER nullable, response_headers TEXT nullable redacted, response_body TEXT nullable redacted, duration_ms INTEGER nullable, response_size INTEGER, execution_status TEXT, error_message TEXT nullable redacted, is_truncated INTEGER DEFAULT 0, is_pinned INTEGER DEFAULT 0, created_at INTEGER NOT NULL. Save on completed/failed/cancelled execution (not mere invalid drafts), except private mode. Pin/favorite, restore, search, export. Retention: unpinned history max 1000 entries and 30 days; pinned exempt. Response storage max 256 KiB per request. Search batches up to 100; keyword plus difflib fuzzy ranking, FTS5 not necessary initially.
- pinned_payloads: id INTEGER PK, title TEXT, payload_type TEXT (JSON/JWT/cURL/Text), content TEXT, description TEXT optional, created_at INTEGER, updated_at INTEGER. Independent of history; mask secrets or explicitly confirm safe redacted content; do not persist raw session JWT by default.
- environments: id INTEGER PK, name TEXT UNIQUE, created_at INTEGER, updated_at INTEGER.
- environment_variables: id INTEGER PK, environment_id INTEGER FK, key TEXT, value TEXT nullable non-secret only, is_secret INTEGER DEFAULT 0, updated_at INTEGER; UNIQUE(environment_id,key). Secret metadata only; actual secret remains in memory.

## Security and privacy
Redact authorization, cookies, set-cookie, API keys, known sensitive query params, password/token-like JSON keys, error text and logs. Heuristic redaction cannot catch everything; include private request mode (no history) and metadata-only mode. Never serialize resolved secret placeholders where template is sufficient. Default sensitive unstructured data handling conservatively; user-only directory/file permissions including database sidecars. No real secrets in fixtures, debug logs or Git. Do not read clipboard while hidden. KWallet deferred.

## Install and configuration
Honor XDG variables. Defaults: app + venv in ~/.local/share/paypad/app and venv; DB ~/.local/share/paypad/paypad.db; settings ~/.config/paypad; cache ~/.cache/paypad; launcher ~/.local/bin/paypad; desktop entry ~/.local/share/applications/paypad.desktop; icons ~/.local/share/icons/hicolor; IPC $XDG_RUNTIME_DIR; optional autostart ~/.config/autostart. User-level idempotent install, preserve data/config on upgrade and uninstall by default. Verify dependency/system compatibility; no sudo by default. Provide KDE shortcut manual instructions first; automate only with tested method and owner authorization. Never edit arbitrary KDE config. Tray menu Show, Inspector, Runner, Preferences, Clear Session Token, Quit.

## Performance and validation
Engineering targets (not measured): warm activation <200ms, cold startup <2s, idle RSS <100 MiB, hidden idle CPU near zero, 1k history search <100ms, 100 KiB JSON formatting <150ms. No prolonged UI blocking during network requests. Test parser edge cases, HTTP mock/local server, cancellation, shutdown, SQLite migrations/retention/search, redaction, UI offscreen and actual KDE manual tests, fresh install/update/uninstall. Measure actual machine when possible and report limitations.

Deferred: incoming webhook receiver, JWT signature verification, HMAC generator, KWallet (v1.1); multipart, collection import, multiple concurrent requests (later). No cloud, collaboration or AI integration.
