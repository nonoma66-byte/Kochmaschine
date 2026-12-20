// Kochmaschine — Einzelrezept (DIN A4, schlicht & zweispaltig)
// Datengetrieben über `json(sys.inputs.at("data"))` aus `cooklang-core`.
//
// @param show_photo     | bool | Titelbild anzeigen | default=true | group=Inhalt
// @param show_nutrition | bool | Nährwert-Leiste anzeigen | default=true | group=Inhalt
// @param show_cookware  | bool | Utensilien & Timer anzeigen | default=true | group=Inhalt
// @param font_size      | float(8.5..13) | Grundschriftgröße (pt) | default=10 | group=Typografie

#let data = json(sys.inputs.at("data"))
#let show_photo = sys.inputs.at("show_photo", default: "true") == "true"
#let show_nutrition = sys.inputs.at("show_nutrition", default: "true") == "true"
#let show_cookware = sys.inputs.at("show_cookware", default: "true") == "true"
#let font_size = float(sys.inputs.at("font_size", default: "10")) * 1pt

#let ink = rgb("#24221F")
#let muted = rgb("#666057")
#let accent = rgb("#7A3E1D")
#let rule_col = rgb("#D8D0C2")
#let box_bg = rgb("#F6F3EC")

#set page(
  paper: "a4",
  margin: (top: 16mm, bottom: 16mm, left: 16mm, right: 16mm),
  footer: context [
    #set text(size: 8pt, fill: muted)
    #line(length: 100%, stroke: 0.4pt + rule_col)
    #v(2pt)
    #grid(
      columns: (1fr, auto),
      [#data.at("title", default: "Rezept")],
      [Seite #counter(page).display("1 / 1", both: true)],
    )
  ],
)

#set text(font: ("Segoe UI", "DejaVu Sans", "Liberation Sans"), size: font_size, fill: ink, lang: "de")
#set par(leading: 0.58em)

// --- Kopf: Titel, Metadaten & optionales Foto ---
#let meta_parts = ()
#if data.at("course", default: "") != "" { meta_parts.push(data.course) }
#if data.at("servings_display", default: "") != "" { meta_parts.push(data.servings_display + " Portionen") }
#if data.at("yield_text", default: "") != "" { meta_parts.push(data.yield_text) }
#if data.at("prep_time", default: "") != "" { meta_parts.push("Vorb.: " + data.prep_time) }
#if data.at("cook_time", default: "") != "" { meta_parts.push("Garzeit: " + data.cook_time) }
#if data.at("rest_time", default: "") != "" { meta_parts.push("Ruhezeit: " + data.rest_time) }
#if data.at("author", default: "") != "" { meta_parts.push("Autor: " + data.author) }

#let cover_rel = data.at("cover_image", default: "")
#let has_cover = show_photo and cover_rel != ""

#if has_cover [
  #grid(
    columns: (1fr, 54mm),
    gutter: 8mm,
    align: (left + top, right + top),
    [
      #text(size: 19pt, weight: "bold", fill: accent)[#data.at("title", default: "Rezept")]
      #if meta_parts.len() > 0 [
        #v(3pt)
        #text(size: 9pt, fill: muted)[#meta_parts.join("  ·  ")]
      ]
      #let tags = data.at("tags", default: ())
      #if tags.len() > 0 [
        #v(3pt)
        #text(size: 8.5pt, fill: muted)[#tags.map(t => "#" + t).join("  ")]
      ]
    ],
    box(
      radius: 3pt,
      clip: true,
      stroke: 0.5pt + rule_col,
      image(cover_rel, width: 54mm, height: 34mm, fit: "cover"),
    ),
  )
] else [
  #text(size: 19pt, weight: "bold", fill: accent)[#data.at("title", default: "Rezept")]
  #if meta_parts.len() > 0 [
    #v(3pt)
    #text(size: 9pt, fill: muted)[#meta_parts.join("  ·  ")]
  ]
  #let tags = data.at("tags", default: ())
  #if tags.len() > 0 [
    #v(2pt)
    #text(size: 8.5pt, fill: muted)[#tags.map(t => "#" + t).join("  ")]
  ]
]

#v(5pt)
#line(length: 100%, stroke: 0.8pt + accent)

// --- Kompakte Nährwert-Leiste pro Portion ---
#let nut = data.at("nutrition", default: (:))
#let nut_items = ()
#if nut.at("calories", default: "") != "" { nut_items.push(("Energie", nut.calories)) }
#if nut.at("protein", default: "") != "" { nut_items.push(("Eiweiß", nut.protein)) }
#if nut.at("carbohydrate", default: "") != "" { nut_items.push(("Kohlenhydrate", nut.carbohydrate)) }
#if nut.at("fat", default: "") != "" { nut_items.push(("Fett", nut.fat)) }

#if show_nutrition and nut_items.len() > 0 [
  #v(4pt)
  #block(
    width: 100%,
    fill: box_bg,
    inset: (x: 8pt, y: 5pt),
    radius: 3pt,
    stroke: 0.5pt + rule_col,
    [
      #set text(size: 8.5pt)
      #text(weight: "bold", fill: muted)[Pro Portion:]
      #h(8pt)
      #nut_items.map(((k, v)) => [#text(fill: muted)[#k:] #text(weight: "bold")[#v]]).join(h(12pt))
    ],
  )
]

#v(8pt)

// --- Zweispaltiger Hauptteil: links Zutaten & Utensilien, rechts Zubereitung ---
#grid(
  columns: (58mm, 1fr),
  gutter: 9mm,
  align: (left + top, left + top),
  [
    #text(size: 11.5pt, weight: "bold", fill: accent)[Zutaten]
    #v(3pt)
    #line(length: 100%, stroke: 0.5pt + rule_col)
    #v(4pt)
    #let ingredients = data.at("ingredients", default: ())
    #for ing in ingredients [
      #let qty = ing.at("quantity_text", default: "")
      #let unit = ing.at("unit", default: "")
      #let qu = (qty, unit).filter(x => x != "").join(" ")
      #block(below: 4.5pt)[
        #if qu != "" [#text(weight: "bold")[#qu] ]#ing.at("name", default: "")#if ing.at("note", default: "") != "" [ #text(size: 8.5pt, fill: muted)[(#ing.note)]]#if ing.at("fixed", default: false) [ #text(size: 7.5pt, fill: muted)[(fix)]]
      ]
    ]

    #let cookware = data.at("cookware", default: ())
    #let timers = data.at("timers", default: ())
    #if show_cookware and (cookware.len() > 0 or timers.len() > 0) [
      #v(10pt)
      #line(length: 100%, stroke: 0.5pt + rule_col)
      #v(5pt)
      #if cookware.len() > 0 [
        #text(size: 9pt, weight: "bold", fill: accent)[Utensilien]
        #v(2pt)
        #text(size: 8.5pt, fill: muted)[#cookware.join(", ")]
        #v(6pt)
      ]
      #if timers.len() > 0 [
        #text(size: 9pt, weight: "bold", fill: accent)[Timer]
        #v(2pt)
        #for tm in timers [
          #block(below: 2pt)[#text(size: 8.5pt, fill: muted)[• #tm]]
        ]
      ]
    ]
  ],
  [
    #let sections = data.at("sections", default: ())
    #for sec in sections [
      #if sec.at("name", default: "") != "" [
        #text(size: 11.5pt, weight: "bold", fill: accent)[#sec.name]
        #v(3pt)
        #line(length: 100%, stroke: 0.5pt + rule_col)
        #v(5pt)
      ]
      #let step_idx = 0
      #for step in sec.at("steps", default: ()) [
        #if step.at("is_note", default: false) [
          #block(
            width: 100%,
            fill: box_bg,
            inset: (x: 8pt, y: 5pt),
            stroke: (left: 2.2pt + accent),
            below: 7pt,
          )[
            #set text(style: "italic", size: font_size - 0.5pt)
            #step.at("text", default: "")
          ]
        ] else [
          #step_idx = step_idx + 1
          #block(below: 6.5pt)[
            #text(weight: "bold", fill: accent)[#str(step_idx).] #h(3pt) #step.at("text", default: "")
          ]
        ]
      ]
      #v(4pt)
    ]
  ],
)
