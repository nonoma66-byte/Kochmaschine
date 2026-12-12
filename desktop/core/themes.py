from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


def get_app_root() -> Path:
    """Nuitka- (--standalone) und dev-sicherer Projekt-/Programmordner."""
    if "__compiled__" in globals() or getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_builtin_themes_dir() -> Path:
    return get_app_root() / "assets" / "themes"


def get_user_themes_dir() -> Path:
    """Schreibbares Benutzerverzeichnis für eigene Themes (%APPDATA%\\<APP_NAME>\\themes bzw. portable)."""
    try:
        from core.settings import get_user_data_dir

        base = get_user_data_dir() / "themes"
    except Exception:
        appdata = os.environ.get("APPDATA")
        if appdata:
            base = Path(appdata) / "KochmaschinePY" / "themes"
        else:
            base = Path.home() / ".config" / "KochmaschinePY" / "themes"
    base.mkdir(parents=True, exist_ok=True)
    return base


def resolve_theme_asset(ref: str, subdirs: tuple[str, ...] = ("",)) -> Path | None:
    """
    Löst einen Dateinamen oder relativen Pfad aus einem Theme Nuitka-sicher auf.
    Suchreihenfolge: absoluter Pfad -> Benutzer-Themes -> Projekt/assets/<subdir> -> Projektordner.
    """
    if not ref or not ref.strip():
        return None
    p = Path(ref.strip())
    if p.is_absolute():
        return p if p.exists() else None

    candidates: list[Path] = [
        get_user_themes_dir() / p,
        get_user_themes_dir() / "assets" / p,
        get_user_themes_dir() / "textures" / p,
    ]
    app_root = get_app_root()
    for sub in subdirs:
        if sub:
            candidates.append(app_root / "assets" / sub / p)
        else:
            candidates.append(app_root / "assets" / p)
    candidates.append(app_root / p)

    for cand in candidates:
        if cand.exists() and cand.is_file():
            return cand
    return None


@dataclass
class Theme:
    key: str
    name: str
    # --- Basis & Papier ---
    desk_bg: str          # Schreibtisch-Hintergrund neben dem Blatt
    paper_bg: str         # Papierfarbe
    paper_border: str     # Feine Blattkante
    text_fg: str          # Haupttext
    dim_fg: str           # Abgeblendete Absätze im Fokus-Modus
    marker_fg: str        # Abgeblendete Djot-Syntaxzeichen (*, _, #)
    # --- Djot-Syntax ---
    heading_fg: str       # Überschriften
    footnote_fg: str      # Fußnoten
    comment_fg: str       # {% Lektoratsnotizen %}
    highlight_bg: str     # {=Textmarker=}
    sup_sub_fg: str       # ^hoch^ / ~tief~
    container_fg: str     # ::: Container
    code_fg: str          # Codeblöcke & Inline-Code
    code_bg: str          # Dezenter Code-Hintergrund
    selection_bg: str     # Textauswahl
    # --- Oberfläche ---
    toolbar_bg: str       # Werkzeugleiste & Seitenleiste
    toolbar_border: str
    toolbar_fg: str
    button_hover: str
    button_checked: str
    # --- Lektorat, Rechtschreibung & Mikrotypografie ---
    insert_fg: str = "#2E7D32"       # {+eingefügt+}
    delete_fg: str = "#B23B3B"       # {-gestrichen-}
    spellcheck_fg: str = "#C83E37"   # Rechtschreib-Wellenlinie
    nbsp_bg: str = "#D7E6F5"         # Festes Leerzeichen (U+00A0)
    thinspace_bg: str = "#E6DCF5"    # Schmales Leerzeichen (U+202F / U+2009)
    # --- Mechanik-Akzente ---
    ruler_tint: str = "#EFECE2"      # Tönung des Acryl-Zeilenlineals
    ribbon_accent: str = "#B23B3B"   # Farbband-/Typengabel-Akzent
    typebar_style: str = "classic"   # classic | brass | laser | image | <plugin-style>
    typebar_color: str = ""          # Optionale Effektfarbe (z. B. Laserstrahl #FF2A4B)
    # --- Optionale Grafik-, Textur-, Sound- & Schrift-Profile ---
    font_family: str = ""            # Leer = Standard-Schriftart
    chassis_image: str = ""          # Leer = Standard typenwerk.jpg / "none" = aus
    typebar_image: str = ""          # Leer = Vektor-Typenhebel (sonst PNG oder SVG)
    paper_texture: str = ""          # Optionales nahtloses Papierkorn-Bild
    desk_texture: str = ""           # Optionale Schreibtisch-Textur (Holz/Filz/Schiefer)
    splash_image: str = ""           # Optionale Startgrafik pro Theme
    sound_key: str = ""              # Leer = Standard assets/sounds/key.wav
    sound_bell: str = ""             # Leer = Standard assets/sounds/bell.wav


BUILTIN_THEMES: dict[str, Theme] = {
    "buero": Theme(
        key="buero",
        name="Büro (Standard)",
        desk_bg="#E4E7EB",
        paper_bg="#FFFFFF",
        paper_border="#CBD2D9",
        text_fg="#1F2933",
        dim_fg="#9AA5B1",
        marker_fg="#B0BAC5",
        heading_fg="#1A5FB4",
        footnote_fg="#0B6E99",
        comment_fg="#7B8794",
        highlight_bg="#FFF3B0",
        sup_sub_fg="#6B4C9A",
        container_fg="#2F7D4C",
        code_fg="#334E68",
        code_bg="#F0F4F8",
        selection_bg="#CCE0F5",
        toolbar_bg="#F5F7FA",
        toolbar_border="#D9E2EC",
        toolbar_fg="#243B53",
        button_hover="#E4ECF4",
        button_checked="#CFDCEB",
        insert_fg="#2E7D32",
        delete_fg="#C62828",
        spellcheck_fg="#D32F2F",
        nbsp_bg="#DCEEFF",
        thinspace_bg="#EAE2FA",
        ruler_tint="#F0F4F8",
        ribbon_accent="#1A5FB4",
        typebar_style="classic",
        typebar_image="typenhebel_stahl.svg",
        chassis_image="none",
        splash_image="splash_buero.jpg",
    ),
    "historiker": Theme(
        key="historiker",
        name="Der Historiker (Hell)",
        desk_bg="#2F4236",
        paper_bg="#F6F1E5",
        paper_border="#C7BBA4",
        text_fg="#2B2620",
        dim_fg="#ABA18F",
        marker_fg="#BEB4A2",
        heading_fg="#7B2428",
        footnote_fg="#204A6E",
        comment_fg="#7D7466",
        highlight_bg="#EFE0A8",
        sup_sub_fg="#6B4878",
        container_fg="#3E6349",
        code_fg="#3A506B",
        code_bg="#EBE3D2",
        selection_bg="#D8CCB4",
        toolbar_bg="#EDE6D6",
        toolbar_border="#D5CBB6",
        toolbar_fg="#362F27",
        button_hover="#E1D8C3",
        button_checked="#CFC3AA",
        insert_fg="#2E6B38",
        delete_fg="#A62E2E",
        spellcheck_fg="#B8332A",
        nbsp_bg="#D4E2EA",
        thinspace_bg="#E2D8E6",
        ruler_tint="#EDE6D6",
        ribbon_accent="#7B2428",
        typebar_style="classic",
        typebar_image="typenhebel_stahl.svg",
    ),
    "steampunk": Theme(
        key="steampunk",
        name="Fantasy / Steampunk",
        desk_bg="#181C19",
        paper_bg="#25231F",
        paper_border="#493F31",
        text_fg="#E6DFD0",
        dim_fg="#756E61",
        marker_fg="#6E6659",
        heading_fg="#D4A459",
        footnote_fg="#7FA8A1",
        comment_fg="#8D8576",
        highlight_bg="#594A26",
        sup_sub_fg="#C48B9F",
        container_fg="#84A97C",
        code_fg="#B8C4A8",
        code_bg="#2E2B25",
        selection_bg="#4A3E2C",
        toolbar_bg="#1E201D",
        toolbar_border="#3A352C",
        toolbar_fg="#DDD4C3",
        button_hover="#2D2B25",
        button_checked="#443B2B",
        insert_fg="#7EC482",
        delete_fg="#E06C65",
        spellcheck_fg="#E06C65",
        nbsp_bg="#2F4447",
        thinspace_bg="#47364B",
        ruler_tint="#2E2B25",
        ribbon_accent="#C89B54",
        typebar_style="brass",
        typebar_image="typenhebel_messing.svg",
    ),
    "scifi": Theme(
        key="scifi",
        name="Sci-Fi / Orbital",
        desk_bg="#0F131A",
        paper_bg="#161C26",
        paper_border="#283548",
        text_fg="#DCE7F3",
        dim_fg="#586980",
        marker_fg="#4E6078",
        heading_fg="#4FC3F7",
        footnote_fg="#80DEEA",
        comment_fg="#70849E",
        highlight_bg="#24425C",
        sup_sub_fg="#B388FF",
        container_fg="#69F0AE",
        code_fg="#82B1FF",
        code_bg="#1D2533",
        selection_bg="#26405E",
        toolbar_bg="#131822",
        toolbar_border="#243042",
        toolbar_fg="#C9D8E8",
        button_hover="#1E2736",
        button_checked="#29384F",
        insert_fg="#69F0AE",
        delete_fg="#FF5252",
        spellcheck_fg="#FF4D6D",
        nbsp_bg="#1E3A5F",
        thinspace_bg="#352954",
        ruler_tint="#1A2230",
        ribbon_accent="#FF2A4B",
        typebar_style="laser",
        typebar_color="#FF2A4B",
        splash_image="splash_scifi.jpg",
    ),
    "krimi": Theme(
        key="krimi",
        name="Krimi / Noir",
        desk_bg="#17181B",
        paper_bg="#232529",
        paper_border="#3B3E45",
        text_fg="#E0E1E4",
        dim_fg="#646870",
        marker_fg="#5C6068",
        heading_fg="#DF4B4B",
        footnote_fg="#8FA8C8",
        comment_fg="#828791",
        highlight_bg="#543232",
        sup_sub_fg="#B58BAE",
        container_fg="#84A88B",
        code_fg="#A6B4C4",
        code_bg="#2B2E34",
        selection_bg="#4D2B2E",
        toolbar_bg="#1C1D20",
        toolbar_border="#32353B",
        toolbar_fg="#D2D4D8",
        button_hover="#2A2C31",
        button_checked="#4A282B",
        insert_fg="#76BA7B",
        delete_fg="#E55353",
        spellcheck_fg="#E55353",
        nbsp_bg="#2B3D4F",
        thinspace_bg="#453047",
        ruler_tint="#26282D",
        ribbon_accent="#C62828",
        typebar_style="classic",
        typebar_image="typenhebel_stahl.svg",
    ),
    "papier": Theme(
        key="papier",
        name="Papier (Klassik)",
        desk_bg="#DCD6CA",
        paper_bg="#F7F4EC",
        paper_border="#C8C1B4",
        text_fg="#2B2A27",
        dim_fg="#B8B2A6",
        marker_fg="#C4BEB2",
        heading_fg="#6B3E26",
        footnote_fg="#2A6F97",
        comment_fg="#8A857C",
        highlight_bg="#F3E5AB",
        sup_sub_fg="#7A5195",
        container_fg="#4A7C59",
        code_fg="#3D5A80",
        code_bg="#EAE5D9",
        selection_bg="#D8CEB8",
        toolbar_bg="#EFECE2",
        toolbar_border="#DFD9CA",
        toolbar_fg="#3B3934",
        button_hover="#E2DCCB",
        button_checked="#D2C8B2",
        insert_fg="#2E7D32",
        delete_fg="#B23B3B",
        spellcheck_fg="#C83E37",
        nbsp_bg="#D7E6F5",
        thinspace_bg="#E6DCF5",
        ruler_tint="#EFECE2",
        ribbon_accent="#B23B3B",
        typebar_style="classic",
        typebar_image="typenhebel_stahl.svg",
    ),
    "sepia": Theme(
        key="sepia",
        name="Sepia (Vintage)",
        desk_bg="#CFC3AE",
        paper_bg="#F2E8D5",
        paper_border="#BDAF96",
        text_fg="#33291E",
        dim_fg="#A89A84",
        marker_fg="#B8AA93",
        heading_fg="#7A3E1D",
        footnote_fg="#345E7D",
        comment_fg="#7F7363",
        highlight_bg="#E8D28B",
        sup_sub_fg="#6F4A84",
        container_fg="#496B4B",
        code_fg="#47596B",
        code_bg="#E6D9C2",
        selection_bg="#D4C2A3",
        toolbar_bg="#E8DCC6",
        toolbar_border="#CFC1A8",
        toolbar_fg="#3D3124",
        button_hover="#DBCCB2",
        button_checked="#C9B798",
        insert_fg="#2E6B30",
        delete_fg="#A63636",
        spellcheck_fg="#B83B33",
        nbsp_bg="#D5DFDF",
        thinspace_bg="#DFD5E3",
        ruler_tint="#E8DCC6",
        ribbon_accent="#9E332B",
        typebar_style="classic",
        typebar_image="typenhebel_stahl.svg",
    ),
    "nacht": Theme(
        key="nacht",
        name="Nacht (Dunkel)",
        desk_bg="#18191B",
        paper_bg="#232528",
        paper_border="#36393F",
        text_fg="#E2DED6",
        dim_fg="#61656C",
        marker_fg="#595D64",
        heading_fg="#D99B66",
        footnote_fg="#6FA8DC",
        comment_fg="#7E848C",
        highlight_bg="#544B27",
        sup_sub_fg="#B48EAD",
        container_fg="#8FBC8F",
        code_fg="#88A9C3",
        code_bg="#2C2F34",
        selection_bg="#3D4450",
        toolbar_bg="#1E2023",
        toolbar_border="#31343A",
        toolbar_fg="#D0CCC4",
        button_hover="#2D3036",
        button_checked="#3D424B",
        insert_fg="#6FBF73",
        delete_fg="#E06C75",
        spellcheck_fg="#E06C75",
        nbsp_bg="#2E4257",
        thinspace_bg="#423354",
        ruler_tint="#2A2D33",
        ribbon_accent="#D99B66",
        typebar_style="classic",
        typebar_image="typenhebel_stahl.svg",
    ),
}


def _theme_from_dict(key: str, data: dict) -> Theme:
    """Erstellt ein Theme mit sicheren Fallbacks für fehlende oder leere Standardfelder."""
    builtin_ref = BUILTIN_THEMES.get(key)
    base = asdict(builtin_ref if builtin_ref is not None else BUILTIN_THEMES["papier"])
    valid_keys = set(base.keys())
    inherit_when_empty = {"typebar_image", "splash_image"}
    for k, v in data.items():
        if k in valid_keys and isinstance(v, str):
            if k in inherit_when_empty and not v.strip():
                continue
            base[k] = v

    raw_tb = str(data.get("typebar_image", "")).strip()
    if not raw_tb:
        style = str(base.get("typebar_style", "classic")).strip().lower()
        if style == "brass":
            base["typebar_image"] = "typenhebel_messing.svg"
        elif style == "laser":
            base["typebar_image"] = ""
        elif not base.get("typebar_image"):
            base["typebar_image"] = "typenhebel_stahl.svg"

    base["key"] = key
    if not base.get("name"):
        base["name"] = key
    return Theme(**base)


def load_all_themes(themes_dir: Path | None = None) -> dict[str, Theme]:
    """
    Lädt Themes in der Reihenfolge:
    1. Eingebaute Themes
    2. Mitgelieferte .json-Themes aus assets/themes/
    3. Benutzer-Themes aus %APPDATA%\\KochmaschinePY\\themes\\ (dürfen überschreiben)
    """
    themes = dict(BUILTIN_THEMES)
    dirs = [themes_dir if themes_dir is not None else get_builtin_themes_dir(), get_user_themes_dir()]

    for folder in dirs:
        if not folder or not folder.exists():
            continue
        for json_file in sorted(folder.glob("*.json")):
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    themes[json_file.stem] = _theme_from_dict(json_file.stem, data)
            except (OSError, TypeError, json.JSONDecodeError):
                continue

    return themes


def sanitize_theme_key(name: str) -> str:
    """Erzeugt aus einem Theme-Namen einen sicheren Dateinamen (ohne .json)."""
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip().lower()).strip("_")
    return slug or "mein_theme"


def save_user_theme(theme: Theme) -> Path:
    """Speichert ein Theme als .json im schreibbaren Benutzer-Theme-Ordner."""
    key = sanitize_theme_key(theme.key or theme.name)
    theme.key = key
    target = get_user_themes_dir() / f"{key}.json"
    target.write_text(
        json.dumps(asdict(theme), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return target


def is_user_theme(key: str) -> bool:
    return (get_user_themes_dir() / f"{key}.json").exists()


def delete_user_theme(key: str) -> bool:
    """Löscht eine Benutzer-Theme-Datei (eingebaute Themes bleiben erhalten)."""
    target = get_user_themes_dir() / f"{key}.json"
    if target.exists():
        target.unlink()
        return True
    return False