# Externe MIT-CLI-Binaries für die JSON-Import- & Parser-Pipeline

Hier (oder im Benutzerverzeichnis `%APPDATA%\KochmaschinePY\bin\`) können
die eigenständigen MIT-Parser-Binaries abgelegt werden:

* `cook2json.exe`: Cooklang-CLI auf Basis von `cooklang-rs` + `serde_json` (Quellcode unter `tools/cook2json/`)
* `taxolang.exe` (oder `taxo.exe`): TaxoLang-CLI (`parse <DATEI> --format json`) für Warenkunde-Daten

Kompilierte `.exe`-Dateien werden bewusst **nicht** ins Git-Repository eingecheckt (`.gitignore`),
sondern erst beim lokalen Build (`desktop/build.ps1`) automatisch gebaut bzw. übernommen.
