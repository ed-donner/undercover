# Code standards

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.

7. Prefer existing abstractions over introducing
   new ones.

8. Do not introduce dependencies without a clear
   justification.

9. Keep business logic separate from infrastructure
   and UI, without adding unnecessary layers.

10. Handle expected failures explicitly.
    Never silently suppress errors.