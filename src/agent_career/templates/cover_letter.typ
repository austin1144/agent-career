#import "theme.typ": *

#show: base.with(sidebar: false)

#pad(x: 24mm, top: 10mm, {
  set par(leading: 0.75em, spacing: 1.25em)
  set text(size: 10.3pt)
  for paragraph in data.paragraphs {
    par(text(paragraph))
  }
})
