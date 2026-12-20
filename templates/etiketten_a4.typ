// Kochmaschine — Millimetergenaue Gläser-Etiketten (DIN A4)
// Unterstützt frei konfigurierbare Bogenraster, Startposition für angebrochene Bögen
// und optionalen Apotheker-Look (botanischer Name & Familie aus TaxoLang-Warenkunde).
//
// @param cols           | int(1..6) | Spalten pro Bogen | default=3 | group=Etikettenbogen (DIN A4)
// @param rows           | int(1..16) | Zeilen pro Bogen | default=8 | group=Etikettenbogen (DIN A4)
// @param margin_top_mm  | float(0..30) | Rand oben/unten (mm) | default=13 | group=Etikettenbogen (DIN A4)
// @param margin_left_mm | float(0..30) | Rand links/rechts (mm) | default=7 | group=Etikettenbogen (DIN A4)
// @param gap_x_mm       | float(0..15) | Horizontaler Abstand (mm) | default=2.5 | group=Etikettenbogen (DIN A4)
// @param gap_y_mm       | float(0..15) | Vertikaler Abstand (mm) | default=0 | group=Etikettenbogen (DIN A4)
// @param start_index    | int(1..96) | Startposition (angebrochener Bogen) | default=1 | group=Drucksteuerung | hint=1 = oben links, 2 = 1. Zeile 2. Spalte usw.
// @param style          | choice(schlicht,apotheker) | Etiketten-Stil | default=apotheker | group=Gestaltung
// @param show_cut_lines | bool | Hilfs-/Schnittlinien drucken | default=false | group=Gestaltung

#let data = json(sys.inputs.at("data"))
#let cols = int(sys.inputs.at("cols", default: "3"))
#let rows = int(sys.inputs.at("rows", default: "8"))
#let margin_top = float(sys.inputs.at("margin_top_mm", default: "13")) * 1mm
#let margin_left = float(sys.inputs.at("margin_left_mm", default: "7")) * 1mm
#let gap_x = float(sys.inputs.at("gap_x_mm", default: "2.5")) * 1mm
#let gap_y = float(sys.inputs.at("gap_y_mm", default: "0")) * 1mm
#let start_index = calc.max(1, int(sys.inputs.at("start_index", default: "1")))
#let style = sys.inputs.at("style", default: "apotheker")
#let show_cut_lines = sys.inputs.at("show_cut_lines", default: "false") == "true"

#let page_w = 210mm
#let page_h = 297mm
#let cell_w = (page_w - 2 * margin_left - (cols - 1) * gap_x) / cols
#let cell_h = (page_h - 2 * margin_top - (rows - 1) * gap_y) / rows

#let ink = rgb("#1F1D1A")
#let muted = rgb("#5F5950")
#let brass = rgb("#7A5C2E")

#set page(
  width: page_w,
  height: page_h,
  margin: (top: margin_top, bottom: margin_top, left: margin_left, right: margin_left),
)
#set text(font: ("Georgia", "Segoe UI", "DejaVu Serif"), size: 9pt, fill: ink, lang: "de")

#let raw_labels = data.at("labels", default: ())
#let leading_blanks = range(start_index - 1).map(_ => none)
#let slots = leading_blanks + raw_labels

#let render_label(entry) = {
  let outer_stroke = if show_cut_lines { (paint: rgb("#BBBBBB"), thickness: 0.3pt, dash: "dashed") } else { none }
  if entry == none {
    box(width: cell_w, height: cell_h, stroke: outer_stroke)
  } else if style == "apotheker" {
    let title = entry.at("title", default: "")
    let botanical = entry.at("botanical", default: "")
    let family = entry.at("family", default: "")
    let subtitle = entry.at("subtitle", default: "")
    let meta = entry.at("meta", default: "")
    let img = entry.at("image", default: "")
    let text_block = align(center + horizon)[
      #text(size: 10.5pt, weight: "bold", tracking: 0.4pt)[#upper(title)]
      #if botanical != "" [
        #v(1.2pt)
        #text(size: 7.5pt, style: "italic", fill: brass)[#botanical]
      ]
      #if family != "" or subtitle != "" [
        #v(1.2pt)
        #text(size: 6.8pt, fill: muted)[#(family, subtitle).filter(x => x != "").join(" · ")]
      ]
      #if meta != "" [
        #v(2pt)
        #line(length: 65%, stroke: 0.35pt + brass)
        #v(1.5pt)
        #text(size: 6.8pt, fill: muted)[#meta]
      ]
    ]
    box(
      width: cell_w,
      height: cell_h,
      inset: 2.2mm,
      stroke: outer_stroke,
      [
        #box(
          width: 100%,
          height: 100%,
          stroke: 1.1pt + ink,
          inset: 1.1mm,
          [
            #box(
              width: 100%,
              height: 100%,
              stroke: 0.35pt + brass,
              inset: (x: 2.5mm, y: 1.8mm),
              [
                #if img != "" [
                  #grid(
                    columns: (12mm, 1fr),
                    column-gutter: 2mm,
                    align: horizon,
                    box(
                      width: 12mm,
                      height: 12mm,
                      clip: true,
                      radius: 2pt,
                      stroke: 0.35pt + brass,
                      image(img, width: 12mm, height: 12mm, fit: "cover"),
                    ),
                    text_block,
                  )
                ] else [
                  #text_block
                ]
              ],
            )
          ],
        )
      ],
    )
  } else {
    let title = entry.at("title", default: "")
    let subtitle = entry.at("subtitle", default: "")
    let botanical = entry.at("botanical", default: "")
    let meta = entry.at("meta", default: "")
    let img = entry.at("image", default: "")
    let text_block = align(left + horizon)[
      #text(size: 10.5pt, weight: "bold")[#title]
      #if botanical != "" [
        #v(1pt)
        #text(size: 7.5pt, style: "italic", fill: muted)[#botanical]
      ]
      #if subtitle != "" [
        #v(1pt)
        #text(size: 7.5pt, fill: muted)[#subtitle]
      ]
      #if meta != "" [
        #v(2pt)
        #text(size: 7pt, fill: muted)[#meta]
      ]
    ]
    box(
      width: cell_w,
      height: cell_h,
      inset: 2.5mm,
      stroke: outer_stroke,
      [
        #box(
          width: 100%,
          height: 100%,
          stroke: 0.5pt + rgb("#C8C2B8"),
          radius: 2pt,
          inset: (x: 3mm, y: 2mm),
          [
            #set text(font: ("Segoe UI", "DejaVu Sans"))
            #if img != "" [
              #grid(
                columns: (11mm, 1fr),
                column-gutter: 2mm,
                align: horizon,
                box(
                  width: 11mm,
                  height: 11mm,
                  clip: true,
                  radius: 2pt,
                  image(img, width: 11mm, height: 11mm, fit: "cover"),
                ),
                text_block,
              )
            ] else [
              #text_block
            ]
          ],
        )
      ],
    )
  }
}

#let per_page = cols * rows
#let total_pages = calc.max(1, calc.quo(slots.len() + per_page - 1, per_page))

#for p in range(total_pages) [
  #let start_i = p * per_page
  #let end_i = calc.min(slots.len(), start_i + per_page)
  #let page_slots = if start_i < slots.len() { slots.slice(start_i, end_i) } else { () }
  #grid(
    columns: range(cols).map(_ => cell_w),
    rows: range(rows).map(_ => cell_h),
    column-gutter: gap_x,
    row-gutter: gap_y,
    ..page_slots.map(s => render_label(s)),
  )
  #if p + 1 < total_pages [ #pagebreak() ]
]
