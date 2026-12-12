# Code-Referenz: Plugins (`plugins/`)

> **Version:** `v0.1.0.0` | **Module:** 1 | [← Zurück zum Index](../CODE_REFERENZ.md)

Dynamisch geladene Erweiterungen nach Plugin-API v2.1.

## Plugin-Übersicht (`PLUGIN_META`)

| Datei | Name | Version | Kategorie | Modi | Beschreibung |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `shortcut_drawer.py` | Shortcut-Spickzettel (Overlay) | `1.0` | Optik & UI | `alle` | Schnelles Shortcut-Overlay (Umschalt+F1) mit allen aktiven Kern- und Plugin-Kürzeln als Tastenkappen, Live-Suchfilter, direkter Ausführung per Klick und Pin-Modus. |

## Inhaltsverzeichnis

- [`desktop/plugins/shortcut_drawer.py`](#desktoppluginsshortcut-drawerpy) (1021 Z.) — Shortcut-Spickzettel (Overlay-Plugin) für SchreibmaschinePY (Plugin-API v2.1).

---

## `desktop/plugins/shortcut_drawer.py`

Shortcut-Spickzettel (Overlay-Plugin) für SchreibmaschinePY (Plugin-API v2.1).

Blendet per Umschalt+F1 (oder Statusleisten-Button) ein zentriertes, themenadaptives
Overlay mit allen aktuellen Kern- und Plugin-Tastenkürzeln als Tastenkappen ein.
- Live-Suchfilter (Titel, Kürzel, Kategorie, Stichwörter)
- Direkte Ausführung per Klick (oder Enter auf den ersten Treffer)
- Pin-Modus (📌) zum dauerhaften Offenlassen während des Schreibens
- 100 % dynamisch aus Kern + aktiven Plugins, sauberes Aufräumen via ctx.on_unload()

### Klassen

#### `class ShortcutEntry` *(dataclass)* *(Z. 80)*

Ein einzelner Eintrag im Shortcut-Spickzettel.

- **Felder:** `title: str`, `shortcut: str`, `tokens: list[str]`, `category: str`, `source: str`, `keywords: str`, `callback: Callable[[], Any] | None`

#### `class _ShortcutRowButton(QPushButton)` *(Z. 399)*

Klickbare Spickzettel-Zeile: links Befehlsname, rechts edle Tastenkappen-Badges.

- **`__init__(self, entry: ShortcutEntry, on_trigger: Callable[[ShortcutEntry], None], parent = None)`**

#### `class _HostResizeWatcher(QObject)` *(Z. 443)*

Beobachtet Größenänderungen am Hauptfenster/Host, damit die angepinnte Schublade am Blattrand bleibt.

- **`__init__(self, on_resize: Callable[[], None], parent = None)`**
- **`eventFilter(self, obj: QObject, event: QEvent) -> bool`**

#### `class ShortcutOverlayDialog(QWidget)` *(Z. 456)*

Shortcut-Overlay: zentriertes Popup (ungepinnt) oder halbtransparente linke Schublade bis zum Blattrand (angepinnt).

- **`__init__(self, ctx: Any, parent = None)`**
- **`_get_area_widget(self) -> QWidget | None`**
  > Referenzfläche für die Geometrie (centralWidget / Splitter) — wird NICHT als Parent genutzt!
- **`compute_pinned_geometry(self) -> tuple[int, int, int, int]`**
  > Berechnet (x, y, w, h) in MainWindow-Koordinaten links über dem Panel exakt bis zum Blattrand.
- **`reposition_pinned(self) -> None`**
  > Positioniert die angepinnte Schublade exakt links bis zum Blattrand.
- **`apply_theme(self, theme: Any) -> None`**
- **`refresh_entries(self) -> None`**
  > Lädt alle aktuellen Kern- & Plugin-Befehle neu und aktualisiert die Ansicht.
- **`popup_centered(self) -> None`**
  > Aktualisiert alle Kürzel, positioniert Overlay/Schublade passend und fokussiert die Suche.
- **`cleanup(self) -> None`**
  > Entfernt Event-Filter und schließt das Widget sauber.
- **`keyPressEvent(self, event: QKeyEvent) -> None`**

### Funktionen

- **`normalize_shortcut_tokens(raw: str) -> list[str]`** *(Z. 92)*
  > Zerlegt einen Shortcut-String (z. B. 'Ctrl+Shift+T' oder 'Strg++') in saubere Tastenkappen.
- **`format_shortcut_display(raw: str) -> str`** *(Z. 122)*
  > Liefert eine einheitlich normalisierte Textdarstellung (z. B. 'Strg+Umschalt+T').
- **`categorize_entry(title: str, shortcut: str, source: str, keywords: str) -> str`** *(Z. 128)*
  > Ordnet einen Befehl sauber in eine der 5 Spickzettel-Rubriken ein.
- **`_extra_editor_entries(ctx: Any) -> list[ShortcutEntry]`** *(Z. 190)*
  > Ergänzt direkte Editor- & Hauptfenster-Shortcuts, die nicht in get_core_commands() stehen.
- **`collect_shortcut_entries(ctx: Any, *, include_without_shortcut: bool = False) -> list[ShortcutEntry]`** *(Z. 280)*
  > Sammelt live alle Kern-, Editor- und Plugin-Befehle inkl. Callbacks und Tastenkappen.
- **`filter_shortcut_entries(entries: list[ShortcutEntry], query: str) -> list[ShortcutEntry]`** *(Z. 382)*
  > Filtert Shortcut-Einträge case-insensitiv über alle Wörter der Suchanfrage.
- **`register(ctx: Any) -> None`** *(Z. 967)*
  > Registriert das Shortcut-Spickzettel-Overlay samt Statusleisten-Button und on_unload-Hygiene.
