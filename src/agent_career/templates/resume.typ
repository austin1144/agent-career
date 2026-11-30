#import "theme.typ": *

#show: base.with(sidebar: true)

#let sidebar = {
  if data.key_skills.len() > 0 {
    section("Key skills")
    for skill in data.key_skills {
      block(below: 2.4mm, text(weight: "medium", skill))
    }
  }
  if data.skills.len() > 0 {
    section("Skills")
    for skill in data.skills {
      block(below: 2.2mm, text(skill))
    }
  }
  if data.languages.len() > 0 {
    section("Languages")
    for language in data.languages {
      block(below: 2.6mm, stack(
        spacing: 1.3mm,
        text(weight: "semibold", language.name),
        text(size: 8.2pt, fill: ink.lighten(25%), language.proficiency),
      ))
    }
  }
  if data.education.len() > 0 {
    section("Education")
    for entry in data.education {
      block(below: 3.2mm, grid(
        columns: (auto, 1fr),
        column-gutter: 2.6mm,
        pill(entry.year),
        stack(
          spacing: 1.4mm,
          text(weight: "semibold", entry.degree),
          text(size: 8.2pt, style: "italic", fill: gold-dark, entry.institution),
        ),
      ))
    }
  }
  if data.training.len() > 0 {
    section("Training")
    for entry in data.training {
      block(below: 2.8mm, grid(
        columns: (auto, 1fr),
        column-gutter: 2.6mm,
        pill(entry.year),
        text(weight: "medium", entry.name),
      ))
    }
  }
}

#let main = {
  section("Profile")
  par(text(data.summary))
  section("Work experience")
  for job in data.employment {
    block(above: 4.5mm, below: 2mm, breakable: false, sticky: true, grid(
      columns: (1fr, auto),
      align: (left + horizon, right + horizon),
      {
        text(size: 10.5pt, weight: "bold", fill: navy, job.employer)
        if job.country != none {
          text(weight: "semibold", style: "italic", fill: gold-dark, "  /  " + job.country)
        }
      },
      pill(job.period),
    ))
    for position in job.positions {
      block(above: 3.6mm, below: 2.2mm, breakable: false, sticky: true, grid(
        columns: (1fr, auto),
        column-gutter: 3mm,
        align: (left + horizon, right + horizon),
        {
          text(weight: "bold", fill: navy, upper(position.title))
          if position.note != none {
            linebreak()
            text(size: 8.4pt, style: "italic", fill: gold-dark, position.note)
          }
        },
        outline-pill(position.period),
      ))
      if position.bullets.len() > 0 {
        list(..position.bullets.map(bullet => text(bullet)))
      }
    }
  }
}

#grid(
  columns: (side-width, 1fr),
  pad(left: 9mm, right: 6mm, top: 4mm, sidebar),
  pad(left: 9mm, right: 12mm, top: 4mm, main),
)
