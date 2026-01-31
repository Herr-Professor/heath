# Webapp Race Simulation Enhancement TODO

Based on user requirements: Real-time interpolated rendering, official F1 team colors, desktop-only, all events supported.

## Data Availability Summary

- **Tire Compound**: Available in `laptimes` parquet files, column `compound` (values: "HARD", "MEDIUM", "SOFT", etc.)
- **Pit Stop Data**: Infer from `stint` column changes in laptimes; no dedicated pit timing table
- **Stint Tracking**: `stint` column increments on pit stops
- **Progress Data**: Time-series `s` (track distance) per driver for interpolation
- **Race State**: SC/VSC windows inferred and stored in reconstruction data

---

## Implementation Tasks

### P0 - Critical Foundation

#### 1. Team Colors Mapping (F1 Official)
- [x] Create `season_sim/webapp/colors.py` with official 2025 F1 team colors
- [x] Map driver → team → color (e.g., "VER" → "Red Bull" → "#0600EF")
- [x] Include all 20 2025 F1 drivers + AI driver
- [x] Handle driver team changes (if any in 2025 season)

#### 2. New Data Pipeline - Interpolated Race Frames
- [x] Create preprocessing script `prepare_race_frames.py`
- [x] Load laptimes: extract `compound`, `stint`, `lap` per driver per time
- [x] Load reconstruction order data with race state
- [x] Generate interpolated frames at target FPS (e.g., 30fps = 33ms intervals)
- [x] For each frame, include:
  - `timestamp`: race time in seconds
  - `lap`: current lap number
  - `race_state`: GREEN/SC/VSC
  - `drivers[]`: array of driver states
    - `driver`: abbreviation
    - `position`: 1-N
    - `s`: interpolated track distance (0 to track_length)
    - `x`, `y`: screen coordinates (precomputed)
    - `compound`: current tire (SOFT/MEDIUM/HARD)
  - `gap_to_leader`: meters
- [x] Output: `season_sim/data/cache/race_frames/{event}.jsonl`

#### 3. Enhanced API Endpoints
- [x] `GET /api/race_detailed?event={name}` → full race metadata + frame URLs
- [x] `GET /api/race_frames?event={name}&start={t}&count={n}` → paginated frame data
- [x] `GET /api/drivers?event={name}` → driver list with team colors
- [~] `GET /api/track_geo?event={name}` → enhanced track with pit lane coordinates (basic track only)

### P0 - Frontend Core

#### 4. Real-Time Interpolation Engine
- [x] Refactor animation loop from discrete frames to continuous interpolation
- [x] Load frame data as keyframes, interpolate `s` values between frames
- [x] Support variable playback speed (0.5x to 16x)
- [x] Smooth car movement at target fps regardless of data stride
- [x] Chunked loading (300 frames at a time)

#### 5. Track Map Visualization
- [x] Replace red dots with team-colored car sprites
- [~] Add driver number/abbreviation labels next to cars (TODO)
- [x] Scale leader car slightly larger (or add halo effect)
- [x] Show cars in pit lane with different marker style (grayed/pulsing)
- [x] Add subtle direction indicators (small arrow/line showing velocity vector)

#### 6. HUD - Race Context Banner
- [x] Top banner with:
  - [x] Event name + session type
  - [x] Current lap: "LAP 23 / 57"
  - [x] Race timer: MM:SS.ms format
  - [x] Race state indicator (GREEN/SC/VSC badges)
- [x] Timeline scrubber with draggable playhead
- [x] Toast notification system (CSS prepared)

### P1 - Enhanced Visualization

#### 7. Rich Leaderboard Panel
- [x] Multi-column layout:
  - [x] Position #
  - [x] Driver (team-colored name + team badge if available)
  - [x] Compound icon (colored circle: red=soft, yellow=medium, white=hard)
  - [x] Gap to leader (with delta indicator)
  - [x] Gap to car ahead (interval) - displayed as "+Xm" to car ahead
- [x] Sortable by: position, gap, compound life (clickable headers)
- [x] Highlight position changes with animation (CSS transform transitions)

#### 8. Gap-to-Leader Chart
- [x] Time series chart: X=time, Y=gap in meters
- [x] Multi-line plot, one per driver
- [x] Color lines by team
- [x] Show SC/VSC periods as shaded background regions (yellow tint overlay)
- [x] Interactive: hover shows exact gap values (tooltip with driver name, gap, lap)

#### 9. Timeline Scrubber
- [x] Bottom control bar with draggable scrubber
- [x] Shows race progress as percentage
- [x] Click/drag to jump to any race moment
- [x] Playhead indicator moves during playback
- [~] Markers for: SC/VSC starts (CSS classes prepared), pit stops & overtakes pending

#### 10. SC/VSC Visual Indicators
- [x] Yellow border overlay on entire viewport during SC/VSC (body.sc-active/.vsc-active)
- [x] Big banner notification: "SAFETY CAR DEPLOYED" with flashing animation
- [x] Track map tint (via gap chart yellow shading)
- [ ] Cars shown in single file order (enforced by data)

### P2 - Advanced Features

#### 11. Pit Stop Visualization
- [x] Detect pit entry from lap time spike + stint change
- [x] Show cars with "PIT" badge and stopwatch icon (Badge only)
- [ ] Animate pit stop duration (2-3 second hold in pit lane)
- [ ] Display pit exit: car rejoins at reduced distance

#### 12. Overtake Detection & Animation
- [x] Detect position swaps between consecutive frames
- [ ] Highlight overtaking cars with arrows
- [x] Brief "Overtake! P3 → P2" notification toast
- [ ] Optional: show battle indicator when gaps < 1 second

#### 13. Driver Trails
- [x] Toggle to show recent position trail (last 5 seconds)
- [x] Fading line behind each car showing path taken
- [x] Color-coded by team

#### 14. Sector Time Display
- [ ] If sector data available: mini sector time comparison
- [ ] Current lap vs best lap vs leader deltas per sector

### P3 - Polish & Performance

#### 15. Zoom/Pan Track Map
- [x] Mouse wheel to zoom into track sections
- [x] Click-drag to pan when zoomed
- [ ] Reset view button
- [ ] Mini-map inset showing current viewport

#### 16. Follow Driver Mode
- [x] Click driver in leaderboard to "lock" camera
- [x] Track map centers on selected driver
- [x] Other cars shown relative to followed driver
- [x] Auto-pan to keep followed car visible

#### 17. Performance Optimization
- [ ] Implement frame data streaming (don't load all frames upfront)
- [ ] Web Workers for data processing
- [ ] Canvas pooling for car sprites
- [ ] Lazy load historical data for scrubber

#### 18. Responsive Desktop Layout
- [x] Fixed desktop-optimized layout (no mobile breakpoints needed)
- [ ] Resizable panels (drag to resize leaderboard vs track)
- [x] Fullscreen mode toggle

---

## Technical Architecture Decisions

### Data Format
```json
{
  "event": "Australian Grand Prix",
  "session": "Race",
  "total_laps": 57,
  "track_length_m": 5278,
  "drivers": [
    {"abbr": "VER", "team": "Red Bull Racing", "color": "#0600EF", "number": 1}
  ],
  "keyframes": [
    {
      "t": 0.0,
      "lap": 1,
      "state": "GREEN",
      "drivers": [
        {"abbr": "VER", "pos": 1, "s": 120.5, "compound": "SOFT", "in_pit": false, "gap_leader": 0, "gap_ahead": null}
      ]
    }
  ]
}
```

### Frontend Stack
- **Keep**: Vanilla JS (no build step needed), Canvas 2D API
- **Add**: 
  - Interpolation utility functions
  - Color constants module
  - Event bus for race state changes

### Backend Changes
- Keep Flask, add new endpoints
- Precompute interpolated frames offline (not on-demand)
- Serve frames as JSON Lines for streaming

---

## File Structure

```
season_sim/webapp/
  app.py                          # Extended Flask API
  colors.py                       # Team/driver color mapping
  data/
    race_frame_generator.py       # Preprocessing script
  static/
    index.html                    # Refactored UI
    js/
      race_engine.js              # Interpolation + animation loop
      renderer.js                 # Canvas rendering functions
      ui.js                       # HUD + controls
      colors.js                   # Team color constants
      api.js                      # API client
    css/
      style.css                   # F1-style dark theme
```

---

## Development Phases

**Phase 1 (P0)**: Foundation ✅ DONE
- Team colors, interpolation pipeline, basic HUD, colored cars, timeline scrubber
- Goal: Race is watchable with context

**Phase 2 (P1)**: Enhanced Viewing
- Leaderboard v2, gap chart, timeline scrubber, SC indicators
- Goal: Rich F1 broadcast-like experience

**Phase 3 (P2)**: Race Events
- Pit stops, overtakes, trails, sectors
- Goal: Understand race dynamics

**Phase 4 (P3)**: Polish
- Zoom/follow, performance, fullscreen
- Goal: Professional-grade tool

---

## Questions for Future

1. Do we want to add AI driver visual distinction (glow/outline)?
2. Should we add audio cues (engine sounds, SC siren)?
3. Export race replay as video/gif capability?
4. Compare mode: side-by-side two races?
