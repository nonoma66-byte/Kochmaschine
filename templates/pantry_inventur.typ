// Kochmaschine — Vorratskammer-Bestandsliste (`pantry.toml`, DIN A4)
// Inventurliste gruppiert nach Lagerorten inkl. Mengen, Ablaufdaten & Mindestbestand-Warnungen.
//
// @param title         | str | Überschrift | default=Vorratskammer — Bestandsliste | group=Allgemein
// @param only_warnings | bool | Nur ablaufende / niedrige Artikel drucken | default=false | group=Filter
// @param show_bought   | bool | Kaufdatum-Spalte anzeigen | default=true | group=Inhalt

#let data = json(sys.inputs.at("data"))
#let title = sys.inputs.at("title", default: "Vorratskammer — Bestandsliste")
#let only_warnings = sys.inputs.at("only_warnings", default: "false") == "true"
#let show_bought = sys.inputs.at("show_bought", default: "true") == "true"

#let ink = rgb("#23211E")
#let muted = rgb("#6B645C")
#let accent = rgb("#5B4636")
#let warn_red = rgb("#B23B3B")
#let warn_amber = rgb("#B86B14")
#let rule_col = rgb("#D6CFC2")
#let head_bg = rgb("#F2EFE8")

#set page(
  paper: "a4",
  margin: (top: 15mm, bottom: 15mm, left: 15mm, right: 15mm),
  footer: context [
    #set text(size: 8pt, fill: muted)
    #grid(
      columns: (1fr, auto),
      [Stand: #data.at("generated_date", default: "") · Kochmaschine],
      [Seite #counter(page).display("1 / 1", both: true)],
    )
  ],
)

#set text(font: ("Segoe UI", "DejaVu Sans", "Liberation Sans"), size: 9pt, fill: ink, lang: "de")

#grid(
  columns: (1fr, auto),
  align: (left + bottom, right + bottom),
  [#text(size: 16pt, weight: "bold", fill: accent)[#title]],
  [#text(size: 8.5pt, fill: muted)[Stand: #data.at("generated_date", default: "")]],
)
#v(4pt)
#line(length: 100%, stroke: 0.8pt + accent)
#v(8pt)

#let locations = data.at("locations", default: ())

#for loc in locations [
  #let raw_items = loc.at("items", default: ())
  #let items = if only_warnings {
    raw_items.filter(it => it.at("is_expired", default: false) or it.at("is_expiring_soon", default: false) or it.at("is_low", default: false))
  } else {
    raw_items
  }
  #if items.len() > 0 [
    #text(size: 11pt, weight: "bold", fill: accent)[#loc.at("label", default: loc.at("key", default: "Lager"))]
    #v(3pt)
    #if show_bought [
      #table(
        columns: (1fr, 24mm, 24mm, 24mm, 22mm, 28mm),
        inset: 4.5pt,
        stroke: 0.4pt + rule_col,
        fill: (_, y) => if y == 0 { head_bg } else { none },
        table.header(
          [*Artikel*], [*Bestand*], [*Gekauft*], [*Ablauf*], [*Min.*], [*Status*],
        ),
        ..items.map(it => {
          let qty = (it.at("quantity_text", default: ""), it.at("unit", default: "")).filter(x => x != "").join(" ")
          let low = (it.at("low_text", default: ""), it.at("low_unit", default: "")).filter(x => x != "").join(" ")
          let flags = ()
          if it.at("is_expired", default: false) { flags.push(text(fill: warn_red, weight: "bold")[Abgelaufen]) }
          else if it.at("is_expiring_soon", default: false) { flags.push(text(fill: warn_amber, weight: "bold")[Läuft bald ab]) }
          if it.at("is_low", default: false) { flags.push(text(fill: warn_amber, weight: "bold")[Niedrig]) }
          let status_cell = if flags.len() > 0 { flags.join([ · ]) } else { text(fill: muted)[OK] }
          (
            [#it.at("name", default: "")],
            [#qty],
            [#it.at("bought", default: "—")],
            [#it.at("expire", default: "—")],
            [#if low != "" { low } else { "—" }],
            status_cell,
          )
        }).flatten()
      )
    ] else [
      #table(
        columns: (1fr, 26mm, 26mm, 24mm, 34mm),
        inset: 4.5pt,
        stroke: 0.4pt + rule_col,
        fill: (_, y) => if y == 0 { head_bg } else { none },
        table.header(
          [*Artikel*], [*Bestand*], [*Ablauf*], [*Min.*], [*Status*],
        ),
        ..items.map(it => {
          let qty = (it.at("quantity_text", default: ""), it.at("unit", default: "")).filter(x => x != "").join(" ")
          let low = (it.at("low_text", default: ""), it.at("low_unit", default: "")).filter(x => x != "").join(" ")
          let flags = ()
          if it.at("is_expired", default: false) { flags.push(text(fill: warn_red, weight: "bold")[Abgelaufen]) }
          else if it.at("is_expiring_soon", default: false) { flags.push(text(fill: warn_amber, weight: "bold")[Läuft bald ab]) }
          if it.at("is_low", default: false) { flags.push(text(fill: warn_amber, weight: "bold")[Niedrig]) }
          let status_cell = if flags.len() > 0 { flags.join([ · ]) } else { text(fill: muted)[OK] }
          (
            [#it.at("name", default: "")],
            [#qty],
            [#it.at("expire", default: "—")],
            [#if low != "" { low } else { "—" }],
            status_cell,
          )
        }).flatten()
      )
    ]
    #v(8pt)
  ]
]
