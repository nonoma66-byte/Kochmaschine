"""Qt-freier Regel-Konverter für Web- (JSON-LD), JSON- (Tandoor/Mealie) & Freitext-Rezepte (Spec 004).

Erzeugt strikt regelkonformes Cooklang gemäß CONSTITUTION.md §3:
- YAML-Frontmatter mit `title`, `author`, `source`, `servings`, `yield`, `prep time`, `cook time`,
  `rest time`, `course`, flachen Nährwerten (`calories`, `protein`, `carbohydrate`, `fat`) und
  einzeiligen Komma-`tags`.
- Sektionen ausschließlich mit `== Abschnitt ==`.
- Dezimalzahlen mit Punkt (`1.5`), feste Mengen mit `=` (`@Öl{=1%EL}`), Leitungswasser ohne `@`,
  Timer-Einheiten nach `%` nur `s`, `min`, `h`, keine `cooklang-rs`-Sonderzeichen (`@-`, `@+`, `@&`, `|`).
- Einmal-Annotation: Jede Zutat aus der Zutatenliste wird maximal beim ersten Treffer mit Menge
  annotiert; nicht zugeordnete Zutaten landen sauber in `== Vorbereitung ==`.
- Null Qt-Abhängigkeiten und null harte ML-Abhängigkeiten (optionaler `EntitySpan`-Boost für GLiNER).
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

from cooklang_core.frontmatter import parse_tags, render_cook_document, split_frontmatter_detailed
from cooklang_core.parser import format_quantity, normalize_unit

# ---------------------------------------------------------------------------
# Datenmodelle
# ---------------------------------------------------------------------------


@dataclass
class ParsedIngredientLine:
    """Strukturierte Darstellung einer geparsten Zutatenzeile."""

    raw: str
    name: str
    quantity: float | None = None
    quantity_text: str = ""
    unit: str = ""
    note: str = ""
    fixed: bool = False
    is_tap_water: bool = False


@dataclass
class ImportSection:
    """Ein Rezept-Abschnitt vor dem Rendern in Cooklang."""

    name: str = ""
    steps: list[str] = field(default_factory=list)


@dataclass
class ImportedRecipeData:
    """Format-unabhängiges Zwischenmodell für importierte Rezepte."""

    title: str = ""
    author: str = ""
    source: str = ""
    servings: float | None = None
    yield_text: str = ""
    prep_time: str = ""
    cook_time: str = ""
    rest_time: str = ""
    course: str = ""
    nutrition: dict[str, str] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    ingredients: list[ParsedIngredientLine] = field(default_factory=list)
    sections: list[ImportSection] = field(default_factory=list)
    image_url: str = ""
    notes: list[str] = field(default_factory=list)
    format_detected: str = ""


@dataclass(frozen=True)
class EntitySpan:
    """Generische NER-Spanne (z. B. aus optionalem GLiNER-Turbo ohne ML-Abhängigkeit in core/)."""

    start: int
    end: int
    text: str
    label: str
    score: float = 1.0


@dataclass
class ImportResult:
    """Ergebnis eines Import-Laufs inkl. fertigem Cooklang-Quelltext & Diagnose-Hinweisen."""

    cook_text: str
    data: ImportedRecipeData
    matched_ingredients: list[str] = field(default_factory=list)
    unmatched_ingredients: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    used_entities: bool = False


# ---------------------------------------------------------------------------
# Konstanten & Regex-Bausteine
# ---------------------------------------------------------------------------

_UNICODE_FRACTIONS: dict[str, float] = {
    "¼": 0.25,
    "½": 0.5,
    "¾": 0.75,
    "⅐": 1.0 / 7.0,
    "⅑": 1.0 / 9.0,
    "⅒": 0.1,
    "⅓": 1.0 / 3.0,
    "⅔": 2.0 / 3.0,
    "⅕": 0.2,
    "⅖": 0.4,
    "⅗": 0.6,
    "⅘": 0.8,
    "⅙": 1.0 / 6.0,
    "⅚": 5.0 / 6.0,
    "⅛": 0.125,
    "⅜": 0.375,
    "⅝": 0.625,
    "⅞": 0.875,
}
_FRACTION_CHARS = "".join(_UNICODE_FRACTIONS.keys())

_EXTRA_GERMAN_UNITS: dict[str, str] = {
    "pck": "Pck.",
    "pck.": "Pck.",
    "pkt": "Pck.",
    "pkt.": "Pck.",
    "päckchen": "Pck.",
    "paeckchen": "Pck.",
    "packung": "Pck.",
    "packungen": "Pck.",
    "tüte": "Pck.",
    "tuete": "Pck.",
    "tüten": "Pck.",
    "dose": "Dose",
    "dosen": "Dosen",
    "glas": "Glas",
    "gläser": "Gläser",
    "glaeser": "Gläser",
    "scheibe": "Scheibe",
    "scheiben": "Scheiben",
    "blatt": "Blatt",
    "blätter": "Blätter",
    "blaetter": "Blätter",
    "stange": "Stange",
    "stangen": "Stangen",
    "stiel": "Stiel",
    "stiele": "Stiele",
    "stängel": "Stängel",
    "staengel": "Stängel",
    "handvoll": "Handvoll",
    "hände": "Handvoll",
    "msp": "Msp.",
    "msp.": "Msp.",
    "messerspitze": "Msp.",
    "messerspitzen": "Msp.",
    "spritzer": "Spritzer",
    "schuss": "Schuss",
    "becher": "Becher",
    "kugel": "Kugel",
    "kugeln": "Kugeln",
    "kopf": "Kopf",
    "köpfe": "Köpfe",
    "flasche": "Flasche",
    "flaschen": "Flaschen",
    "knolle": "Knolle",
    "knollen": "Knollen",
    "stückchen": "Stk.",
    "kleine": "Stk.",
    "große": "Stk.",
    "mittlere": "Stk.",
    "mittelgroße": "Stk.",
    "tropfen": "Tropfen",
    "würfel": "Würfel",
    "wuerfel": "Würfel",
    "ringe": "Ringe",
    "ast": "Zweig",
    "äste": "Zweige",
    "zweiglein": "Zweig",
    "bund": "Bund",
    "bündel": "Bund",
    "el": "EL",
    "tl": "TL",
}

_ALL_KNOWN_UNITS: frozenset[str] = frozenset(
    {
        "g",
        "gr",
        "gr.",
        "gram",
        "grams",
        "gramm",
        "kg",
        "kilo",
        "kilogram",
        "kilogramm",
        "mg",
        "ml",
        "milliliter",
        "millilitre",
        "cl",
        "dl",
        "l",
        "liter",
        "litre",
        "el",
        "esslöffel",
        "essloeffel",
        "tbsp",
        "tbsp.",
        "tablespoon",
        "tablespoons",
        "tl",
        "teelöffel",
        "teeloeffel",
        "tsp",
        "tsp.",
        "teaspoon",
        "teaspoons",
        "stk",
        "stk.",
        "stück",
        "stueck",
        "pc",
        "pcs",
        "piece",
        "pieces",
        "prise",
        "prisen",
        "pinch",
        "pinches",
        "bund",
        "bunch",
        "zehe",
        "zehen",
        "clove",
        "cloves",
        "zweig",
        "zweige",
        "tasse",
        "tassen",
        "cup",
        "cups",
        *_EXTRA_GERMAN_UNITS.keys(),
    }
)

_FIXED_UNITS: frozenset[str] = frozenset({"prise", "prisen", "msp", "msp.", "spritzer", "schuss", "tropfen"})
_FIXED_KEYWORDS_RE = re.compile(
    r"\b(?:zum\s+(?:an)?braten|zum\s+ausbacken|zum\s+einfetten|zum\s+fetten|"
    r"zum\s+bestreuen|zum\s+garnieren|zum\s+servieren|zum\s+beträufeln|"
    r"zum\s+abschmecken|nach\s+geschmack|nach\s+belieben|etwas|ein\s+wenig|"
    r"n\.\s*b\.|n\.\s*g\.)\b",
    re.IGNORECASE,
)
_EXCLUDED_WATER_RE = re.compile(
    r"\b(?:rosen|mineral|kokos|sprudel|orangenblüten|orangenblueten|soda|tonic|"
    r"reis|gurken|blumen|lavendel|selters|tafel|heil)wasser\b",
    re.IGNORECASE,
)
_TAP_WATER_RE = re.compile(
    r"^(?:(?:kaltes|warmes|heißes|heisses|lauwarmes|kochendes|frisches|stilles|klar\w*|etwas)\s+)*"
    r"(?:leitungs|koch|nudel|pasta)?wasser$",
    re.IGNORECASE,
)

_ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<years>\d+(?:[.,]\d+)?)Y)?"
    r"(?:(?P<months>\d+(?:[.,]\d+)?)M)?"
    r"(?:(?P<weeks>\d+(?:[.,]\d+)?)W)?"
    r"(?:(?P<days>\d+(?:[.,]\d+)?)D)?"
    r"(?:T(?:(?P<hours>\d+(?:[.,]\d+)?)H)?"
    r"(?:(?P<minutes>\d+(?:[.,]\d+)?)M)?"
    r"(?:(?P<seconds>\d+(?:[.,]\d+)?)S)?)?$",
    re.IGNORECASE,
)

_RE_BULLET_PREFIX = re.compile(r"^\s*(?:[-*•·▪▸–—]+|\d+[.)])\s+")
_RE_LEADING_QTY = re.compile(
    rf"^(?P<qty>(?:\d+\s+[{_FRACTION_CHARS}])"
    rf"|(?:\d+\s+\d+\s*/\s*\d+)"
    rf"|(?:\d+\s*[-–—]\s*\d+(?:[.,]\d+)?)"
    rf"|(?:\d+\s+bis\s+\d+(?:[.,]\d+)?)"
    rf"|(?:\d+(?:[.,]\d+)?\s*/\s*\d+)"
    rf"|(?:\d+[{_FRACTION_CHARS}])"
    rf"|(?:[{_FRACTION_CHARS}])"
    rf"|(?:\d+(?:[.,]\d+)?))\s*",
    re.IGNORECASE,
)
_RE_LEADING_CA = re.compile(r"^(?:ca\.?|circa|etwa|ungefähr|rund|gut|knapp|~)\s*", re.IGNORECASE)
_RE_LEADING_NUM_UNIT_CHECK = re.compile(r"^(?:(\d+(?:[.,]\d+)?)\s*)")

_RE_MD_HEADING_PREFIX = re.compile(r"^\s*#{1,6}\s*")
_RE_MD_BOLD = re.compile(r"\*\*([^*\n]+)\*\*")
_RE_MD_ITALIC = re.compile(r"(?<!\*)\*([^*\n]+)\*(?!\*)")
_RE_MD_UNDERLINE = re.compile(r"__([^_\n]+)__")
_RE_APPROX_TILDE = re.compile(r"~(?=\s*\d|\s+[A-Za-zÄÖÜäöüß])")
_RE_ISOLATED_TILDE = re.compile(r"(?<!\w)~(?!\s*[^{}\n]*\{)")
_RE_HTML_BLOCK_BREAK = re.compile(r"<\s*(?:br\s*/?|/p|/div|/li|/tr|/h[1-6])\s*>", re.IGNORECASE)
_RE_HTML_TAG = re.compile(r"<[^>]+>")

_RE_COOKLANG_TOKEN = re.compile(
    r"[@#~][^{}\n@#]*\{[^{}\n]*\}(?:\([^)\n]*\))?"
)
_RE_TIME_EXPR = re.compile(
    r"(?<!\w)(?P<qty>\d+(?:[.,]\d+)?(?:\s*[-–—]\s*\d+(?:[.,]\d+)?)?|"
    rf"[{_FRACTION_CHARS}]|\d+\s+[{_FRACTION_CHARS}]|\d+\s*/\s*\d+)\s*"
    r"(?P<unit>sekunden|sekunde|sek\.?|sec\.?|seconds?|second|"
    r"minuten|minute|min\.?|minutes?|"
    r"stunden|stunde|std\.?|hours?|hour|h)(?![A-Za-zÄÖÜäöüß])",
    re.IGNORECASE,
)
_RE_SERVINGS_TEXT = re.compile(
    r"(?:für\s+)?(\d+(?:[.,]\d+)?)\s*(?:[-–—]\s*\d+\s*)?"
    r"(?:personen|pers\.?|portionen|port\.?|servings?|people|stück|stk\.?|gläser|glaeser)?",
    re.IGNORECASE,
)
_RE_SERVINGS_LINE = re.compile(
    r"^(?:ergibt|für|reicht\s+für|portionen|servings|yield)\s*:?\s*(.+)$",
    re.IGNORECASE,
)
_RE_INGREDIENTS_HEADER = re.compile(
    r"^(?:zutaten(?:\s+für\s+.+)?|ingredients)\s*:?\s*$",
    re.IGNORECASE,
)
_RE_STEPS_HEADER = re.compile(
    r"^(?:zubereitung|vorbereitung|anleitung|schritte|so\s+wird(?:'s|\s+es)\s+gemacht|"
    r"instructions|preparation|directions|method)\s*:?\s*$",
    re.IGNORECASE,
)
_RE_NOTES_HEADER = re.compile(
    r"^(?:tipps?|hinweise?|notizen|notes?|anmerkungen?)\s*:?\s*$",
    re.IGNORECASE,
)
_RE_SUB_SECTION_HEADER = re.compile(
    r"^(?:für\s+(?:die|den|das)\s+.+|außerdem|zum\s+(?:garnieren|servieren|dekorieren|überbacken))\s*:?\s*$",
    re.IGNORECASE,
)

# Bekannte deutsche Küchengeräte (längere Ausdrücke zuerst gegen Teilwort-Treffer)
DEFAULT_COOKWARE_TERMS: tuple[str, ...] = (
    "Heißluftfritteuse",
    "Küchenmaschine",
    "Kartoffelpresse",
    "Knoblauchpresse",
    "Schneidebrett",
    "Pfannenwender",
    "Rührschüssel",
    "Auflaufform",
    "Salatschleuder",
    "Schneebesen",
    "Sparschäler",
    "Messbecher",
    "Küchenwaage",
    "Küchenmesser",
    "Großer Topf",
    "Große Pfanne",
    "Stabmixer",
    "Standmixer",
    "Handmixer",
    "Pürierstab",
    "Kochlöffel",
    "Muffinform",
    "Springform",
    "Kastenform",
    "Tarteform",
    "Römertopf",
    "Dampfgarer",
    "Schnellkochtopf",
    "Backpapier",
    "Backblech",
    "Backofen",
    "Grillpfanne",
    "Schmorpfanne",
    "Bratpfanne",
    "Schmortopf",
    "Nudeltopf",
    "Stieltopf",
    "Nudelholz",
    "Teigschaber",
    "Schaumlöffel",
    "Schöpfkelle",
    "Durchschlag",
    "Küchensieb",
    "Feinsieb",
    "Muskatreibe",
    "Käsereibe",
    "Mikrowelle",
    "Schüssel",
    "Bräter",
    "Pfanne",
    "Topf",
    "Mixer",
    "Sieb",
    "Wok",
    "Mörser",
    "Reibe",
    "Messer",
    "Ofen",
    "Waage",
    "Herd",
    "Grill",
)

# Häufige unregelmäßige deutsche Plural-/Stammformen für Zutaten-Matching
_GERMAN_INFLECTION_VARIANTS: dict[str, tuple[str, ...]] = {
    "ei": ("ei", "eier", "eiern"),
    "zwiebel": ("zwiebel", "zwiebeln"),
    "knoblauchzehe": ("knoblauchzehe", "knoblauchzehen", "knoblauch"),
    "zehe": ("zehe", "zehen"),
    "möhre": ("möhre", "möhren", "karotte", "karotten"),
    "karotte": ("karotte", "karotten", "möhre", "möhren"),
    "kartoffel": ("kartoffel", "kartoffeln"),
    "tomate": ("tomate", "tomaten"),
    "gurke": ("gurke", "gurken"),
    "nudel": ("nudel", "nudeln"),
    "bohne": ("bohne", "bohnen"),
    "erbse": ("erbse", "erbsen"),
    "linse": ("linse", "linsen"),
    "pilz": ("pilz", "pilze", "pilzen"),
    "champignon": ("champignon", "champignons"),
    "apfel": ("apfel", "äpfel", "äpfeln"),
    "zitrone": ("zitrone", "zitronen"),
    "limette": ("limette", "limetten"),
    "orange": ("orange", "orangen"),
    "blatt": ("blatt", "blätter", "blättern"),
    "lorbeerblatt": ("lorbeerblatt", "lorbeerblätter", "lorbeerblättern"),
    "nuss": ("nuss", "nüsse", "nüssen"),
    "walnuss": ("walnuss", "walnüsse", "walnüssen"),
    "haselnuss": ("haselnuss", "haselnüsse", "haselnüssen"),
    "mandel": ("mandel", "mandeln"),
    "kräuter": ("kräuter", "kräutern"),
    "kraut": ("kraut", "kräuter", "kräutern"),
    "paprika": ("paprika", "paprikaschote", "paprikaschoten"),
    "lauchzwiebel": ("lauchzwiebel", "lauchzwiebeln", "frühlingszwiebel", "frühlingszwiebeln"),
    "frühlingszwiebel": ("frühlingszwiebel", "frühlingszwiebeln", "lauchzwiebel", "lauchzwiebeln"),
    "erdbeere": ("erdbeere", "erdbeeren"),
    "himbeere": ("himbeere", "himbeeren"),
    "heidelbeere": ("heidelbeere", "heidelbeeren", "blaubeere", "blaubeeren"),
    "traube": ("traube", "trauben"),
    "olive": ("olive", "oliven"),
    "kaper": ("kaper", "kapern"),
    "sardelle": ("sardelle", "sardellen"),
    "garnele": ("garnele", "garnelen"),
    "schalotte": ("schalotte", "schalotten"),
    "stange": ("stange", "stangen"),
    "stiel": ("stiel", "stiele", "stielen"),
    "nelke": ("nelke", "nelken"),
    "chili": ("chili", "chilischote", "chilischoten"),
    "chilischote": ("chilischote", "chilischoten", "chili"),
    "avocado": ("avocado", "avocados"),
    "zucchini": ("zucchini", "zucchinis"),
    "aubergine": ("aubergine", "auberginen"),
    "pflaume": ("pflaume", "pflaumen"),
    "birne": ("birne", "birnen"),
    "kirsche": ("kirsche", "kirschen"),
    "zwetschge": ("zwetschge", "zwetschgen"),
    "walnusskern": ("walnusskern", "walnusskerne", "walnusskernen"),
    "kürbiskern": ("kürbiskern", "kürbiskerne", "kürbiskernen"),
    "pinienkern": ("pinienkern", "pinienkerne", "pinienkernen"),
    "sonnenblumenkern": ("sonnenblumenkern", "sonnenblumenkerne", "sonnenblumenkernen"),
    "toast": ("toast", "toastscheibe", "toastscheiben"),
    "brötchen": ("brötchen",),
}

_STOP_NAME_MODIFIERS: frozenset[str] = frozenset(
    {
        "frische",
        "frischer",
        "frisches",
        "getrocknete",
        "getrockneter",
        "getrocknetes",
        "gemahlene",
        "gemahlener",
        "gemahlenes",
        "kleine",
        "kleiner",
        "kleines",
        "große",
        "großer",
        "großes",
        "mittelgroße",
        "mittelgroßer",
        "mittelgroßes",
        "mittlere",
        "mittlerer",
        "mittleres",
        "feine",
        "feiner",
        "feines",
        "gehackte",
        "gehackter",
        "gehacktes",
        "geriebene",
        "geriebener",
        "geriebenes",
        "geschälte",
        "geschälter",
        "geschältes",
        "gewürfelte",
        "gewürfelter",
        "gewürfeltes",
        "reife",
        "reifer",
        "reifes",
        "bio",
        "kaltes",
        "warmes",
        "heißes",
    }
)


# ---------------------------------------------------------------------------
# Bereinigung & Normalisierung
# ---------------------------------------------------------------------------


def _clean_text(text: str) -> str:
    """Entfernt HTML-Reste, Markdown-Formatierungen & isolierte Tilden sauber."""
    if not text:
        return ""
    s = html.unescape(str(text))
    s = _RE_HTML_BLOCK_BREAK.sub("\n", s)
    s = _RE_HTML_TAG.sub(" ", s)
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    s = _RE_MD_HEADING_PREFIX.sub("", s)
    s = _RE_MD_BOLD.sub(r"\1", s)
    s = _RE_MD_UNDERLINE.sub(r"\1", s)
    s = _RE_MD_ITALIC.sub(r"\1", s)
    # Ungefähre Tilden (`~ 20 Min.`, `~150 g`) in `ca. ` umwandeln, niemals isolierte `~`
    s = _RE_APPROX_TILDE.sub("ca. ", s)
    s = _RE_ISOLATED_TILDE.sub("ca.", s)
    # Mehrfache Leerzeichen pro Zeile glätten
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")]
    return "\n".join(ln for ln in lines if ln).strip()


def _clean_single_line(text: str) -> str:
    return re.sub(r"\s+", " ", _clean_text(text)).strip()


def _sanitize_cooklang_name(name: str) -> str:
    """Entfernt Zeichen, die in Cooklang-`@Name{}`/`#Name{}` verboten oder fehleranfällig sind."""
    s = _clean_single_line(name)
    s = s.replace("{", "(").replace("}", ")").replace("|", "/").replace("@", "").replace("#", "")
    s = s.replace("~", "ca. ")
    s = re.sub(r"\s+", " ", s).strip(" ,;:-•·")
    return s


def _sanitize_note(note: str) -> str:
    s = _clean_single_line(note)
    s = s.replace("(", "[").replace(")", "]").replace("{", "").replace("}", "").replace("|", "/")
    return s.strip(" ,;:")


def _format_decimal_dot(value: float) -> str:
    return format_quantity(value).replace(",", ".")


def _parse_numeric_token(raw: str) -> tuple[float | None, str]:
    """Parst Brüche, Unicode-Brüche, gemischte Zahlen, Bereiche & Dezimalkommas."""
    s = (raw or "").strip()
    if not s:
        return None, ""

    # Bereich wie "1-2" oder "1 bis 2" -> obere Grenze / erste Zahl? Erste Zahl als konservativer Start,
    # Bereich wird vom Aufrufer ggf. als Notiz gesichert.
    m_range = re.match(r"^(\d+(?:[.,]\d+)?)\s*(?:[-–—]|bis)\s*(\d+(?:[.,]\d+)?)$", s, re.IGNORECASE)
    if m_range:
        val = float(m_range.group(1).replace(",", "."))
        return val, f"{m_range.group(1).replace(',', '.')}-{m_range.group(2).replace(',', '.')}"

    # "1 ½" oder "1½"
    m_mixed_uni = re.match(rf"^(\d+)\s*([{_FRACTION_CHARS}])$", s)
    if m_mixed_uni:
        val = float(m_mixed_uni.group(1)) + _UNICODE_FRACTIONS[m_mixed_uni.group(2)]
        return val, ""

    # Einzelner Unicode-Bruch "½"
    if len(s) == 1 and s in _UNICODE_FRACTIONS:
        return _UNICODE_FRACTIONS[s], ""

    # Gemischter Bruch "1 1/2"
    m_mixed_frac = re.match(r"^(\d+)\s+(\d+)\s*/\s*(\d+)$", s)
    if m_mixed_frac:
        denom = float(m_mixed_frac.group(3))
        if denom > 0:
            val = float(m_mixed_frac.group(1)) + float(m_mixed_frac.group(2)) / denom
            return val, ""

    # Einfacher Bruch "3/4"
    m_frac = re.match(r"^(\d+(?:[.,]\d+)?)\s*/\s*(\d+)$", s)
    if m_frac:
        denom = float(m_frac.group(2))
        if denom > 0:
            val = float(m_frac.group(1).replace(",", ".")) / denom
            return val, ""

    try:
        return float(s.replace(",", ".")), ""
    except ValueError:
        return None, ""


def normalize_import_unit(raw_unit: str) -> str:
    """Normalisiert deutsche & englische Kücheneinheiten für importierte Rezepte."""
    clean = (raw_unit or "").strip()
    if not clean:
        return ""
    low = clean.lower()
    if low in _EXTRA_GERMAN_UNITS:
        return _EXTRA_GERMAN_UNITS[low]
    return normalize_unit(clean)


def parse_iso8601_duration(raw: str | float | None) -> str:
    """Wandelt ISO-8601-Dauern (`PT1H30M`, `PT20M`, `P1D`) oder Lesetexte in saubere Strings um."""
    if raw is None:
        return ""
    if isinstance(raw, (int, float)):
        mins = float(raw)
        if mins <= 0:
            return ""
        if mins >= 60 and abs(mins % 60) < 1e-6:
            return f"{int(mins // 60)} h"
        if mins > 60:
            h = int(mins // 60)
            m = mins - h * 60
            return f"{h} h {_format_decimal_dot(m)} min"
        return f"{_format_decimal_dot(mins)} min"

    text = _clean_single_line(str(raw))
    if not text:
        return ""

    m = _ISO_DURATION_RE.match(text)
    if m and any(m.group(k) for k in ("years", "months", "weeks", "days", "hours", "minutes", "seconds")):
        parts: list[str] = []

        def _val(key: str) -> float:
            raw_v = m.group(key)
            return float(raw_v.replace(",", ".")) if raw_v else 0.0

        years = _val("years")
        months = _val("months")
        weeks = _val("weeks")
        days = _val("days")
        hours = _val("hours")
        minutes = _val("minutes")
        seconds = _val("seconds")

        if years > 0:
            parts.append(f"{_format_decimal_dot(years)} {'Jahr' if years == 1 else 'Jahre'}")
        if months > 0:
            parts.append(f"{_format_decimal_dot(months)} {'Monat' if months == 1 else 'Monate'}")
        if weeks > 0:
            parts.append(f"{_format_decimal_dot(weeks)} {'Woche' if weeks == 1 else 'Wochen'}")
        if days > 0:
            parts.append(f"{_format_decimal_dot(days)} {'Tag' if days == 1 else 'Tage'}")
        if hours > 0:
            parts.append(f"{_format_decimal_dot(hours)} h")
        if minutes > 0:
            parts.append(f"{_format_decimal_dot(minutes)} min")
        if seconds > 0:
            parts.append(f"{_format_decimal_dot(seconds)} s")
        return " ".join(parts)

    # Bereits lesbarer String (Kommas -> Punkte, deutsche Einheiten vereinheitlichen)
    text = re.sub(r"(\d+),(\d+)", r"\1.\2", text)
    text = re.sub(r"\b(?:Minuten|Minute|Min\.?)\b", "min", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(?:Stunden|Stunde|Std\.?)\b", "h", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(?:Sekunden|Sekunde|Sek\.?)\b", "s", text, flags=re.IGNORECASE)
    return text


def _normalize_nutrition_value(raw: Any, default_unit: str) -> str:
    if raw is None:
        return ""
    s = _clean_single_line(str(raw))
    if not s:
        return ""
    m = re.match(r"^(\d+(?:[.,]\d+)?)\s*(kcal|cal|kj|g|mg)?", s, re.IGNORECASE)
    if not m:
        return ""
    num_str = _format_decimal_dot(float(m.group(1).replace(",", ".")))
    unit = (m.group(2) or default_unit).lower()
    if unit == "cal":
        unit = "kcal"
    return f"{num_str} {unit}"


def normalize_nutrition_dict(raw: Mapping[str, Any] | None) -> dict[str, str]:
    """Extrahiert flache Nährwerte (`calories`, `protein`, `carbohydrate`, `fat`) aus Schema.org/JSON."""
    if not isinstance(raw, Mapping):
        return {}
    low = {str(k).strip().lower(): v for k, v in raw.items()}
    mapping: tuple[tuple[str, tuple[str, ...], str], ...] = (
        ("calories", ("calories", "energy"), "kcal"),
        ("protein", ("proteincontent", "protein"), "g"),
        ("carbohydrate", ("carbohydratecontent", "carbohydrate", "carbohydrates", "carbs"), "g"),
        ("fat", ("fatcontent", "fat"), "g"),
    )
    out: dict[str, str] = {}
    for target_key, candidates, default_unit in mapping:
        for cand in candidates:
            if cand in low and low[cand] not in (None, ""):
                norm = _normalize_nutrition_value(low[cand], default_unit)
                if norm:
                    out[target_key] = norm
                    break
    return out


def is_tap_water_name(name: str) -> bool:
    """True für reines Leitungswasser (ohne `@`), False für Spezialwasser (Rosen-/Kokos-/Mineralwasser)."""
    clean = _clean_single_line(name)
    if not clean:
        return False
    if _EXCLUDED_WATER_RE.search(clean):
        return False
    return bool(_TAP_WATER_RE.match(clean))


def _is_fixed_ingredient(name: str, unit: str, note: str, raw: str, qty: float | None) -> bool:
    """Heuristik für nicht-skalierbare Mengen (`=`): Bratfett, Abschmeck-Salz, Prisen etc."""
    if qty is None:
        return False
    if unit.strip().lower() in _FIXED_UNITS:
        return True
    combined = f"{name} {note} {raw}"
    if _FIXED_KEYWORDS_RE.search(combined):
        return True
    low_name = name.strip().lower()
    if (
        low_name in {"salz", "pfeffer", "schwarzer pfeffer", "meersalz", "muskat", "muskatnuss"}
        and unit in {"TL", "EL", "Prise", "Msp."}
    ):
        return True
    return (
        any(tok in low_name for tok in ("öl", "bratöl", "olivenöl", "rapsöl", "butterschmalz"))
        and unit in {"EL", "TL"}
        and qty <= 2.0
    )


def parse_ingredient_line(line: str) -> ParsedIngredientLine:
    """Parst eine deutsche oder englische Zutatenzeile in ein sauberes `ParsedIngredientLine`."""
    raw_clean = _clean_single_line(line)
    if not raw_clean:
        return ParsedIngredientLine(raw="", name="")

    work = _RE_BULLET_PREFIX.sub("", raw_clean).strip()
    approx_note = ""
    if _RE_LEADING_CA.match(work):
        work = _RE_LEADING_CA.sub("", work).strip()
        approx_note = "ca."

    qty: float | None = None
    range_note = ""
    unit = ""
    note_parts: list[str] = []

    if approx_note:
        note_parts.append(approx_note)

    # 1. Führende Menge extrahieren
    m_qty = _RE_LEADING_QTY.match(work)
    if m_qty:
        raw_qty = m_qty.group("qty").strip()
        qty, range_note = _parse_numeric_token(raw_qty)
        if qty is not None:
            work = work[m_qty.end() :].strip()
            if range_note:
                note_parts.append(f"ca. {range_note}")

    # 2. Optional führende Einheit extrahieren (nur wenn eine Menge gefunden wurde oder eindeutige Einheit)
    if work:
        tokens = work.split(None, 1)
        first_tok = tokens[0].rstrip(",;")
        first_low = first_tok.lower()
        if qty is not None and len(tokens) == 2 and first_low in _ALL_KNOWN_UNITS:
            unit = normalize_import_unit(first_tok)
            work = tokens[1].strip()
        elif qty is not None and first_low == "el." and len(tokens) == 2:
            unit = "EL"
            work = tokens[1].strip()
        elif qty is not None and first_low == "tl." and len(tokens) == 2:
            unit = "TL"
            work = tokens[1].strip()

    # 3. Nachlaufende Verarbeitungsnotizen in Klammern oder nach Komma abtrennen
    # Beispiel: "200 g Möhren, fein gewürfelt" oder "1 Zwiebel (fein gehackt)"
    paren_notes: list[str] = []

    def _collect_paren(match: re.Match[str]) -> str:
        inner = match.group(1).strip()
        if inner:
            paren_notes.append(inner)
        return " "

    work = re.sub(r"\(([^()\n]+)\)", _collect_paren, work)
    work = re.sub(r"\s+", " ", work).strip()

    if "," in work:
        head, tail = work.split(",", 1)
        if head.strip():
            work = head.strip()
            if tail.strip():
                note_parts.append(tail.strip())

    # "zum Braten" / "nach Geschmack" am Ende des Zutatennamens sauber in die Notiz verschieben
    m_fixed_tail = re.search(
        r"\s+(zum\s+(?:an)?braten|zum\s+ausbacken|zum\s+einfetten|zum\s+fetten|"
        r"zum\s+bestreuen|zum\s+garnieren|zum\s+servieren|zum\s+beträufeln|"
        r"zum\s+abschmecken|nach\s+geschmack|nach\s+belieben)\s*$",
        work,
        re.IGNORECASE,
    )
    if m_fixed_tail:
        tail_phrase = m_fixed_tail.group(1).strip()
        candidate_head = work[: m_fixed_tail.start()].strip()
        if candidate_head:
            work = candidate_head
            note_parts.append(tail_phrase)

    note_parts.extend(paren_notes)
    note = _sanitize_note(", ".join(p for p in note_parts if p))

    # Leading "etwas" / "ein wenig" entfernen, falls es ohne Menge vor dem Namen steht
    m_etwas = re.match(r"^(?:etwas|ein\s+wenig)\s+(.+)$", work, re.IGNORECASE)
    if m_etwas and qty is None:
        work = m_etwas.group(1).strip()
        if not note:
            note = "etwas"
        else:
            note = _sanitize_note(f"etwas, {note}")

    name = _sanitize_cooklang_name(work)
    if not name:
        name = _sanitize_cooklang_name(raw_clean)

    # Sonderfall: "Salz und Pfeffer" bleibt als kombinierte Angabe erhalten
    tap_water = is_tap_water_name(name)
    fixed = False if tap_water else _is_fixed_ingredient(name, unit, note, raw_clean, qty)
    qty_text = _format_decimal_dot(qty) if qty is not None else ""

    return ParsedIngredientLine(
        raw=raw_clean,
        name=name,
        quantity=qty,
        quantity_text=qty_text,
        unit=unit,
        note=note,
        fixed=fixed,
        is_tap_water=tap_water,
    )


def format_cooklang_ingredient(item: ParsedIngredientLine) -> str:
    """Formatiert eine Zutat streng konform zu CONSTITUTION.md §3 (Leitungswasser ohne `@`)."""
    name = _sanitize_cooklang_name(item.name)
    if not name:
        return ""
    if item.is_tap_water or is_tap_water_name(name):
        parts: list[str] = []
        if item.quantity is not None:
            parts.append(item.quantity_text or _format_decimal_dot(item.quantity))
        if item.unit:
            parts.append(item.unit)
        parts.append(name)
        if item.note:
            parts.append(f"({item.note})")
        return " ".join(parts)

    qty_part = ""
    if item.quantity is not None:
        q = _format_decimal_dot(item.quantity).replace(",", ".")
        prefix = "=" if item.fixed else ""
        if item.unit:
            u = item.unit.replace("%", "").replace("}", "").replace("{", "").strip()
            qty_part = f"{prefix}{q}%{u}"
        else:
            qty_part = f"{prefix}{q}"

    note_part = f"({_sanitize_note(item.note)})" if item.note else ""
    return f"@{name}{{{qty_part}}}{note_part}"


def _parse_servings_value(raw: Any) -> tuple[float | None, str]:
    """Liest reine Portionszahl und optionale `yield`-Angabe aus `recipeYield`."""
    if raw is None or isinstance(raw, bool):
        return None, ""
    if isinstance(raw, (int, float)):
        v = float(raw)
        return (v if v > 0 else None), ""
    if isinstance(raw, list):
        for item in raw:
            val, yld = _parse_servings_value(item)
            if val is not None:
                return val, yld
        return None, _clean_single_line(str(raw[0])) if raw else ""

    text = _clean_single_line(str(raw))
    if not text:
        return None, ""
    m = _RE_SERVINGS_TEXT.search(text)
    if not m:
        return None, text
    num = float(m.group(1).replace(",", "."))
    if num <= 0:
        return None, text
    low = text.lower()
    is_yield_unit = any(
        w in low for w in ("glas", "gläser", "glaeser", "stück", "stk", "laib", "blech", "kuchen", "muffin", "keks")
    )
    return num, (text if is_yield_unit else "")


# ---------------------------------------------------------------------------
# HTML / JSON-LD Extraktion (Stdlib `HTMLParser`, null Drittpakete)
# ---------------------------------------------------------------------------


class _JsonLdScriptParser(HTMLParser):
    """Sammelt alle `<script type="application/ld+json">`-Blöcke aus HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_jsonld = False
        self._buffer: list[str] = []
        self.blocks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "script":
            return
        attr_map = {k.lower(): (v or "").strip().lower() for k, v in attrs}
        script_type = attr_map.get("type", "")
        if "ld+json" in script_type:
            self._in_jsonld = True
            self._buffer = []

    def handle_data(self, data: str) -> None:
        if self._in_jsonld:
            self._buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_jsonld:
            raw = "".join(self._buffer).strip()
            if raw:
                self.blocks.append(raw)
            self._in_jsonld = False
            self._buffer = []


class _VisibleTextParser(HTMLParser):
    """Extrahiert sichtbaren Text aus HTML (Fallback ohne JSON-LD)."""

    _SKIP_TAGS = frozenset({"script", "style", "noscript", "svg", "head", "nav", "footer"})
    _BLOCK_TAGS = frozenset({"p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self.chunks: list[str] = []
        self.title: str = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        low = tag.lower()
        if low == "title":
            self._in_title = True
        if low in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth == 0 and low in self._BLOCK_TAGS:
            self.chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        low = tag.lower()
        if low == "title":
            self._in_title = False
        if low in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if self._skip_depth == 0 and low in self._BLOCK_TAGS:
            self.chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_title and not self.title:
            self.title = _clean_single_line(data)
        if self._skip_depth == 0:
            self.chunks.append(data)


def _is_recipe_schema_type(obj: Any) -> bool:
    if not isinstance(obj, Mapping):
        return False
    t = obj.get("@type")
    if isinstance(t, str):
        return t.strip().lower().endswith("recipe")
    if isinstance(t, list):
        return any(str(x).strip().lower().endswith("recipe") for x in t)
    return False


def _collect_recipe_nodes(node: Any, out: list[dict[str, Any]]) -> None:
    if isinstance(node, list):
        for item in node:
            _collect_recipe_nodes(item, out)
        return
    if not isinstance(node, Mapping):
        return
    if _is_recipe_schema_type(node):
        out.append(dict(node))
    graph = node.get("@graph")
    if graph is not None:
        _collect_recipe_nodes(graph, out)
    # Manche Seiten legen Recipe in `mainEntity` oder verschachtelten Objekten ab
    for key in ("mainEntity", "mainEntityOfPage", "recipe", "itemListElement"):
        val = node.get(key)
        if isinstance(val, (dict, list)):
            _collect_recipe_nodes(val, out)


def extract_jsonld_from_html(html_text: str) -> list[dict[str, Any]]:
    """Extrahiert alle Schema.org-`Recipe`-Objekte (inkl. `@graph`) aus einem HTML-Dokument."""
    parser = _JsonLdScriptParser()
    parser.feed(html_text or "")
    parser.close()

    recipes: list[dict[str, Any]] = []
    for block in parser.blocks:
        cleaned_block = block.strip()
        if cleaned_block.startswith("<!--"):
            cleaned_block = re.sub(r"^<!--\s*|\s*-->$", "", cleaned_block)
        try:
            payload = json.loads(cleaned_block, strict=False)
        except json.JSONDecodeError:
            continue
        _collect_recipe_nodes(payload, recipes)
    return recipes


def _extract_author(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, str):
        return _clean_single_line(raw)
    if isinstance(raw, Mapping):
        return _clean_single_line(str(raw.get("name") or raw.get("@id") or ""))
    if isinstance(raw, list):
        names = [_extract_author(x) for x in raw]
        return ", ".join(n for n in names if n)
    return _clean_single_line(str(raw))


def _extract_image_url(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, str):
        cand = raw.strip()
        return cand if cand.startswith(("http://", "https://")) else ""
    if isinstance(raw, Mapping):
        for key in ("url", "contentUrl", "@id"):
            val = raw.get(key)
            if isinstance(val, str) and val.strip().startswith(("http://", "https://")):
                return val.strip()
        return ""
    if isinstance(raw, list):
        for item in raw:
            found = _extract_image_url(item)
            if found:
                return found
    return ""


def _extract_string_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        return parse_tags(raw)
    if isinstance(raw, Mapping):
        name = raw.get("name") or raw.get("title")
        return [_clean_single_line(str(name))] if name else []
    if isinstance(raw, list):
        items: list[str] = []
        for entry in raw:
            items.extend(_extract_string_list(entry))
        return parse_tags(items)
    return parse_tags(str(raw))


def _extract_schema_instructions(raw: Any) -> list[ImportSection]:
    """Parst `recipeInstructions` (Strings, `HowToStep`, `HowToSection`, Mealie-Dicts)."""
    if raw is None:
        return []
    if isinstance(raw, str):
        steps = [_clean_single_line(s) for s in re.split(r"\n+", raw) if _clean_single_line(s)]
        return [ImportSection(name="Zubereitung", steps=steps)] if steps else []

    if not isinstance(raw, list):
        return []

    sections: list[ImportSection] = []
    default_steps: list[str] = []

    def _flush_default() -> None:
        if default_steps:
            sections.append(ImportSection(name="Zubereitung", steps=list(default_steps)))
            default_steps.clear()

    for entry in raw:
        if isinstance(entry, str):
            st = _clean_single_line(entry)
            if st:
                default_steps.append(st)
            continue
        if not isinstance(entry, Mapping):
            continue

        entry_type = str(entry.get("@type") or "").strip().lower()
        # HowToSection mit Unterelementen
        if entry_type.endswith("howtosection") or isinstance(entry.get("itemListElement"), list):
            _flush_default()
            sec_name = _clean_single_line(str(entry.get("name") or entry.get("title") or "Zubereitung"))
            sub_steps: list[str] = []
            for sub in entry.get("itemListElement") or []:
                if isinstance(sub, str):
                    txt = _clean_single_line(sub)
                elif isinstance(sub, Mapping):
                    txt = _clean_single_line(str(sub.get("text") or sub.get("name") or ""))
                else:
                    txt = ""
                if txt:
                    sub_steps.append(txt)
            if sub_steps:
                sections.append(ImportSection(name=sec_name or "Zubereitung", steps=sub_steps))
            continue

        # Mealie-Abschnittsüberschrift (title ohne text oder title + text)
        sec_title = _clean_single_line(str(entry.get("title") or ""))
        txt = _clean_single_line(str(entry.get("text") or entry.get("instruction") or entry.get("name") or ""))
        if sec_title and txt and sec_title != txt and "title" in entry and not entry_type:
            _flush_default()
            sections.append(ImportSection(name=sec_title, steps=[txt]))
            continue
        if txt:
            default_steps.append(txt)

    _flush_default()
    return sections


def _extract_mealie_ingredient(entry: Mapping[str, Any]) -> ParsedIngredientLine | None:
    display = entry.get("display") or entry.get("originalText")
    if isinstance(display, str) and display.strip():
        return parse_ingredient_line(display)
    food_obj = entry.get("food")
    food_name = (
        str(food_obj.get("name") or "") if isinstance(food_obj, Mapping) else str(food_obj or "")
    )
    unit_obj = entry.get("unit")
    unit_name = (
        str(unit_obj.get("name") or "") if isinstance(unit_obj, Mapping) else str(unit_obj or "")
    )
    qty_raw = entry.get("quantity")
    note_raw = str(entry.get("note") or "").strip()
    parts = [
        str(qty_raw) if qty_raw not in (None, "", 0, 0.0) else "",
        unit_name,
        food_name,
    ]
    joined = " ".join(p.strip() for p in parts if p and p.strip())
    if note_raw:
        joined = f"{joined} ({note_raw})" if joined else note_raw
    return parse_ingredient_line(joined) if joined else None


def _extract_tandoor_recipe(payload: Mapping[str, Any], *, source_url: str = "") -> ImportedRecipeData:
    """Liest Tandoor-JSON-Rezeptexporte (`steps[].ingredients[]`, `working_time`, `waiting_time`)."""
    title = _clean_single_line(str(payload.get("name") or payload.get("title") or ""))
    servings, yield_text = _parse_servings_value(payload.get("servings"))
    if not yield_text and payload.get("servings_text"):
        yield_text = _clean_single_line(str(payload.get("servings_text")))

    prep_time = parse_iso8601_duration(payload.get("working_time"))
    wait_raw = payload.get("waiting_time")
    cook_time = parse_iso8601_duration(wait_raw) if wait_raw else ""

    tags = _extract_string_list(payload.get("keywords"))
    src = source_url or _clean_single_line(str(payload.get("source_url") or ""))
    image_url = _extract_image_url(payload.get("image"))

    ingredients: list[ParsedIngredientLine] = []
    sections: list[ImportSection] = []
    for step in payload.get("steps") or []:
        if not isinstance(step, Mapping):
            continue
        sec_name = _clean_single_line(str(step.get("name") or "")) or "Zubereitung"
        instr = _clean_text(str(step.get("instruction") or ""))
        step_lines = [ln.strip() for ln in instr.splitlines() if ln.strip()]
        if step_lines:
            if sections and sections[-1].name == sec_name:
                sections[-1].steps.extend(step_lines)
            else:
                sections.append(ImportSection(name=sec_name, steps=step_lines))
        for ing in step.get("ingredients") or []:
            if not isinstance(ing, Mapping):
                continue
            food = ing.get("food")
            food_name = str(food.get("name") or "") if isinstance(food, Mapping) else str(food or "")
            unit_obj = ing.get("unit")
            unit_name = str(unit_obj.get("name") or "") if isinstance(unit_obj, Mapping) else str(unit_obj or "")
            amount = ing.get("amount")
            note = str(ing.get("note") or "").strip()
            line_parts = [
                _format_decimal_dot(float(amount)) if isinstance(amount, (int, float)) and amount > 0 else "",
                unit_name,
                food_name,
            ]
            line_str = " ".join(p.strip() for p in line_parts if p and p.strip())
            if note:
                line_str = f"{line_str} ({note})" if line_str else note
            if line_str:
                ingredients.append(parse_ingredient_line(line_str))

    nutrition = normalize_nutrition_dict(payload.get("nutrition"))
    return ImportedRecipeData(
        title=title,
        source=src,
        servings=servings,
        yield_text=yield_text,
        prep_time=prep_time,
        cook_time=cook_time,
        nutrition=nutrition,
        tags=tags,
        ingredients=ingredients,
        sections=sections,
        image_url=image_url,
        format_detected="tandoor",
    )


def extract_recipe_from_json(payload: Any, *, source_url: str = "") -> ImportedRecipeData:
    """Extrahiert ein `ImportedRecipeData` aus Schema.org, Tandoor- oder Mealie-JSON."""
    recipe_nodes: list[dict[str, Any]] = []
    _collect_recipe_nodes(payload, recipe_nodes)

    if recipe_nodes:
        node = recipe_nodes[0]
        raw_ings = node.get("recipeIngredient") or node.get("ingredients") or []
        ingredients: list[ParsedIngredientLine] = []
        for entry in raw_ings:
            if isinstance(entry, str):
                parsed = parse_ingredient_line(entry)
                if parsed.name:
                    ingredients.append(parsed)
            elif isinstance(entry, Mapping):
                parsed = _extract_mealie_ingredient(entry)
                if parsed and parsed.name:
                    ingredients.append(parsed)

        servings, yield_text = _parse_servings_value(node.get("recipeYield") or node.get("yield"))
        raw_tags = (
            _extract_string_list(node.get("keywords"))
            + _extract_string_list(node.get("recipeCuisine"))
            + _extract_string_list(node.get("recipeCategory"))
        )
        categories = _extract_string_list(node.get("recipeCategory"))
        course = categories[0] if categories else ""

        src = source_url or _clean_single_line(
            str(node.get("url") or node.get("mainEntityOfPage") or "")
        )
        if src.startswith("{"):
            src = source_url

        return ImportedRecipeData(
            title=_clean_single_line(str(node.get("name") or node.get("headline") or "")),
            author=_extract_author(node.get("author")),
            source=src,
            servings=servings,
            yield_text=yield_text,
            prep_time=parse_iso8601_duration(node.get("prepTime")),
            cook_time=parse_iso8601_duration(node.get("cookTime")),
            course=course,
            nutrition=normalize_nutrition_dict(node.get("nutrition")),
            tags=parse_tags(raw_tags),
            ingredients=ingredients,
            sections=_extract_schema_instructions(node.get("recipeInstructions")),
            image_url=_extract_image_url(node.get("image")),
            format_detected="schema.org",
        )

    if isinstance(payload, Mapping):
        # Tandoor-Erkennung
        if isinstance(payload.get("steps"), list):
            return _extract_tandoor_recipe(payload, source_url=source_url)

        # Mealie-Erkennung (ohne @type)
        if "recipeIngredient" in payload or "recipeInstructions" in payload:
            raw_ings = payload.get("recipeIngredient") or []
            ingredients = []
            for entry in raw_ings:
                if isinstance(entry, str):
                    parsed = parse_ingredient_line(entry)
                    if parsed.name:
                        ingredients.append(parsed)
                elif isinstance(entry, Mapping):
                    parsed = _extract_mealie_ingredient(entry)
                    if parsed and parsed.name:
                        ingredients.append(parsed)

            servings, yield_text = _parse_servings_value(payload.get("recipeYield") or payload.get("recipeServings"))
            tags = parse_tags(
                _extract_string_list(payload.get("tags"))
                + _extract_string_list(payload.get("recipeCategory"))
            )
            cats = _extract_string_list(payload.get("recipeCategory"))
            src = source_url or _clean_single_line(str(payload.get("orgURL") or payload.get("url") or ""))
            notes: list[str] = []
            for n_entry in payload.get("notes") or []:
                if isinstance(n_entry, Mapping):
                    nt = _clean_single_line(str(n_entry.get("text") or n_entry.get("title") or ""))
                    if nt:
                        notes.append(nt)
                elif isinstance(n_entry, str) and n_entry.strip():
                    notes.append(_clean_single_line(n_entry))

            return ImportedRecipeData(
                title=_clean_single_line(str(payload.get("name") or payload.get("title") or "")),
                author=_extract_author(payload.get("author")),
                source=src,
                servings=servings,
                yield_text=yield_text,
                prep_time=parse_iso8601_duration(payload.get("prepTime")),
                cook_time=parse_iso8601_duration(payload.get("performTime") or payload.get("cookTime")),
                course=cats[0] if cats else "",
                nutrition=normalize_nutrition_dict(payload.get("nutrition")),
                tags=tags,
                ingredients=ingredients,
                sections=_extract_schema_instructions(payload.get("recipeInstructions")),
                image_url=_extract_image_url(payload.get("image")),
                notes=notes,
                format_detected="mealie",
            )

    raise ValueError("Kein unterstütztes Rezept-JSON (Schema.org, Tandoor oder Mealie) erkannt.")


# ---------------------------------------------------------------------------
# Matching, Einmal-Annotation, Utensilien & Timer
# ---------------------------------------------------------------------------


def _ingredient_match_variants(name: str) -> list[str]:
    """Erzeugt deutsche Beugungs-/Plural-Varianten für ein Zutaten-Matching."""
    base = _clean_single_line(name)
    if not base:
        return []
    low = base.lower()
    variants: list[str] = [base]

    # Bekannte unregelmäßige Formen
    if low in _GERMAN_INFLECTION_VARIANTS:
        variants.extend(_GERMAN_INFLECTION_VARIANTS[low])

    # Einfache deutsche Pluralendungen für das letzte Wort
    words = base.split()
    last_word = words[-1]
    last_low = last_word.lower()
    prefix = " ".join(words[:-1])

    def _add(cand: str) -> None:
        c = cand.strip()
        if c and len(c) >= 2 and c.lower() not in {v.lower() for v in variants}:
            variants.append(c)

    if last_low in _GERMAN_INFLECTION_VARIANTS:
        for form in _GERMAN_INFLECTION_VARIANTS[last_low]:
            _add(f"{prefix} {form}" if prefix else form)

    if last_low.endswith("e") and len(last_low) >= 4:
        _add(f"{prefix} {last_word}n" if prefix else f"{last_word}n")
    elif last_low.endswith("en") and len(last_low) >= 5:
        _add(f"{prefix} {last_word[:-1]}" if prefix else last_word[:-1])
        _add(f"{prefix} {last_word[:-2]}" if prefix else last_word[:-2])
    elif last_low.endswith(("el", "er")) and len(last_low) >= 5:
        _add(f"{prefix} {last_word}n" if prefix else f"{last_word}n")
    elif last_low.endswith("n") and len(last_low) >= 5:
        _add(f"{prefix} {last_word[:-1]}" if prefix else last_word[:-1])
    elif not last_low.endswith("s") and len(last_low) >= 4:
        _add(f"{prefix} {last_word}e" if prefix else f"{last_word}e")
        _add(f"{prefix} {last_word}en" if prefix else f"{last_word}en")

    # Bei mehrwortigen Namen mit reinem Adjektiv-Präfix auch das Kernnomen (z. B. "frischer Koriander" -> "Koriander")
    if len(words) >= 2 and words[0].lower() in _STOP_NAME_MODIFIERS:
        core = " ".join(words[1:])
        _add(core)
        core_low = core.lower()
        if core_low in _GERMAN_INFLECTION_VARIANTS:
            for form in _GERMAN_INFLECTION_VARIANTS[core_low]:
                _add(form)

    variants.sort(key=len, reverse=True)
    return variants


def _occupied_mask(text: str) -> list[bool]:
    """Markiert Positionen, die bereits innerhalb von Cooklang-Tokens liegen."""
    mask = [False] * len(text)
    for m in _RE_COOKLANG_TOKEN.finditer(text):
        for i in range(m.start(), m.end()):
            mask[i] = True
    return mask


def _is_range_free(mask: list[bool], start: int, end: int) -> bool:
    if start < 0 or end > len(mask) or start >= end:
        return False
    return not any(mask[start:end])


def _mark_range(mask: list[bool], start: int, end: int) -> None:
    for i in range(max(0, start), min(len(mask), end)):
        mask[i] = True


def _apply_replacements(text: str, replacements: list[tuple[int, int, str]]) -> str:
    """Wendet nicht-überlappende Ersetzungen von hinten nach vorne an."""
    if not replacements:
        return text
    ordered = sorted(replacements, key=lambda r: r[0], reverse=True)
    out = text
    for start, end, repl in ordered:
        out = out[:start] + repl + out[end:]
    return out


def _normalize_timer_unit_token(raw_unit: str) -> str:
    low = (raw_unit or "").strip().lower().rstrip(".")
    if low in {"s", "sek", "sec", "second", "seconds", "sekunde", "sekunden"}:
        return "s"
    if low in {"min", "minute", "minutes", "minuten"}:
        return "min"
    if low in {"h", "std", "hour", "hours", "stunde", "stunden"}:
        return "h"
    return ""


def _find_timer_replacements(
    text: str,
    mask: list[bool],
    *,
    entities: Sequence[EntitySpan] | None = None,
) -> tuple[list[tuple[int, int, str]], list[str]]:
    repls: list[tuple[int, int, str]] = []
    notes: list[str] = []

    for m in _RE_TIME_EXPR.finditer(text):
        s, e = m.span()
        if not _is_range_free(mask, s, e):
            continue
        raw_qty = m.group("qty").strip()
        unit = _normalize_timer_unit_token(m.group("unit"))
        if not unit:
            continue
        qty, _range_note = _parse_numeric_token(raw_qty)
        if qty is None or qty <= 0:
            continue
        q_str = _format_decimal_dot(qty)
        token = f"~{{{q_str}%{unit}}}"
        repls.append((s, e, token))
        _mark_range(mask, s, e)
        notes.append(f"Timer: {m.group(0)} → {token}")

    # Optional: GLiNER-`Zeitangabe`-Spannen, die durch Regex nicht erfasst wurden
    for ent in entities or ():
        if ent.label.strip().lower() not in {"zeitangabe", "time", "timer"}:
            continue
        if not _is_range_free(mask, ent.start, ent.end):
            continue
        sub = text[ent.start : ent.end]
        m_sub = _RE_TIME_EXPR.search(sub)
        if not m_sub:
            continue
        raw_qty = m_sub.group("qty").strip()
        unit = _normalize_timer_unit_token(m_sub.group("unit"))
        if not unit:
            continue
        qty, _ = _parse_numeric_token(raw_qty)
        if qty is None or qty <= 0:
            continue
        s = ent.start + m_sub.start()
        e = ent.start + m_sub.end()
        if not _is_range_free(mask, s, e):
            continue
        token = f"~{{{_format_decimal_dot(qty)}%{unit}}}"
        repls.append((s, e, token))
        _mark_range(mask, s, e)
        notes.append(f"Timer (NER): {m_sub.group(0)} → {token}")

    return repls, notes


def _find_cookware_replacements(
    text: str,
    mask: list[bool],
    *,
    seen_cookware: set[str],
    entities: Sequence[EntitySpan] | None = None,
) -> tuple[list[tuple[int, int, str]], list[str]]:
    repls: list[tuple[int, int, str]] = []
    notes: list[str] = []

    # 1. Optionale GLiNER-Spannen (`Küchengerät`)
    for ent in entities or ():
        if ent.label.strip().lower() not in {"küchengerät", "kuechengeraet", "cookware", "utensil"}:
            continue
        if not _is_range_free(mask, ent.start, ent.end):
            continue
        raw_name = _sanitize_cooklang_name(text[ent.start : ent.end])
        if len(raw_name) < 2:
            continue
        key = raw_name.lower()
        if key in seen_cookware:
            continue
        token = f"#{raw_name}{{}}"
        repls.append((ent.start, ent.end, token))
        _mark_range(mask, ent.start, ent.end)
        seen_cookware.add(key)
        notes.append(f"Utensil (NER): {raw_name} → {token}")

    # 2. Regelbasierte Erkennung bekannter deutscher Küchengeräte (längere zuerst)
    for term in DEFAULT_COOKWARE_TERMS:
        key = term.lower()
        if key in seen_cookware:
            continue
        pattern = re.compile(rf"(?<![A-Za-zÄÖÜäöüß]){re.escape(term)}(?![A-Za-zÄÖÜäöüß])", re.IGNORECASE)
        for m in pattern.finditer(text):
            s, e = m.span()
            if not _is_range_free(mask, s, e):
                continue
            token = f"#{term}{{}}"
            repls.append((s, e, token))
            _mark_range(mask, s, e)
            seen_cookware.add(key)
            notes.append(f"Utensil: {m.group(0)} → {token}")
            break

    return repls, notes


def _annotate_step_text(
    step_text: str,
    ingredients: Sequence[ParsedIngredientLine],
    matched_indices: set[int],
    seen_cookware: set[str],
    *,
    entities: Sequence[EntitySpan] | None = None,
) -> str:
    """Annotiert einen Zubereitungsschritt mit Einmal-Zutaten, Utensilien & Timern."""
    text = _clean_single_line(step_text)
    if not text:
        return ""
    mask = _occupied_mask(text)
    replacements: list[tuple[int, int, str]] = []

    # Sortierung: längere Zutatennamen zuerst, damit "Rote Linsen" vor "Linsen" greift
    ordered_ings = sorted(
        enumerate(ingredients),
        key=lambda pair: len(pair[1].name),
        reverse=True,
    )

    # Optional: GLiNER-`Zutat`-Spannen sammeln (Boost für gebeugte Formen)
    ner_ing_spans: list[EntitySpan] = [
        ent for ent in (entities or ()) if ent.label.strip().lower() in {"zutat", "ingredient"}
    ]

    for idx, item in ordered_ings:
        if idx in matched_indices or not item.name or item.is_tap_water:
            continue
        variants = _ingredient_match_variants(item.name)
        hit_span: tuple[int, int] | None = None

        # Zuerst exakte/beugungssichere Wortgrenzen-Suche
        for var in variants:
            pat = re.compile(rf"(?<![A-Za-zÄÖÜäöüß]){re.escape(var)}(?![A-Za-zÄÖÜäöüß])", re.IGNORECASE)
            for m in pat.finditer(text):
                if _is_range_free(mask, m.start(), m.end()):
                    hit_span = m.span()
                    break
            if hit_span is not None:
                break

        # Fallback: GLiNER-Span-Boost bei abweichender Beugung/Schreibweise
        if hit_span is None and ner_ing_spans:
            item_low = item.name.lower()
            stem = item_low[: max(4, len(item_low) - 2)]
            for span in ner_ing_spans:
                if not _is_range_free(mask, span.start, span.end):
                    continue
                span_low = text[span.start : span.end].lower()
                if stem in span_low or span_low in item_low:
                    hit_span = (span.start, span.end)
                    break

        if hit_span is not None:
            token = format_cooklang_ingredient(item)
            if token:
                replacements.append((hit_span[0], hit_span[1], token))
                _mark_range(mask, hit_span[0], hit_span[1])
                matched_indices.add(idx)

    cw_repls, _ = _find_cookware_replacements(
        text, mask, seen_cookware=seen_cookware, entities=entities
    )
    tm_repls, _ = _find_timer_replacements(text, mask, entities=entities)
    replacements.extend(cw_repls)
    replacements.extend(tm_repls)

    return _apply_replacements(text, replacements)


def _build_metadata(data: ImportedRecipeData) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    if data.title:
        meta["title"] = data.title
    if data.author:
        meta["author"] = data.author
    if data.source:
        meta["source"] = data.source
    if data.servings is not None and data.servings > 0:
        meta["servings"] = round(data.servings) if abs(data.servings - round(data.servings)) < 1e-9 else data.servings
    if data.yield_text:
        meta["yield"] = data.yield_text
    if data.prep_time:
        meta["prep time"] = data.prep_time
    if data.cook_time:
        meta["cook time"] = data.cook_time
    if data.rest_time:
        meta["rest time"] = data.rest_time
    if data.course:
        meta["course"] = data.course
    for key in ("calories", "protein", "carbohydrate", "fat"):
        val = data.nutrition.get(key)
        if val:
            meta[key] = val
    if data.tags:
        meta["tags"] = parse_tags(data.tags)
    return meta


def render_imported_recipe(
    data: ImportedRecipeData,
    *,
    entities_by_step: dict[int, list[EntitySpan]] | None = None,
) -> ImportResult:
    """Rendert ein `ImportedRecipeData` in eine regelkonforme `.cook`-Datei (inkl. Einmal-Annotation)."""
    matched_indices: set[int] = set()
    seen_cookware: set[str] = set()
    rendered_sections: list[tuple[str, list[str]]] = []
    warnings: list[str] = []
    used_entities = bool(entities_by_step)

    global_step_idx = 0
    for sec in data.sections:
        sec_name = _clean_single_line(sec.name) or "Zubereitung"
        out_steps: list[str] = []
        for raw_step in sec.steps:
            step_ents = entities_by_step.get(global_step_idx) if entities_by_step else None
            global_step_idx += 1
            annotated = _annotate_step_text(
                raw_step,
                data.ingredients,
                matched_indices,
                seen_cookware,
                entities=step_ents,
            )
            if annotated:
                out_steps.append(annotated)
        if out_steps:
            rendered_sections.append((sec_name, out_steps))

    # Nicht zugeordnete Zutaten (außer Leitungswasser) sauber in `== Vorbereitung ==` auflisten
    unmatched_lines: list[str] = []
    matched_names: list[str] = []
    unmatched_names: list[str] = []
    for idx, item in enumerate(data.ingredients):
        if not item.name:
            continue
        if item.is_tap_water:
            continue
        if idx in matched_indices:
            matched_names.append(item.name)
        else:
            unmatched_names.append(item.name)
            tok = format_cooklang_ingredient(item)
            if tok:
                unmatched_lines.append(f"{tok} bereitstellen.")

    if unmatched_lines:
        prep_steps = [" ".join(unmatched_lines)] if len(unmatched_lines) <= 2 else unmatched_lines
        # Falls schon eine Vorbereitung-Sektion existiert, direkt dort voranstellen
        if rendered_sections and rendered_sections[0][0].lower() == "vorbereitung":
            rendered_sections[0] = (rendered_sections[0][0], prep_steps + rendered_sections[0][1])
        else:
            rendered_sections.insert(0, ("Vorbereitung", prep_steps))

    body_parts: list[str] = []
    for sec_name, steps in rendered_sections:
        body_parts.append(f"== {sec_name} ==")
        body_parts.append("")
        for st in steps:
            body_parts.append(st)
            body_parts.append("")

    if data.notes:
        if not body_parts:
            body_parts.append("== Hinweise ==")
            body_parts.append("")
        for note in data.notes:
            cleaned_note = _clean_single_line(note)
            if cleaned_note:
                body_parts.append(f"> Hinweis: {cleaned_note}")
        body_parts.append("")

    body = "\n".join(body_parts).strip() + "\n" if body_parts else "== Zubereitung ==\n"
    meta = _build_metadata(data)
    cook_text = render_cook_document(meta, body)

    if not data.title:
        warnings.append("Kein Rezepttitel erkannt — bitte im Kopf-Formular ergänzen.")
    if not data.ingredients:
        warnings.append("Keine Zutatenliste erkannt.")
    if not data.sections:
        warnings.append("Keine Zubereitungsschritte erkannt.")

    return ImportResult(
        cook_text=cook_text,
        data=data,
        matched_ingredients=matched_names,
        unmatched_ingredients=unmatched_names,
        warnings=warnings,
        used_entities=used_entities,
    )


# ---------------------------------------------------------------------------
# Freitext- & Auto-Import
# ---------------------------------------------------------------------------


def _annotate_inline_plaintext_line(
    line: str,
    *,
    seen_cookware: set[str],
    entities: Sequence[EntitySpan] | None = None,
) -> str:
    """Heuristik für reinen Fließtext ohne getrennte Zutatenliste (inkl. optionaler NER-Spannen)."""
    text = _clean_single_line(line)
    if not text:
        return ""
    mask = _occupied_mask(text)
    repls: list[tuple[int, int, str]] = []

    # 1. Optionale GLiNER-`Zutat`-Spannen zuerst
    for ent in entities or ():
        if ent.label.strip().lower() not in {"zutat", "ingredient"}:
            continue
        if not _is_range_free(mask, ent.start, ent.end):
            continue
        raw_ing = text[ent.start : ent.end].strip()
        if not raw_ing:
            continue
        parsed = parse_ingredient_line(raw_ing)
        tok = format_cooklang_ingredient(parsed)
        if tok and parsed.name and not parsed.is_tap_water:
            repls.append((ent.start, ent.end, tok))
            _mark_range(mask, ent.start, ent.end)

    # 2. Regelbasierte Inline-Erkennung: "<menge> <einheit> <Zutat>"
    unit_alt = "|".join(
        sorted((re.escape(u) for u in _ALL_KNOWN_UNITS), key=len, reverse=True)
    )
    inline_ing_re = re.compile(
        rf"(?<![A-Za-zÄÖÜäöüß@])"
        rf"(?P<qty>\d+(?:[.,]\d+)?|[{_FRACTION_CHARS}]|\d+\s+[{_FRACTION_CHARS}]|\d+\s*/\s*\d+)\s+"
        rf"(?P<unit>{unit_alt})\s+"
        rf"(?P<name>[A-ZÄÖÜ][A-Za-zÄÖÜäöüß-]+(?:\s+[A-ZÄÖÜ][A-Za-zÄÖÜäöüß-]+)?)",
        re.IGNORECASE,
    )
    for m in inline_ing_re.finditer(text):
        # Keine Zeitangaben als Zutaten fehlinterpretieren
        if _normalize_timer_unit_token(m.group("unit")):
            continue
        if not _is_range_free(mask, m.start(), m.end()):
            continue
        parsed = parse_ingredient_line(m.group(0))
        if parsed.is_tap_water or not parsed.name:
            continue
        tok = format_cooklang_ingredient(parsed)
        if tok:
            repls.append((m.start(), m.end(), tok))
            _mark_range(mask, m.start(), m.end())

    cw_repls, _ = _find_cookware_replacements(
        text, mask, seen_cookware=seen_cookware, entities=entities
    )
    tm_repls, _ = _find_timer_replacements(text, mask, entities=entities)
    repls.extend(cw_repls)
    repls.extend(tm_repls)
    return _apply_replacements(text, repls)


def _group_entities_by_line(text: str, entities: Sequence[EntitySpan] | None) -> dict[int, list[EntitySpan]]:
    """Ordnet globale `EntitySpan`s (auf `text`) einzelnen Zeilen zu."""
    if not entities:
        return {}
    line_starts: list[tuple[int, int, int]] = []
    pos = 0
    for idx, line in enumerate(text.splitlines(keepends=True)):
        clean_len = len(line.rstrip("\r\n"))
        line_starts.append((idx, pos, pos + clean_len))
        pos += len(line)

    out: dict[int, list[EntitySpan]] = {}
    for ent in entities:
        for idx, l_start, l_end in line_starts:
            if ent.start >= l_start and ent.end <= l_end:
                out.setdefault(idx, []).append(
                    EntitySpan(
                        start=ent.start - l_start,
                        end=ent.end - l_start,
                        text=ent.text,
                        label=ent.label,
                        score=ent.score,
                    )
                )
                break
    return out


def import_from_plaintext(
    text: str,
    *,
    source_url: str = "",
    entities: Sequence[EntitySpan] | None = None,
) -> ImportResult:
    """Konvertiert unstrukturierten Rezept-Freitext (E-Mail, Notiz, kopierte Webseite) nach Cooklang."""
    raw = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    raw_lines = raw.split("\n")
    lines_entities = _group_entities_by_line(raw, entities)

    title = ""
    servings: float | None = None
    yield_text = ""
    ingredients: list[ParsedIngredientLine] = []
    sections: list[ImportSection] = []
    notes: list[str] = []

    mode = "header"  # header | ingredients | steps | notes
    current_sec_name = "Zubereitung"
    current_steps: list[str] = []
    step_entities_map: dict[int, list[EntitySpan]] = {}
    global_step_counter = 0

    def _flush_section() -> None:
        nonlocal current_steps
        if current_steps:
            sections.append(ImportSection(name=current_sec_name, steps=list(current_steps)))
            current_steps = []

    for line_idx, raw_line in enumerate(raw_lines):
        line = _clean_single_line(raw_line)
        if not line:
            continue

        if _RE_INGREDIENTS_HEADER.match(line):
            _flush_section()
            mode = "ingredients"
            continue
        if _RE_STEPS_HEADER.match(line):
            _flush_section()
            mode = "steps"
            current_sec_name = "Zubereitung"
            continue
        if _RE_NOTES_HEADER.match(line):
            _flush_section()
            mode = "notes"
            continue
        if _RE_SUB_SECTION_HEADER.match(line):
            clean_sub = line.rstrip(":").strip()
            if mode == "steps":
                _flush_section()
                current_sec_name = clean_sub
            continue

        # Portionen-Zeile erkennen
        m_serv = _RE_SERVINGS_LINE.match(line)
        if m_serv and mode in {"header", "ingredients"} and servings is None:
            cand_val, cand_yield = _parse_servings_value(m_serv.group(1))
            if cand_val is not None:
                servings = cand_val
                yield_text = cand_yield
                continue

        if mode == "header":
            # Erste nicht-leere Zeile als Titel übernehmen, falls keine Zutatenzeile
            if not title and not _RE_BULLET_PREFIX.match(raw_line):
                m_qty = _RE_LEADING_QTY.match(line)
                if not m_qty:
                    title = line.rstrip(":").strip()
                    continue
            # Falls direkt eine Bullet-/Mengenzeile kommt, als Zutat behandeln
            if _RE_BULLET_PREFIX.match(raw_line) or _RE_LEADING_QTY.match(line):
                mode = "ingredients"
                parsed = parse_ingredient_line(line)
                if parsed.name:
                    ingredients.append(parsed)
                continue
            mode = "steps"

        if mode == "ingredients":
            # Langer Satz ohne Bullet? Vermutlich Beginn der Zubereitung
            if len(line) > 90 and not _RE_BULLET_PREFIX.match(raw_line) and "." in line:
                _flush_section()
                mode = "steps"
            else:
                parsed = parse_ingredient_line(line)
                if parsed.name:
                    ingredients.append(parsed)
                continue

        if mode == "notes":
            notes.append(_RE_BULLET_PREFIX.sub("", line).strip())
            continue

        # mode == "steps"
        cleaned_step = _RE_BULLET_PREFIX.sub("", line).strip()
        if cleaned_step:
            if line_idx in lines_entities:
                step_entities_map[global_step_counter] = lines_entities[line_idx]
            global_step_counter += 1
            current_steps.append(cleaned_step)

    _flush_section()

    # Reiner Fließtext ohne Zutaten-Abschnitt -> Inline-Annotation
    if not ingredients and sections:
        seen_cw: set[str] = set()
        step_cursor = 0
        new_sections: list[ImportSection] = []
        for sec in sections:
            ann_steps: list[str] = []
            for st in sec.steps:
                s_ents = step_entities_map.get(step_cursor)
                step_cursor += 1
                ann_steps.append(
                    _annotate_inline_plaintext_line(st, seen_cookware=seen_cw, entities=s_ents)
                )
            new_sections.append(ImportSection(name=sec.name, steps=ann_steps))
        data = ImportedRecipeData(
            title=title,
            source=source_url,
            servings=servings,
            yield_text=yield_text,
            ingredients=[],
            sections=new_sections,
            notes=notes,
            format_detected="plaintext",
        )
        body_parts: list[str] = []
        for sec in new_sections:
            body_parts.append(f"== {sec.name} ==")
            body_parts.append("")
            for st in sec.steps:
                body_parts.append(st)
                body_parts.append("")
        for note in notes:
            body_parts.append(f"> Hinweis: {note}")
        cook_text = render_cook_document(_build_metadata(data), "\n".join(body_parts).strip() + "\n")
        warnings: list[str] = []
        if not title:
            warnings.append("Kein Rezepttitel erkannt — bitte im Kopf-Formular ergänzen.")
        return ImportResult(
            cook_text=cook_text,
            data=data,
            warnings=warnings,
            used_entities=bool(entities),
        )

    data = ImportedRecipeData(
        title=title,
        source=source_url,
        servings=servings,
        yield_text=yield_text,
        ingredients=ingredients,
        sections=sections,
        notes=notes,
        format_detected="plaintext",
    )
    res = render_imported_recipe(
        data, entities_by_step=step_entities_map if step_entities_map else None
    )
    if entities:
        res.used_entities = True
    return res


def import_from_json_text(
    json_text: str,
    *,
    source_url: str = "",
    entities_by_step: dict[int, list[EntitySpan]] | None = None,
) -> ImportResult:
    """Importiert einen lokalen JSON-Export (Schema.org, Tandoor oder Mealie)."""
    payload = json.loads(json_text)
    data = extract_recipe_from_json(payload, source_url=source_url)
    return render_imported_recipe(data, entities_by_step=entities_by_step)


def import_from_html(
    html_text: str,
    *,
    source_url: str = "",
    entities_by_step: dict[int, list[EntitySpan]] | None = None,
    entities: Sequence[EntitySpan] | None = None,
) -> ImportResult:
    """Importiert HTML über JSON-LD (`Recipe`, inkl. `@graph`); fällt sonst auf Freitext zurück."""
    recipe_nodes = extract_jsonld_from_html(html_text)
    if recipe_nodes:
        data = extract_recipe_from_json(recipe_nodes[0], source_url=source_url)
        return render_imported_recipe(data, entities_by_step=entities_by_step)

    # Fallback: sichtbaren Text aus dem HTML extrahieren und per Freitext-Parser umwandeln
    txt_parser = _VisibleTextParser()
    txt_parser.feed(html_text or "")
    txt_parser.close()
    visible = re.sub(r"\n{3,}", "\n\n", "".join(txt_parser.chunks)).strip()
    if txt_parser.title and not visible.startswith(txt_parser.title):
        visible = f"{txt_parser.title}\n\n{visible}"
    result = import_from_plaintext(visible, source_url=source_url, entities=entities)
    result.data.format_detected = "html-fallback"
    result.warnings.insert(
        0,
        "Kein Schema.org JSON-LD gefunden — HTML wurde im Freitext-Fallback ausgewertet.",
    )
    return result


def import_auto(
    raw_text: str,
    *,
    source_url: str = "",
    filename: str = "",
    entities: Sequence[EntitySpan] | None = None,
) -> ImportResult:
    """Erkennt JSON, HTML (mit JSON-LD-Fallback) oder Freitext automatisch."""
    stripped = (raw_text or "").lstrip("\ufeff \t\r\n")
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    if ext == "json" or (stripped.startswith(("{", "[")) and stripped.endswith(("}", "]"))):
        try:
            return import_from_json_text(raw_text, source_url=source_url)
        except (json.JSONDecodeError, ValueError):
            if ext == "json":
                raise

    if ext in {"html", "htm"} or re.search(
        r"<!doctype\s+html|<html\b|<script[^>]*ld\+json", stripped, re.IGNORECASE
    ):
        return import_from_html(raw_text, source_url=source_url, entities=entities)

    return import_from_plaintext(raw_text, source_url=source_url, entities=entities)


# ---------------------------------------------------------------------------
# Editor-Assistent: Fehlende `#Utensilien` & `~Timer` vorschlagen (Spec 004 §3.3)
# ---------------------------------------------------------------------------


def suggest_cookware_and_timers(
    cook_source: str,
    *,
    entities: Sequence[EntitySpan] | None = None,
) -> tuple[str, list[str]]:
    """Ergänzt in bestehendem Cooklang-Quelltext fehlende `#Utensilien{}` und `~{...%s|min|h}`.

    Frontmatter, Kommentare (`--`, `[- ... -]`), Sektionen (`== ... ==`), Hinweise (`> ...`)
    sowie bereits annotierte Tokens bleiben unangetastet.
    """
    raw = (cook_source or "").lstrip("\ufeff")
    try:
        _meta, _body, body_offset = split_frontmatter_detailed(raw)
    except (ValueError, TypeError):
        body_offset = 0

    prefix_lines = raw.splitlines(keepends=True)[:body_offset]
    prefix = "".join(prefix_lines)
    body_text = raw[len(prefix) :]
    body_entities_by_line = _group_entities_by_line(body_text, entities)

    # Bereits im Dokument vorhandene Utensilien nicht erneut vorschlagen
    seen_cookware: set[str] = {
        m.group(1).strip().lower()
        for m in re.finditer(r"#([^@#~\n{}]+?)(?:\{[^{}\n]*\}|\b)", body_text)
        if m.group(1).strip()
    }

    in_block_comment = False
    out_lines: list[str] = []
    suggestions: list[str] = []

    for line_idx, line in enumerate(body_text.splitlines(keepends=True)):
        newline = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
        content = line[:-len(newline)] if newline else line
        stripped = content.strip()

        if in_block_comment:
            out_lines.append(line)
            if "-]" in content:
                in_block_comment = False
            continue
        if stripped.startswith("[-"):
            out_lines.append(line)
            if "-]" not in stripped:
                in_block_comment = True
            continue
        if not stripped or stripped.startswith(("--", "==", ">")):
            out_lines.append(line)
            continue

        mask = _occupied_mask(content)
        # Zeilen- und Inline-Kommentare maskieren
        for m in re.finditer(r"\[-[\s\S]*?-\]|--[^\n]*", content):
            _mark_range(mask, m.start(), m.end())

        line_ents = body_entities_by_line.get(line_idx)
        cw_repls, cw_notes = _find_cookware_replacements(
            content, mask, seen_cookware=seen_cookware, entities=line_ents
        )
        tm_repls, tm_notes = _find_timer_replacements(content, mask, entities=line_ents)
        all_repls = cw_repls + tm_repls
        if all_repls:
            out_lines.append(_apply_replacements(content, all_repls) + newline)
            suggestions.extend(cw_notes)
            suggestions.extend(tm_notes)
        else:
            out_lines.append(line)

    return prefix + "".join(out_lines), suggestions


__all__ = [
    "DEFAULT_COOKWARE_TERMS",
    "EntitySpan",
    "ImportResult",
    "ImportSection",
    "ImportedRecipeData",
    "ParsedIngredientLine",
    "extract_jsonld_from_html",
    "extract_recipe_from_json",
    "format_cooklang_ingredient",
    "import_auto",
    "import_from_html",
    "import_from_json_text",
    "import_from_plaintext",
    "is_tap_water_name",
    "normalize_import_unit",
    "normalize_nutrition_dict",
    "parse_ingredient_line",
    "parse_iso8601_duration",
    "render_imported_recipe",
    "suggest_cookware_and_timers",
]
