# FIA 2025 Sporting Regulations (Issue 5, 2025-04-30) — Strategy-Relevant Summary

Source: `season_sim/rules/fia_2025_formula_1_sporting_regulations_issue_5_2025-04-30.pdf`

## Championship Points (Article 6)
- **Race points** (Article 6.4): 25–18–15–12–10–8–6–4–2–1 for positions 1–10.
- **Sprint points** (Article 6.4): 8–7–6–5–4–3–2–1 for positions 1–8.
- **Shortened races** (Article 6.5): reduced points are awarded if race distance is below 75% of scheduled distance; no points if fewer than 2 laps completed; a minimum of 2 green-flag laps (no SC/VSC) are required for reduced points to be awarded.

## Tyre Usage Rules (Article 30.2)
- **Dry-tyre usage requirement (most races)**: if dry, each driver must use **at least two different dry compounds** during the race, one of which must be a mandatory race compound defined by FIA prior to the event.
- **Monaco special case**: requires at least three sets of tyres used during the race, and (if dry) at least two different dry compounds, with penalties for non-compliance.
- **Penalty for not meeting dry-tyre requirement**: disqualification if race is completed; time penalties if race suspended and not resumed.
- **Safety car start/resume**: if a session starts or restarts behind the safety car, wet tyres are compulsory until the safety car enters the pits; changing to another spec during this time incurs penalties.

## Safety Car / VSC (Articles 55–56)
- **Safety Car** and **VSC** procedures neutralize the race and constrain speeds and overtaking. 
- **VSC-specific rule**: penalties or pit actions during VSC can be restricted and may incur additional penalties (details in Article 56).

## Sprint Session & Race (Article 53–61)
- Defines sprint session procedure, classification, and post-session rules that determine sprint points and grid implications.

---

## Implementation Notes for Simulator
- Encode **points logic** (full + reduced-distance) exactly as in Article 6.
- Enforce **dry-tyre usage constraints** in strategy search; illegal strategies are rejected.
- Implement **SC/VSC flags** as race-state modifiers for pace, overtaking, and pit legality.
- Include **Monaco special case** for tyre set usage.

