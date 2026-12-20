from __future__ import annotations

import io
import json
import os
import sys
import time
import urllib.error
from pathlib import Path
from typing import Self

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtWidgets import QApplication

from cooklang_core import (
    EntitySpan,
    aggregate_shopping_list,
    format_cooklang_ingredient,
    import_from_html,
    import_from_json_text,
    import_from_plaintext,
    is_tap_water_name,
    lint_cook_syntax,
    parse_ingredient_line,
    parse_iso8601_duration,
    parse_recipe_text,
    split_frontmatter,
    suggest_cookware_and_timers,
)
from core.settings import AppSettings
from core.themes import load_all_themes
from ui.main_window import MainWindow

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from plugins.web_importer.dialog import RecipeImportDialog
from plugins.web_importer.fetcher import FetchError, download_cover_image, fetch_url_html
from plugins.web_importer.gliner_bridge import (
    RECIPE_GLINER_LABELS,
    GLiNERBridge,
    discover_gliner_model,
)


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _make_fake_onnx_model_dir(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "gliner_config.json").write_text('{"model_type": "gliner"}', encoding="utf-8")
    (folder / "tokenizer.json").write_text("{}", encoding="utf-8")
    (folder / "model_int8.onnx").write_bytes(b"FAKE_ONNX")
    return folder


class _FakeResponse:
    def __init__(self, body: bytes, url: str = "https://beispiel.de/rezept", content_type: str = "text/html; charset=utf-8") -> None:
        self._buf = io.BytesIO(body)
        self._url = url
        self.headers = self
        self._ct = content_type

    def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)

    def geturl(self) -> str:
        return self._url

    def get_content_charset(self) -> str | None:
        if "charset=" in self._ct:
            return self._ct.split("charset=", 1)[1].strip()
        return None

    def get_content_type(self) -> str:
        return self._ct.split(";", 1)[0].strip()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> bool:
        return False


def test_schema_org_html_direct_and_graph_with_howto_sections() -> None:
    html_direct = """
    <!doctype html>
    <html lang="de">
    <head>
      <script type="application/ld+json">
      {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": "Cremige Kürbissuppe",
        "author": {"@type": "Person", "name": "Sven"},
        "recipeYield": "4 Portionen",
        "prepTime": "PT20M",
        "cookTime": "PT1H30M",
        "recipeCategory": "Hauptgericht",
        "keywords": "Herbst, Suppe, vegan",
        "image": "https://beispiel.de/bilder/kuerbissuppe.jpg",
        "nutrition": {
          "@type": "NutritionInformation",
          "calories": "320 kcal",
          "proteinContent": "8,5 g",
          "carbohydrateContent": "42 g",
          "fatContent": "12 g"
        },
        "recipeIngredient": [
          "1 Hokkaidokürbis",
          "1,5 EL Olivenöl zum Braten",
          "1 Zwiebel",
          "500 ml Wasser",
          "½ TL Schwarzer Pfeffer"
        ],
        "recipeInstructions": [
          {
            "@type": "HowToSection",
            "name": "Vorbereitung",
            "itemListElement": [
              {"@type": "HowToStep", "text": "Die **Zwiebeln** schälen und in ~ 5 Minuten würfeln."}
            ]
          },
          {
            "@type": "HowToSection",
            "name": "Zubereitung",
            "itemListElement": [
              {"@type": "HowToStep", "text": "Im großen Topf das Olivenöl erhitzen und den Hokkaidokürbis 10 Minuten anbraten."},
              {"@type": "HowToStep", "text": "Die Zwiebeln erneut umrühren, mit Wasser aufgießen und 20 Minuten köcheln lassen."}
            ]
          }
        ]
      }
      </script>
    </head>
    <body></body>
    </html>
    """
    res = import_from_html(html_direct, source_url="https://beispiel.de/kuerbissuppe")
    assert res.data.format_detected == "schema.org"
    assert res.data.image_url == "https://beispiel.de/bilder/kuerbissuppe.jpg"
    assert lint_cook_syntax(res.cook_text) == []

    meta, _body = split_frontmatter(res.cook_text)
    assert meta["title"] == "Cremige Kürbissuppe"
    assert meta["author"] == "Sven"
    assert meta["source"] == "https://beispiel.de/kuerbissuppe"
    assert meta["servings"] == 4
    assert meta["prep time"] == "20 min"
    assert meta["cook time"] == "1 h 30 min"
    assert meta["calories"] == "320 kcal"
    assert meta["protein"] == "8.5 g"
    assert meta["tags"] == "Herbst, Suppe, vegan, Hauptgericht"
    assert meta["course"] == "Hauptgericht"

    parsed = parse_recipe_text(res.cook_text)
    assert parsed.diagnostics == []
    assert any(t.unit == "min" and t.quantity == 20.0 for t in parsed.timers)
    assert "Zwiebel" in res.matched_ingredients
    assert "Schwarzer Pfeffer" in res.unmatched_ingredients
    assert "== Vorbereitung ==" in res.cook_text
    assert "@Wasser" not in res.cook_text

    # Verschachteltes @graph-Array
    html_graph = """
    <html><head><script type="application/ld+json">
    {
      "@context": "https://schema.org",
      "@graph": [
        {"@type": "WebSite", "name": "Rezeptblog"},
        {
          "@type": "Recipe",
          "name": "Ofengemüse",
          "recipeYield": "2 Personen",
          "prepTime": "PT15M",
          "cookTime": "PT35M",
          "recipeIngredient": ["400 g Kartoffeln", "1 1/2 EL Olivenöl zum Braten"],
          "recipeInstructions": [
            {"@type": "HowToStep", "text": "Kartoffeln auf einem Backblech mit Olivenöl 35 Minuten backen."}
          ]
        }
      ]
    }
    </script></head></html>
    """
    res_g = import_from_html(html_graph)
    assert lint_cook_syntax(res_g.cook_text) == []
    parsed_g = parse_recipe_text(res_g.cook_text)
    assert parsed_g.title == "Ofengemüse"
    assert parsed_g.diagnostics == []


def test_local_json_exports_tandoor_and_mealie() -> None:
    tandoor = {
        "name": "Schnelle Pasta",
        "servings": 2,
        "working_time": 10,
        "waiting_time": 12,
        "source_url": "https://tandoor.local/recipes/42",
        "keywords": [{"name": "Pasta"}, {"name": "Schnell"}],
        "steps": [
            {
                "name": "Zubereitung",
                "instruction": "Nudeln in einem Topf 10 Minuten kochen und mit Olivenöl servieren.",
                "ingredients": [
                    {"amount": 250, "unit": {"name": "g"}, "food": {"name": "Nudeln"}},
                    {"amount": 1, "unit": {"name": "EL"}, "food": {"name": "Olivenöl"}, "note": "zum Beträufeln"},
                ],
            }
        ],
    }
    res_t = import_from_json_text(json.dumps(tandoor, ensure_ascii=False))
    assert res_t.data.format_detected == "tandoor"
    assert lint_cook_syntax(res_t.cook_text) == []
    parsed_t = parse_recipe_text(res_t.cook_text)
    assert parsed_t.title == "Schnelle Pasta"
    assert parsed_t.diagnostics == []
    assert any(ing.name == "Olivenöl" and ing.fixed for ing in parsed_t.ingredients)

    mealie = {
        "name": "Beeren-Quark",
        "orgURL": "https://mealie.local/recipe/beeren-quark",
        "recipeYield": "2 Portionen",
        "prepTime": "PT10M",
        "tags": [{"name": "Dessert"}, {"name": "Frisch"}],
        "recipeIngredient": [
            {"quantity": 250, "unit": {"name": "g"}, "food": {"name": "Quark"}},
            {"display": "1,5 EL Honig"},
        ],
        "recipeInstructions": [
            {"title": "Anrühren", "text": "Quark mit Honig in einer Schüssel glattrühren."}
        ],
    }
    res_m = import_from_json_text(json.dumps(mealie, ensure_ascii=False))
    assert res_m.data.format_detected == "mealie"
    assert lint_cook_syntax(res_m.cook_text) == []
    parsed_m = parse_recipe_text(res_m.cook_text)
    assert parsed_m.title == "Beeren-Quark"
    assert parsed_m.diagnostics == []


def test_german_ingredient_normalizer_and_tap_water_rules() -> None:
    assert parse_iso8601_duration("PT20M") == "20 min"
    assert parse_iso8601_duration("PT1H30M") == "1 h 30 min"
    assert parse_iso8601_duration("PT45S") == "45 s"
    assert parse_iso8601_duration("P1D") == "1 Tag"
    assert parse_iso8601_duration("P2D") == "2 Tage"
    assert parse_iso8601_duration("PT0M") == ""

    assert is_tap_water_name("Wasser") is True
    assert is_tap_water_name("kaltes Wasser") is True
    assert is_tap_water_name("Leitungswasser") is True
    assert is_tap_water_name("Kokoswasser") is False
    assert is_tap_water_name("Rosenwasser") is False
    assert is_tap_water_name("Mineralwasser") is False

    half = parse_ingredient_line("½ TL Zimt")
    assert half.quantity == 0.5
    assert format_cooklang_ingredient(half) == "@Zimt{0.5%TL}"

    mixed = parse_ingredient_line("1 1/2 EL Essig")
    assert mixed.quantity == 1.5
    assert format_cooklang_ingredient(mixed) == "@Essig{1.5%EL}"

    oil = parse_ingredient_line("1,5 EL Olivenöl zum Braten")
    assert oil.fixed is True
    assert oil.quantity == 1.5
    assert format_cooklang_ingredient(oil).startswith("@Olivenöl{=1.5%EL}")

    pepper = parse_ingredient_line("Schwarzer Pfeffer")
    assert format_cooklang_ingredient(pepper) == "@Schwarzer Pfeffer{}"

    tap = parse_ingredient_line("500 ml Wasser")
    assert tap.is_tap_water is True
    assert "@" not in format_cooklang_ingredient(tap)

    coco = parse_ingredient_line("250 ml Kokoswasser")
    assert coco.is_tap_water is False
    assert format_cooklang_ingredient(coco) == "@Kokoswasser{250%ml}"


def test_single_annotation_prevents_double_shopping_quantity() -> None:
    raw = """
    Tomatensoße

    Für 2 Personen

    Zutaten:
    - 400 g Tomaten
    - 1 Zwiebel
    - 1 TL Salz

    Zubereitung:
    1. Die Zwiebeln würfeln und 200 g der Tomaten zugeben. Tomaten kurz einköcheln lassen.
    2. Die Tomaten abschmecken, die Zwiebeln nochmals rühren und 15 Minuten ziehen lassen.
    """
    res = import_from_plaintext(raw)
    assert lint_cook_syntax(res.cook_text) == []
    assert res.cook_text.count("@Tomaten{") == 1
    assert res.cook_text.count("@Zwiebel{") == 1
    assert "== Vorbereitung ==" in res.cook_text  # Salz war im Text nicht erwähnt

    recipe = parse_recipe_text(res.cook_text)
    shopping = aggregate_shopping_list([recipe])
    tomaten_items = [item for item in shopping if item.name.lower() == "tomaten"]
    zwiebel_items = [item for item in shopping if item.name.lower() == "zwiebel"]
    assert len(tomaten_items) == 1 and tomaten_items[0].quantity == 400.0
    assert len(zwiebel_items) == 1 and zwiebel_items[0].quantity == 1.0


def test_html_fallback_without_jsonld_and_gliner_entity_boost() -> None:
    plain_html = """
    <html>
      <head><title>Omas Pfannkuchen</title></head>
      <body>
        <h1>Omas Pfannkuchen</h1>
        <p>Für 4 Portionen</p>
        <h2>Zutaten</h2>
        <ul>
          <li>250 g Mehl</li>
          <li>500 ml Milch</li>
        </ul>
        <h2>Zubereitung</h2>
        <p>Alles in einer Schüssel glattrühren und in einer Pfanne 3 Minuten goldbraun backen.</p>
      </body>
    </html>
    """
    res = import_from_html(plain_html)
    assert res.data.format_detected == "html-fallback"
    assert res.warnings
    assert lint_cook_syntax(res.cook_text) == []
    assert "@Mehl{250%g}" in res.cook_text
    assert "#Schüssel{}" in res.cook_text
    assert "#Pfanne{}" in res.cook_text
    assert "~{3%min}" in res.cook_text

    # Editor-Assistent: fehlende #Utensilien & ~Timer vorschlagen (inkl. GLiNER-Span-Boost)
    cook_src = (
        "---\n"
        "title: Eintopf\n"
        "servings: 2\n"
        "---\n\n"
        "== Zubereitung ==\n\n"
        "-- Kommentar mit Pfanne und 10 Minuten ignorieren\n"
        "> Hinweis: Im Ofen warmhalten\n"
        "Die Mischung im Dutch Oven 45 Sekunden scharf anbraten und dann 20 Minuten köcheln.\n"
    )
    needle = "Dutch Oven"
    body_start = cook_src.index("Die Mischung")
    rel_start = cook_src[body_start:].index(needle)
    body_text = cook_src[cook_src.index("---\n\n") + len("---\n") :]
    ent_start = body_text.index(needle)
    ents = [EntitySpan(start=ent_start, end=ent_start + len(needle), text=needle, label="Küchengerät", score=0.9)]
    suggested, descs = suggest_cookware_and_timers(cook_src, entities=ents)
    assert "#Dutch Oven{}" in suggested
    assert "~{45%s}" in suggested
    assert "~{20%min}" in suggested
    assert "-- Kommentar mit Pfanne und 10 Minuten ignorieren" in suggested
    assert "> Hinweis: Im Ofen warmhalten" in suggested
    assert len(descs) >= 3
    assert rel_start >= 0
    assert lint_cook_syntax(suggested) == []


def test_gliner_discovery_priority_lazy_loading_mock_sidecar_and_fallback(
    tmp_path: Path, monkeypatch
) -> None:
    # 1. Keine Modelle/Sidecar -> Graceful Fallback ohne Fehler
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty_local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "empty_app"))
    monkeypatch.setenv("HF_HOME", str(tmp_path / "empty_hf"))
    monkeypatch.setattr("plugins.web_importer.gliner_bridge._python_gliner_installed", lambda: False)
    monkeypatch.setattr("plugins.web_importer.gliner_bridge._schreibmaschine_roots", list)

    disc_empty = discover_gliner_model()
    assert disc_empty.available is False
    assert disc_empty.backend == "none"

    empty_bridge = GLiNERBridge()
    assert empty_bridge.is_loaded is False
    assert empty_bridge.predict_entities("250 g Mehl in einer Schüssel") == []
    assert empty_bridge.is_loaded is False

    # 2. Mock-Sidecar-Skript erstellen (prüft `ner`, `unload_models`, `shutdown`)
    log_file = tmp_path / "sidecar_cmds.jsonl"
    sidecar_script = tmp_path / "fake_sidecar.py"
    sidecar_script.write_text(
        f"""
import json, sys
log_path = {str(log_file)!r}
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    with open(log_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(req) + "\\n")
    cmd = req.get("cmd")
    rid = req.get("id")
    if cmd == "ner":
        txt = req.get("text", "")
        idx = txt.find("Zwiebeln")
        ents = []
        if idx >= 0:
            ents.append({{"start": idx, "end": idx + len("Zwiebeln"), "text": "Zwiebeln", "label": "Zutat", "score": 0.92}})
        print(json.dumps({{"id": rid, "ok": True, "result": {{"entities": ents}}}}), flush=True)
    elif cmd == "unload_models":
        print(json.dumps({{"id": rid, "ok": True, "result": {{}}}}), flush=True)
    elif cmd == "shutdown":
        print(json.dumps({{"id": rid, "ok": True, "result": {{}}}}), flush=True)
        break
""",
        encoding="utf-8",
    )
    if os.name == "nt":
        sidecar_exe = tmp_path / "bin" / "text-core-sidecar.cmd"
        sidecar_exe.parent.mkdir(parents=True, exist_ok=True)
        sidecar_exe.write_text(f'@"{sys.executable}" "{sidecar_script}"\r\n', encoding="utf-8")
    else:
        sidecar_exe = tmp_path / "bin" / "text-core-sidecar"
        sidecar_exe.parent.mkdir(parents=True, exist_ok=True)
        sidecar_exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{sidecar_script}"\n', encoding="utf-8")
        sidecar_exe.chmod(0o755)

    # 3. Priorität: custom > Maschine/models/gliner > SchreibmaschinePY
    sm_model = _make_fake_onnx_model_dir(
        tmp_path / "appdata" / "SchreibmaschinePY" / "plugin_data" / "text_core" / "models" / "t2_ner"
    )
    shared_model = _make_fake_onnx_model_dir(
        tmp_path / "local" / "Maschine" / "models" / "gliner"
    )
    custom_model = _make_fake_onnx_model_dir(tmp_path / "custom_gliner")

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(
        "plugins.web_importer.gliner_bridge._schreibmaschine_roots",
        lambda: [(sm_model, "schreibmaschine-text-core")],
    )

    # Nur SchreibmaschinePY -> wird lesend erkannt
    d_sm = discover_gliner_model(
        custom_sidecar_path=str(sidecar_exe),
    )
    assert d_sm.available is True
    assert d_sm.model_dir == shared_model.resolve()  # Maschine gewinnt vor SchreibmaschinePY

    d_custom = discover_gliner_model(
        custom_model_dir=str(custom_model),
        custom_sidecar_path=str(sidecar_exe),
    )
    assert d_custom.model_dir == custom_model.resolve()

    # 4. Lazy Loading + Predict + Auto-Unload
    bridge = GLiNERBridge(
        custom_model_dir=str(custom_model),
        custom_sidecar_path=str(sidecar_exe),
        idle_unload_seconds=0.35,
    )
    assert bridge.is_loaded is False
    spans = bridge.predict_entities("Die Zwiebeln glasig dünsten.", RECIPE_GLINER_LABELS)
    assert bridge.is_loaded is True
    assert len(spans) == 1 and spans[0].text == "Zwiebeln" and spans[0].label == "Zutat"

    # Warten bis Auto-Unload den Sidecar beendet
    deadline = time.monotonic() + 3.0
    while bridge.is_loaded and time.monotonic() < deadline:
        time.sleep(0.05)
    assert bridge.is_loaded is False

    logged = [json.loads(ln)["cmd"] for ln in log_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert logged == ["ner", "unload_models", "shutdown"]


def test_fetcher_html_403_and_opt_in_cover_download(tmp_path: Path) -> None:
    def _mock_html_opener(req, timeout=15.0):
        return _FakeResponse(
            b"<html><body><h1>Testrezept</h1></body></html>",
            url=req.full_url,
        )

    html_txt, final_url = fetch_url_html("https://beispiel.de/test", opener=_mock_html_opener)
    assert "Testrezept" in html_txt
    assert final_url == "https://beispiel.de/test"

    def _mock_403_opener(req, timeout=15.0):
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", None, None)  # type: ignore[arg-type]

    try:
        fetch_url_html("https://geschuetzt.de/rezept", opener=_mock_403_opener)
        raise AssertionError("FetchError erwartet")
    except FetchError as exc:
        assert "403" in str(exc)
        assert "Zwischenablage" in str(exc)

    # Opt-in Titelbild-Download -> skaliertes Rezeptname.jpg
    img_buf = io.BytesIO()
    Image.new("RGB", (1800, 1200), (190, 100, 60)).save(img_buf, format="PNG")
    png_bytes = img_buf.getvalue()

    def _mock_img_opener(_req, timeout=15.0):
        return _FakeResponse(png_bytes, url="https://beispiel.de/foto.png", content_type="image/png")

    cook_path = tmp_path / "Kuerbissuppe.cook"
    cook_path.write_text("== Zubereitung ==\n\nTest.\n", encoding="utf-8")
    saved_jpg = download_cover_image(
        "https://beispiel.de/foto.png",
        cook_path,
        max_size=800,
        opener=_mock_img_opener,
    )
    assert saved_jpg == tmp_path / "Kuerbissuppe.jpg"
    with Image.open(saved_jpg) as img:
        assert img.mode == "RGB"
        assert max(img.size) == 800


def test_web_importer_plugin_headless_qt_offline_workflow(tmp_path: Path, monkeypatch) -> None:
    _ensure_qapp()
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "no_local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "no_app"))
    monkeypatch.setenv("HF_HOME", str(tmp_path / "no_hf"))
    monkeypatch.setattr("plugins.web_importer.gliner_bridge._python_gliner_installed", lambda: False)
    monkeypatch.setattr("plugins.web_importer.gliner_bridge._schreibmaschine_roots", list)

    recipes_dir = tmp_path / "Rezepte"
    (recipes_dir / "Hauptgerichte").mkdir(parents=True)

    settings = AppSettings(recipes_dir=str(recipes_dir))
    win = MainWindow(settings=settings, themes=load_all_themes())
    try:
        ctrl = win.plugin_manager.get_service("web_importer")
        assert ctrl is not None
        assert any(p.plugin_id == "web_importer" and p.error is None for p in win.plugin_manager.plugins)

        dlg = RecipeImportDialog(ctrl, recipes_dir=recipes_dir, parent=win)
        assert dlg.chk_use_gliner.isEnabled() is False
        assert dlg.chk_download_cover.isChecked() is False

        sample_text = (
            "Linsen Dal\n\n"
            "Für 4 Portionen\n\n"
            "Zutaten:\n"
            "- 250 g Rote Linsen\n"
            "- 1 EL Olivenöl zum Braten\n"
            "- 500 ml Wasser\n\n"
            "Zubereitung:\n"
            "Im Topf das Olivenöl erhitzen, Rote Linsen zugeben und mit Wasser 20 Minuten köcheln.\n"
        )
        res = dlg.convert_raw_text(sample_text)
        assert lint_cook_syntax(res.cook_text) == []
        assert "0 Fehler, 0 Warnungen" in dlg.diag_status_lbl.text()

        # In Hauptgerichte/ speichern & öffnen
        idx = dlg.folder_combo.findText("Hauptgerichte")
        assert idx >= 0
        dlg.folder_combo.setCurrentIndex(idx)
        dlg._on_save_and_open()

        saved_cook = recipes_dir / "Hauptgerichte" / "Linsen_Dal.cook"
        assert saved_cook.is_file()
        assert win.current_file == saved_cook.resolve()
        dlg.close()
    finally:
        win.close()
