# My Week 1 Day 3 pilot, explained line by line

*Shashikant Kalam*

My build of the claims pilot, made with Claude Code, is on [my fork](https://github.com/shashik1990/undercover/tree/week1day3-shashikant). It has the backend, the dashboard and the UnderCover Agent from the spec. I also added two guides to the code and a dark mode switch.

## Two guides to how it works

If you have a working pilot but aren't sure what happens inside it, start here:

- [How it works](https://github.com/shashik1990/undercover/blob/week1day3-shashikant/docs/HOW_IT_WORKS.md) explains how the backend, agent and dashboard fit together, for newcomers to the code.
- [Agent internals](https://github.com/shashik1990/undercover/blob/week1day3-shashikant/docs/AGENT_INTERNALS.md) follows the agent line by line, into LangChain's own code behind `create_agent`.

## Dark mode

The brand's dark colors only showed when the computer was in dark mode. A checkbox in the navigation bar now switches the theme, and the browser remembers the choice. The colors already used CSS `light-dark()`, so the switch only has to set `color-scheme` on the page. The code is in [ThemeToggle.tsx](https://github.com/shashik1990/undercover/blob/week1day3-shashikant/dashboard/src/ThemeToggle.tsx).

## Takeaways

- **Put the $1,000 rule in the backend, not the prompt.** A model can ignore an instruction. Here the payment operation itself refuses until a handler signs off, and a test has a stub model try to pay $1,500 anyway.
- **Give each run tools for one claim only.** The agent's tools take no claim ID, so it can't read or pay a different claim by mistake.
- **Return refusals to the agent as text.** When the backend says no, the agent reads the reason and carries on, so the run doesn't crash.
