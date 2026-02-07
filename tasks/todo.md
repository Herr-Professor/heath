# Todo

## Plan
- [x] Review frame generation pipeline and locate monotonic clamp (max-accumulate) logic.
- [x] Identify reconstruction `s` jitter source (nearest-point projection / quantization) and evaluate alternatives.
- [x] Implement a monotonic smoothing strategy that preserves motion without flattening.
- [x] Validate on reported events (e.g., Abu Dhabi) and compare static ratios before/after.
- [x] Regenerate Abu Dhabi frames with updated progress logic.
- [x] Validate per-driver monotonic movement across each lap and across the full race using generated frames.
- [x] Diagnose “F1 style” motion issues in the webapp playback (rendering/interpolation/heading).
- [x] Implement motion smoothing and/or speed profile improvements (as agreed).
- [ ] Re-verify Abu Dhabi playback metrics after changes.
- [x] Rework start-grid to on-track grid slots with real track width and spacing.
- [x] Add lateral spacing logic so cars in packs don’t overlap on-track.
- [x] Improve label collision handling for tight packs.
- [x] Generate new track_reference from FastF1 cached position data for Abu Dhabi.
- [x] Regenerate Abu Dhabi frames using the new track_reference.

## Progress
- [x] Inspect code paths for frame generation and reconstruction.
- [x] Reproduce issue metrics from reports/logs.
- [x] Apply fix and update tests/logs if present.
- [x] Rebuild Abu Dhabi frames and verify race completion end-to-end.
- [x] Review front-end playback pipeline (race_engine/main/car_renderer).
- [x] Implement on-track grid placement and pack spacing.
- [x] Build FastF1 cache-based track_reference generator.

## Review
- Validation: Abu Dhabi sample pairs now show 0/20 static drivers vs 19-20/20 baseline in all samples.
- Validation: Abu Dhabi frames now have 0 monotonicity or lap-regression violations. Drivers COL/GAS/HAD/LAW end at lap 57 (laptimes max), FER_AI ends early due to sim pace vs race duration.
- Playback changes applied; requires visual confirmation in the running app.
- Grid staging updated with wider spacing, lateral offset, and grid-aware labels; needs visual confirmation.
- Grid scene replaced with on-track grid and pack spacing; needs visual confirmation.
- FastF1 cache-derived track reference generated for Abu Dhabi; frames regenerated.
