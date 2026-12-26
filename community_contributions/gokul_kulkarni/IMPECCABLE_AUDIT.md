---
target: .
total_score: 12
max_score: 20
p0_count: 0
p1_count: 4
p2_count: 5
p3_count: 2
target_identity: "file:/Users/gokulkulkarni/orca/workspaces/undercover/shrimpfish"
timestamp: 2026-12-09T07-13-03Z
slug: project
---
# Audit: UnderCover dashboard

| # | Dimension | Score | Key finding |
|---|---|---|---|
| 1 | Accessibility | 2 | Decided chip 3.96:1; one page title for every view; polled updates silent |
| 2 | Performance | 3 | Four pollers refetch every 2-3s, even in a background tab |
| 3 | Theming | 3 | Solid tokens and dark mode; a couple of hard-coded values |
| 4 | Responsive Design | 1 | No breakpoints; sideways scroll at 375px; pinned bars take 59% of a phone screen |
| 5 | Implementation Integrity | 3 | Coherent; line-length problems on reading surfaces |
| **Total** | | **12/20** | **Acceptable** |

Implementation Integrity verdict: pass.

P1: Decided chip contrast 3.96:1 (styles.css .chip.decided; brand-pinned, needs a decision) - colorize
P1: No responsive layout; header and queue table overflow at 375px - adapt
P1: Fixed token panel and sticky status bar cover content - layout
P1: One page title for every view (WCAG 2.4.2) - harden
P2: Polled updates are silent (4.1.3) - harden
P2: No h1 on any page - typeset
P2: Lines run 120-130 characters (claim story, documents, instructions) - layout
P2: Error text 3.6:1 on white, no role=alert - colorize
P2: Small targets (claim links 69x19, back link 20px, Hide ~26px) - adapt
P3: Polling never pauses in hidden tabs - optimize
P3: Stragglers in document paragraphs - typeset

Recommended: adapt, layout, colorize, harden, typeset, optimize, then polish.
