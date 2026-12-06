# AI Agent Guide — `nbrain-sfda-gs1-tatmeen`

- **Author**: Eng. Nadeem Mohamed Badr El-Din (`https://nadeembadr.com`, ORCID `0009-0005-5836-2631`)
- **Organization**: NBrain (`https://nbra.in`)
- **Determinism Rule**: Never introduce floating-point (`float`/`double`) for currency, check-digit, or statutory tax/benefit arithmetic. Use integer minor units or `Decimal` with `ROUND_HALF_UP`.
- **Cross-Language Parity**: Any change to core logic must keep `tests/golden_vectors.json` passing identically across all language implementations in this repository.
