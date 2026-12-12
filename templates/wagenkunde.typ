// Kochmaschine — Einkaufsliste („Wagenkunde“, DIN A4)
// Gruppiert nach Supermarkt-Gängen aus `config/aisle.conf` mit Abhak-Kästchen.
//
// @param title             | str | Überschrift | default=Einkaufsliste (Wagenkunde) | group=Allgemein
// @param columns           | int(1..3) | Spaltenanzahl | default=2 | group=Layout
// @param show_sources      | bool | Rezept-Herkunft anzeigen | default=false | group=Inhalt
// @param show_pantry_badge | bool | Vorrats-Hinweis anzeigen | default=true | group=Inhalt

#let data = json(sys.inputs.at("data"))
#let title = sys.inputs.at("title", default: "Einkaufsliste (Wagenkunde)")
#let cols = int(sys.inputs.at("columns", default: "2"))
#let show_sources = sys.inputs.at("show_sources", default: "false") == "true"
#let show_pantry_badge = sys.inputs.at("show_pantry_badge", default: "true") == "true"

#let ink = rgb("#22201E")
#let muted = rgb("#6B655D")
#let accent = rgb("#3A5F47")
#let rule_col = rgb("#D4CEC3")

#set page(
  paper: "a4",
  margin: (top: 14mm, bottom: 14mm, left: 15mm, right: 15mm),
  footer: context [
    #set text(size: 8pt, fill: muted)
    #grid(
      columns: (1fr, auto),
      [#data.at("source_label", default: "Kochmaschine · Wagenkunde")],
      [Seite #counter(page).display("1 / 1", both: true)],
    )
  ],
)

#set text(font: ("Segoe UI", "DejaVu Sans", "Liberation Sans"), size: 9.5pt, fill: ink, lang: "de")

#grid(
  columns: (1fr, auto),
  align: (left + bottom, right + bottom),
  [#text(size: 16pt, weight: "bold", fill: accent)[#title]],
  [#text(size: 8.5pt, fill: muted)[#data.at("generated_date", default: "")]],
)
#if data.at("source_label", default: "") != "" [
  #v(2pt)
  #text(size: 8.5pt, fill: muted)[Quelle: #data.source_label]
]
#v(4pt)
#line(length: 100%, stroke: 0.8pt + accent)
#v(8pt)

#let groups = data.at("groups", default: ())

#let render_groups = [
  #for grp in groups [
    #block(breakable: false, below: 9pt)[
      #text(size: 10pt, weight: "bold", fill: accent)[#grp.at("aisle", default: "Sonstiges")]
      #v(2pt)
      #line(length: 100%, stroke: 0.4pt + rule_col)
      #v(4pt)
      #for item in grp.at("items", default: ()) [
        #let checked = item.at("checked", default: false)
        #let qty = item.at("quantity_text", default: "")
        #let unit = item.at("unit", default: "")
        #let qu = (qty, unit).filter(x => x != "").join(" ")
        #let box_glyph = if checked [
          #box(width: 8pt, height: 8pt, stroke: 0.7pt + accent, fill: accent.lighten(75%), radius: 1pt, baseline: 1.5pt)
        ] else [
          #box(width: 8pt, height: 8pt, stroke: 0.7pt + ink, radius: 1pt, baseline: 1.5pt)
        ]
        #block(below: 4pt)[
          #box_glyph #h(4pt)
          #if checked [
            #strike[#if qu != "" [#qu ]#item.at("name", default: "")]
          ] else [
            #if qu != "" [#text(weight: "bold")[#qu] ]#item.at("name", default: "")
          ]
          #if show_pantry_badge and item.at("in_pantry", default: false) [
            #h(3pt)#text(size: 7.5pt, fill: accent)[(Vorrat)]
          ]
          #if show_sources and item.at("sources", default: ()).len() > 0 [
            #h(3pt)#text(size: 7.5pt, fill: muted)[— #item.sources.join(", ")]
          ]
        ]
      ]
    ]
  ]
]

#if cols > 1 [
  #columns(cols, gutter: 9mm)[#render_groups]
] else [
  #render_groups
]
