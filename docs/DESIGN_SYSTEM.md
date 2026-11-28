# PayPad — Approved UI/UX baseline v1.0

Native developer utility inspired by KRunner, Raycast, Insomnia and Nordic/Ant-Dark. Compact, keyboard-first, calm, utilitarian; not a SaaS dashboard. No heavy sidebar/menu bar, gradients, glassmorphism, glow, excessive shadows, generic bento or decorative icons. Local consistent SVG monoline icons. Use native Qt widgets and QSS; tokens centralized in ui/theme.py and resources/styles/dark.qss, no duplicated hardcoded values where avoidable.

## Tokens
- Background #191C21; surface #20242B; editor #15181D; border #353B46
- Primary text #ECEFF4; muted #929CA9; accent #81A1C1
- Success #A3BE8C; warning #EBCB8B; error #BF616A
- Syntax number #B48EAD; key #88C0D0; string #A3BE8C
- UI Inter 12–13 logical px (fallback Noto Sans); code JetBrains Mono 12–13 (fallback monospace)
- Window 860×520 logical px; minimum 720×460, resizable. Outer padding 16, component gap 8–12, section gap 16, radius 4–6, border 1, inputs 32–36, title bar 44, footer 34. Respect scaling, focus visibility, contrast, and OS font fallback.

## Layout contract
Custom frameless title bar: PayPad identity left, compact session/status and window controls right; accessible drag/resize where supported by KDE, no force focus hacks. Horizontal workspace navigation Inspector | HTTP Runner | History; QStackedWidget. Footer: contextual shortcut hints, state. Preferences and environment variables in lightweight dialogs.

Inspector: format-detection banner and contextual actions (Use as Bearer Token, import cURL); two-column source and output editors, JWT header/payload selectable or stacked, timestamp and signature status clearly separated, formatting/copy/pin actions; use QPlainTextEdit and QSyntaxHighlighter. Dirty text is protected; explicit paste fallback. No raw secrets shown in notifications.

HTTP Runner: Method dropdown, expanding URL input with QCompleter, Send/Cancel button; resizable horizontal QSplitter (roughly 50/50). Left request tabs Body/Headers/Auth; right response body/headers with status, ms, bytes, copy. Token-detected banner with Use token, masked token display where practical. HTTP 2xx green, 3xx blue, 4xx amber, 5xx red; status text always visible. Preserve drafts when changing workspace. Header table with enabled/key/value; native editors, no unnecessary nested cards.

History: search field, All/Pinned filter and compact request/snippet list, method/status/title/URL/time; detail preview with restore, pin, export, delete actions. QAbstractListModel/QListView preferred. No heavyweight permanent sidebar. Settings dialog for privacy, history, timeout and session management. Empty, loading, malformed, cancelled and error states must be clear.

## Shortcuts
Global Meta+Shift+P toggle; internal Ctrl+1/2/3 workspace; Ctrl+Enter send; Ctrl+L URL; Ctrl+Shift+B use bearer; Ctrl+Shift+F prettify; Ctrl+Shift+M minify; Ctrl+Shift+C copy output; Ctrl+Shift+E export cURL; Ctrl+K history search; Ctrl+Shift+P pin; Ctrl+N new request; Ctrl+, preferences; Ctrl+Shift+V reread clipboard; Ctrl+Shift+X cancel; Esc dismiss popup first then hide; Ctrl+Q quit. Standard editing shortcuts untouched. Keep bindings contextual, avoid collisions. Shortcut and tray behavior require actual KDE validation.

## Visual review
Phase 1 must establish actual desktop shell (placeholder content allowed), theme, navigation, focus/resize and tray; Phase 2 Inspector; Phase 3 Runner; Phase 4 History and settings. Capture/review actual app at default/minimum size when possible. If screenshot capture isn't available, ask owner to provide screenshot; never fabricate one or mark visual review passed. No unsolicited redesign. Approved colors/layout are binding unless owner approves change.
