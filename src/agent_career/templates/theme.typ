// Shared look for the designed resume and cover letter.
// The data arrives as JSON text from Python; nothing here is written by a model.

#let data = json(bytes(sys.inputs.data))

#let navy = rgb("#1f2a4d")
#let gold = rgb("#c9973a")
#let gold-dark = rgb("#9a7226")
#let sand = rgb("#f4efe6")
#let ink = rgb("#2a2d34")

#let side-width = 62mm
#let top-margin = 13mm
#let header-height = 38mm

#let header = block(
  width: 100%,
  height: header-height,
  fill: navy,
  inset: (x: 14mm, y: 6mm),
  align(center + horizon, {
    block(below: 4.2mm, text(
      size: 27pt, weight: "bold", fill: white, tracking: 2pt, upper(data.name),
    ))
    if data.headline != "" {
      block(below: 5mm, text(
        size: 10.5pt, weight: "semibold", fill: gold, tracking: 0.9pt, upper(data.headline),
      ))
    }
    block(text(size: 8.8pt, fill: white, data.contact.join("    ·    ")))
  }),
)

#let section(title) = block(above: 6mm, below: 3.2mm, sticky: true, stack(
  spacing: 1.8mm,
  text(size: 10.5pt, weight: "bold", fill: navy, tracking: 0.9pt, upper(title)),
  line(length: 100%, stroke: 0.8pt + gold),
))

#let pill(body) = box(
  fill: navy,
  radius: 2.5pt,
  inset: (x: 5pt, y: 2.8pt),
  text(size: 7.4pt, weight: "semibold", fill: white, body),
)

#let outline-pill(body) = box(
  stroke: 0.7pt + navy,
  radius: 2.5pt,
  inset: (x: 5pt, y: 2.4pt),
  text(size: 7.4pt, weight: "semibold", fill: navy, body),
)

#let base(sidebar: false, body) = {
  set document(title: data.name, author: data.name)
  set text(font: "Fira Sans", size: 9.3pt, fill: ink, hyphenate: false, lang: "en")
  set par(leading: 0.6em)
  set list(marker: text(fill: gold, size: 11pt, sym.bullet), body-indent: 5pt, spacing: 0.8em)
  set page(
    paper: "a4",
    margin: (top: top-margin, bottom: 12mm, x: 0mm),
    background: context {
      if sidebar {
        place(top + left, rect(width: side-width, height: 100%, fill: sand))
      }
      if counter(page).get().first() == 1 {
        place(top + left, header)
      }
    },
  )
  v(header-height - top-margin)
  body
}
