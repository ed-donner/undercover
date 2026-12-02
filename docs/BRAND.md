# Brand

## Design scope and functional preservation

These guidelines define visual presentation only. Take inspiration from polished Wix Studio business websites and modern travel-service interfaces such as Booking.com. The dashboard should feel calm, professional, credible and easy to use.

- Preserve all functionality required by the active course specification.
- Preserve all required pages, navigation, controls, actions, data fields and workflow behavior.
- Do not remove, hide or replace functional elements for aesthetic reasons.
- Do not change API contracts, business logic, agent behavior or data models for styling purposes.
- Do not introduce new features, screens or dependencies solely for visual design.
- If a visual preference conflicts with a functional requirement, preserve the functionality.

## Fonts

From Google Fonts:

- **Headings and body**: Inter
- **Accent (a tagline or a quote)**: Instrument Serif, used sparingly
- **Code, numbers and identifiers**: JetBrains Mono

Use clear typography and tabular numerals for monetary values. Keep operational tables compact and readable.

## Colors

Use a calm, professional, blue-led travel-service palette. Reserve saturated colors for primary actions and meaningful information.

| Role | Light mode | Dark mode |
|---|---|---|
| Primary / navigation | `#173B63` (white text) | `#173B63` (white text) |
| Accent / links | `#3974AD` | `#8BB8E8` |
| Soft blue / selected surface | `#EAF1F8` | `#243B52` |
| Main text | `#25364A` | `#E6EDF5` |
| Muted text | `#5F6E82` | `#AAB9CA` |
| Border | `#DCE4ED` | `#35475C` |

Use white text on primary buttons. Use the accent for links and focus indicators.

Use these semantic status colors (background / text) for states and decisions defined by the active specification:

| Status or decision | Light mode | Dark mode |
|---|---|---|
| Waiting | `#EDF0F4` / `#526174` | `#303D4D` / `#D4DEE9` |
| In progress / information | `#E8EFF8` / `#42678F` | `#243B52` / `#B2D1F1` |
| Waiting for sign-off / referred | `#F9F0DF` / `#805B25` | `#493A26` / `#F1D39C` |
| Decided (neutral, where required) | `#EDF0F4` / `#526174` | `#303D4D` / `#D4DEE9` |
| Approved | `#E7F3EC` / `#387454` | `#233D32` / `#A9D8BC` |
| Declined / error | `#F5E7E9` / `#A05260` | `#492F39` / `#F2B9C3` |

These colors style existing states and decisions; they do not introduce or change business rules, workflow states, or required labels. Always display a text label, not color alone. Where charts are required, use a consistent, distinguishable palette with clear labels. Do not add charts solely for decoration.

## Surfaces

- **Light mode**: page background `#F6F8FB`, white panels and cards
- **Dark mode**: page background `#101B29`, panels and cards `#19283A`

Use rounded panels (8–12px), subtle full borders where helpful, and minimal shadows. Keep navigation visually distinct with deep blue. Use consistent spacing, clear visual hierarchy and compact but readable tables. Use soft blue for selected rows and informational panels.

Maintain readable text contrast in both themes, visible keyboard focus indicators and accessible controls. Keep all required information and actions visible and usable.

## Avoid

- Borders on one edge of a panel, and thin decorative lines across the top of the page
- Heavy use of gradient fills
- Oversaturated colors, excessive shadows and unnecessary animation
- Color-only status indicators
- Decorative elements that obscure information or interfere with required workflows

## Tone

Plain business English in US spelling. Short labels, no jargon and no exclamation marks. Money is in US dollars, such as $1,250.00.