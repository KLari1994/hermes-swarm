// Hermes Swarm — Desktop Control Center, Live Pixel Nous Girl Stage, Side Pane & Settings Model Picker
// Zero-build ESM targeting @hermes/plugin-sdk (no JSX, strict SDK-only imports).
import {
  host,
  atom,
  useValue,
  ROUTES_AREA,
  SIDEBAR_NAV_AREA,
  PANES_AREA,
  STATUSBAR_AREAS,
  PALETTE_AREA,
  SETTINGS_PLUGINS_AREA,
  pluginSettingsHref,
  Codicon,
  relativeTime,
  haptic,
} from '@hermes/plugin-sdk'
import * as React from 'react'

const h = React.createElement
const { useState, useEffect, useMemo, useRef } = React

const PLUGIN_ID = 'hermes-swarm'
const ROUTE_PATH = '/swarm'

// ── Reactive plugin-local state ──────────────────────────────────────────────
const $rev = atom(0)
const $selectedSwarmId = atom(null)
const $selectedBotName = atom(null)
const $activeTab = atom('overview') // 'overview' | 'bots' | 'board'
const $stateData = atom(null)
const $loading = atom(false)
const $backendError = atom(null)
const $liveModels = atom(null)
const $modelsLoading = atom(false)
const $highlightSeq = atom(null)
const $coordLive = atom({}) // swarm_id -> { runtimeId, storedId, busy, statusText, updatedAt }
const $emptyObj = atom({})

let CTX = null

// ── 28x28 Pixel-Art Nous Research Girl Sprite (modeled on official nous-girl-black.svg) ──
const NOUS_GIRL_GRID = [
  '............................',
  '.........KKKKKKKKKK.........',
  '.......KKKKKHHHKKKKKK.......',
  '......KKKKKKKHHHKKKKKK......',
  '.....KKKKKKKKKHHHKKKKKK.....',
  '....KKSSKKSSKKKHHKKSSKKK....',
  '...KKKSSKKSSKKKHHKKSSKKKK...',
  '...KKKKKKKKKKKKHHKKKKKKKK...',
  '..KKKKKKKKKKKKKHHKKKKKKKK...',
  '..KKKKKKKFFKKKKHHKKKKKKKK...',
  '..KKKKFFFFFFKKKHHHHKKKKKK...',
  '..KKKFFFFFFFFKKHGGHKKKKKK...',
  '..KKKFEWFFFEWKKHGGHKKKKKK...',
  '..KKKFEKFFFEKKKHHHHKKKKKK...',
  '...KKFBFBFFFBKKHHHHKKKKKK...',
  '...KKFFFFFFFFKKKHHKKKKKKK...',
  '...KKKFFBBFFFKKKKKKKSKKKK...',
  '...KKKFFFFFFFKKKKKKKSKKKK...',
  '..KKKKKFFFFFKKKKKKKKSKKKK...',
  '.KKKKKKKFFFKKKKKKKKKSKKKK...',
  'KK.KKKKKKFFKFFKKKKKKSKKK....',
  'KKK.KKKKKKKFFFFKKKKKSKKK....',
  '.KKKKKKKK.KFFFFFKKKKSKK.....',
  '..KKKKKK..KKFFFFFKKKKKK.....',
  '....KKK..KFFKKFFFFKKKK......',
  '........KFFK..KFFFFKK.......',
  '.......KKFK....KFFKK........',
  '............................',
]

const ROLE_HUES = {
  coordinator: 38,
  architect: 262,
  builder: 217,
  researcher: 172,
  verifier: 142,
  narrator: 330,
}

const DEFAULT_ROLE_ACCESSORY = {
  coordinator: 'crown',
  architect: 'compass',
  builder: 'wrench',
  researcher: 'magnifier',
  verifier: 'shield',
  narrator: 'book',
}

// 9x9 / 9x5 crisp pixel accessories placed cleanly on a 32x32 canvas
const ACCESSORY_GRIDS = {
  crown: {
    x: 11,
    y: 0,
    backed: false,
    rows: [
      '.A..A..A.',
      'AA.AAA.AA',
      'ALALALALA',
      'AAAAAAAAA',
      'KKKKKKKKK',
    ],
  },
  compass: {
    x: 22,
    y: 22,
    backed: true,
    rows: [
      '....K....',
      '...KAK...',
      '..KALAK..',
      '..KA.AK..',
      '.KA...AK.',
      '.KL...LK.',
      'KA.....AK',
      'K.......K',
    ],
  },
  wrench: {
    x: 22,
    y: 22,
    backed: true,
    rows: [
      '.....KK..',
      '....KAAK.',
      '....KALAK',
      '...KAAKK.',
      '..KAAK...',
      '.KAAK....',
      'KALK.....',
      'KKK......',
    ],
  },
  magnifier: {
    x: 22,
    y: 22,
    backed: true,
    rows: [
      '..KKKK...',
      '.KAFLAK..',
      '.KFFAAK..',
      '.KAAAKK..',
      '..KKKKAK.',
      '.....KAK.',
      '......KAK',
      '.......KK',
    ],
  },
  shield: {
    x: 22,
    y: 22,
    backed: true,
    rows: [
      '.KKKKKKK.',
      'KAAAAAAAK',
      'KAAAAFLAK',
      'KAAAFAAAK',
      'KAFKAAAK.',
      '.KAAFAKK.',
      '..KAAAK..',
      '...KKK...',
    ],
  },
  book: {
    x: 22,
    y: 23,
    backed: true,
    rows: [
      '.KKK.KKK.',
      'KFFFKFFFK',
      'KFLFKFLFK',
      'KFFFKFFFK',
      'KAAAKAAAK',
      'KFFFKFFFK',
      'KKKKKKKKK',
    ],
  },
  terminal: {
    x: 22,
    y: 23,
    backed: true,
    rows: [
      'KKKKKKKKK',
      'KAKKKKKKK',
      'KKAKKKKKK',
      'KAKKLLKKK',
      'KKKKKKKKK',
      'KKKKKKKKK',
    ],
  },
}

function accessoryForRole(roleId, rolesList, targetType) {
  if (targetType === 'external') return 'terminal'
  if (Array.isArray(rolesList)) {
    const found = rolesList.find(r => r.id === roleId)
    if (found && found.accessory) return found.accessory
  }
  const key = String(roleId || 'builder').toLowerCase()
  return DEFAULT_ROLE_ACCESSORY[key] || 'wrench'
}

function hueForRole(roleId, rolesList) {
  if (Array.isArray(rolesList)) {
    const found = rolesList.find(r => r.id === roleId)
    if (found && typeof found.hue === 'number') return found.hue
  }
  const key = String(roleId || 'builder').toLowerCase()
  if (Object.prototype.hasOwnProperty.call(ROLE_HUES, key)) return ROLE_HUES[key]
  let hash = 0
  for (let i = 0; i < key.length; i++) hash = (hash * 31 + key.charCodeAt(i)) % 360
  return hash
}

// Precompute horizontal RLE pixel runs once for fast SVG rendering
function compilePixelRuns(grid, blink) {
  const runs = []
  const haloRuns = []
  const rows = grid.length
  const cols = grid[0].length
  for (let y = 0; y < rows; y++) {
    let x = 0
    while (x < cols) {
      let ch = grid[y][x]
      if (ch === '.') {
        const adj =
          (y > 0 && grid[y - 1][x] !== '.') ||
          (y + 1 < rows && grid[y + 1][x] !== '.') ||
          (x > 0 && grid[y][x - 1] !== '.') ||
          (x + 1 < cols && grid[y][x + 1] !== '.')
        if (adj) haloRuns.push([x, y, 1])
        x++
        continue
      }
      if (blink && ch === 'E') ch = 'F'
      let end = x + 1
      while (end < cols) {
        let next = grid[y][end]
        if (blink && next === 'E') next = 'F'
        if (next !== ch) break
        end++
      }
      runs.push([x, y, end - x, ch])
      x = end
    }
  }
  return { runs, haloRuns }
}

const SPRITE_OPEN = compilePixelRuns(NOUS_GIRL_GRID, false)
const SPRITE_BLINK = compilePixelRuns(NOUS_GIRL_GRID, true)

// ── Theme-token scoped CSS (zero hardcoded hex colors) ───────────────────────
const SWARM_CSS = `
.hs-root {
  color: var(--ui-text, inherit);
  font-family: var(--dt-font-sans, system-ui, -apple-system, sans-serif);
  font-size: 13px;
  line-height: 1.45;
  height: 100%;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}
.hs-root *, .hs-root *::before, .hs-root *::after { box-sizing: border-box; }
.hs-mono { font-family: var(--dt-font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); }
.hs-muted { color: var(--ui-text-tertiary, var(--ui-text-secondary, currentColor)); opacity: 0.85; }
.hs-sub { color: var(--ui-text-secondary, currentColor); opacity: 0.92; }

.hs-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--ui-border, color-mix(in srgb, currentColor 14%, transparent));
  flex-shrink: 0;
  flex-wrap: wrap;
}
.hs-tabs {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 16px 0;
  border-bottom: 1px solid var(--ui-border, color-mix(in srgb, currentColor 14%, transparent));
  flex-shrink: 0;
}
.hs-tab {
  padding: 6px 12px 8px;
  font-size: 12.5px;
  font-weight: 500;
  background: transparent;
  border: 0;
  border-bottom: 2px solid transparent;
  color: var(--ui-text-secondary, currentColor);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.hs-tab:hover { color: var(--ui-text, currentColor); }
.hs-tab[data-active="1"] {
  color: var(--ui-text, currentColor);
  border-bottom-color: var(--ui-accent, currentColor);
}

.hs-scroll {
  flex: 1 1 0%;
  min-height: 0;
  overflow-y: auto;
  padding: 16px;
}
.hs-pane-scroll {
  flex: 1 1 0%;
  min-height: 0;
  overflow-y: auto;
  padding: 10px;
}

.hs-card {
  background: var(--ui-surface, color-mix(in srgb, currentColor 4%, transparent));
  border: 1px solid var(--ui-border, color-mix(in srgb, currentColor 14%, transparent));
  border-radius: 10px;
  padding: 12px 14px;
}
.hs-card-hover {
  cursor: pointer;
  transition: border-color 120ms ease, background-color 120ms ease, transform 120ms ease;
}
.hs-card-hover:hover {
  border-color: var(--ui-accent, color-mix(in srgb, currentColor 35%, transparent));
}
.hs-card-selected {
  border-color: var(--ui-accent, currentColor);
  background: color-mix(in srgb, var(--ui-accent, currentColor) 7%, var(--ui-surface, transparent));
}

/* Pixel Swarm Stage — retro-cyber command deck */
.hs-stage {
  position: relative;
  border-radius: 12px;
  padding: 14px;
  border: 1px solid var(--ui-border, color-mix(in srgb, currentColor 16%, transparent));
  background:
    radial-gradient(circle at 1px 1px, color-mix(in srgb, currentColor 11%, transparent) 1px, transparent 0),
    var(--ui-surface, color-mix(in srgb, currentColor 4%, transparent));
  background-size: 16px 16px;
  overflow: hidden;
}
.hs-stage-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 10px;
}
.hs-desk {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 10px 10px 11px;
  border-radius: 10px;
  border: 1px solid var(--ui-border, color-mix(in srgb, currentColor 14%, transparent));
  background: color-mix(in srgb, var(--ui-bg, Canvas) 82%, var(--ui-surface, transparent));
  cursor: pointer;
  transition: transform 140ms ease, border-color 140ms ease, box-shadow 140ms ease;
  text-align: center;
}
.hs-desk:hover {
  transform: translateY(-2px);
  border-color: hsl(var(--hs-hue, 217) 78% 58%);
}
.hs-desk[data-status="working"] {
  border-color: color-mix(in srgb, hsl(var(--hs-hue, 217) 80% 56%) 65%, transparent);
  box-shadow: 0 0 0 1px color-mix(in srgb, hsl(var(--hs-hue, 217) 80% 56%) 22%, transparent),
              0 6px 18px -10px color-mix(in srgb, hsl(var(--hs-hue, 217) 80% 56%) 55%, transparent);
}
.hs-desk[data-status="done"] {
  border-color: color-mix(in srgb, var(--ui-success, hsl(142 70% 45%)) 50%, transparent);
}
.hs-desk[data-status="failed"] {
  border-color: color-mix(in srgb, var(--ui-danger, hsl(0 75% 55%)) 55%, transparent);
}
.hs-bubble {
  width: 100%;
  font-size: 11px;
  line-height: 1.35;
  padding: 5px 8px;
  border-radius: 7px;
  background: var(--ui-surface, color-mix(in srgb, currentColor 6%, transparent));
  border: 1px solid var(--ui-border, color-mix(in srgb, currentColor 12%, transparent));
  color: var(--ui-text-secondary, currentColor);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  min-height: 36px;
}

/* Pixel Sprite Animations */
.hs-sprite-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  line-height: 0;
}
.hs-sprite-working {
  animation: hs-bob 0.85s steps(2, end) infinite;
}
.hs-sprite-killed {
  opacity: 0.38;
  filter: grayscale(1);
}
.hs-sprite-led {
  animation: hs-led-pulse 1.2s ease-in-out infinite;
}
.hs-spark {
  animation: hs-spark-float 1.1s steps(2, end) infinite;
}

.hs-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 28px;
  padding: 4px 10px;
  border-radius: 7px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  border: 1px solid var(--ui-border, color-mix(in srgb, currentColor 18%, transparent));
  background: var(--ui-surface-raised, color-mix(in srgb, currentColor 6%, transparent));
  color: var(--ui-text, currentColor);
}
.hs-btn:hover:not(:disabled) {
  border-color: var(--ui-accent, color-mix(in srgb, currentColor 35%, transparent));
}
.hs-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.hs-btn-primary {
  background: var(--ui-accent, currentColor);
  border-color: var(--ui-accent, currentColor);
  color: var(--ui-accent-foreground, var(--ui-bg, Canvas));
}
.hs-btn-danger {
  border-color: color-mix(in srgb, var(--ui-danger, currentColor) 45%, transparent);
  color: var(--ui-danger, currentColor);
}

.hs-input, .hs-select, .hs-textarea {
  width: 100%;
  min-height: 30px;
  padding: 5px 9px;
  border-radius: 7px;
  font-size: 12.5px;
  font-family: inherit;
  color: var(--ui-text, currentColor);
  background: var(--ui-bg, transparent);
  border: 1px solid var(--ui-border, color-mix(in srgb, currentColor 18%, transparent));
}
.hs-textarea { min-height: 64px; resize: vertical; line-height: 1.4; }
.hs-input:focus, .hs-select:focus, .hs-textarea:focus {
  outline: none;
  border-color: var(--ui-accent, currentColor);
}

.hs-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 500;
  border: 1px solid var(--ui-border, color-mix(in srgb, currentColor 16%, transparent));
  background: color-mix(in srgb, currentColor 5%, transparent);
  white-space: nowrap;
}
.hs-pill-role {
  border-color: color-mix(in srgb, hsl(var(--hs-hue, 217) 75% 55%) 45%, transparent);
  background: color-mix(in srgb, hsl(var(--hs-hue, 217) 75% 55%) 12%, transparent);
  color: hsl(var(--hs-hue, 217) 80% 62%);
}
.hs-pill-working {
  border-color: color-mix(in srgb, var(--ui-accent, currentColor) 45%, transparent);
  background: color-mix(in srgb, var(--ui-accent, currentColor) 12%, transparent);
  color: var(--ui-accent, currentColor);
}
.hs-pill-done {
  border-color: color-mix(in srgb, var(--ui-success, currentColor) 45%, transparent);
  background: color-mix(in srgb, var(--ui-success, currentColor) 12%, transparent);
  color: var(--ui-success, currentColor);
}
.hs-pill-failed {
  border-color: color-mix(in srgb, var(--ui-danger, currentColor) 45%, transparent);
  background: color-mix(in srgb, var(--ui-danger, currentColor) 12%, transparent);
  color: var(--ui-danger, currentColor);
}
.hs-pill-waiting {
  border-color: color-mix(in srgb, var(--ui-warning, currentColor) 40%, transparent);
  background: color-mix(in srgb, var(--ui-warning, currentColor) 10%, transparent);
  color: var(--ui-warning, currentColor);
}

.hs-dot {
  width: 7px;
  height: 7px;
  border-radius: 999px;
  display: inline-block;
  flex-shrink: 0;
  background: var(--ui-text-tertiary, currentColor);
}
.hs-dot-working { background: var(--ui-accent, currentColor); animation: hs-pulse 1.5s infinite ease-in-out; }
.hs-dot-done { background: var(--ui-success, currentColor); }
.hs-dot-failed { background: var(--ui-danger, currentColor); }
.hs-dot-waiting { background: var(--ui-warning, currentColor); }
.hs-dot-killed { opacity: 0.35; }

.hs-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 10px;
}
.hs-split {
  display: grid;
  grid-template-columns: minmax(260px, 340px) minmax(0, 1fr);
  gap: 12px;
  height: 100%;
  min-height: 0;
}
@media (max-width: 820px) {
  .hs-split { grid-template-columns: 1fr; }
}
.hs-bar-track {
  height: 6px;
  border-radius: 999px;
  background: color-mix(in srgb, currentColor 10%, transparent);
  overflow: hidden;
}
.hs-bar-fill {
  height: 100%;
  border-radius: 999px;
  background: var(--ui-accent, currentColor);
  transition: width 220ms ease;
}
.hs-row { display: flex; align-items: center; gap: 8px; }
.hs-col { display: flex; flex-direction: column; gap: 8px; }
.hs-between { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.hs-wrap { flex-wrap: wrap; }
.hs-truncate { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.hs-msg {
  padding: 9px 11px;
  border-radius: 8px;
  border: 1px solid var(--ui-border, color-mix(in srgb, currentColor 12%, transparent));
  background: var(--ui-surface, color-mix(in srgb, currentColor 3%, transparent));
  transition: border-color 180ms ease, background-color 180ms ease;
}
.hs-msg-done {
  border-color: color-mix(in srgb, var(--ui-success, currentColor) 40%, transparent);
  background: color-mix(in srgb, var(--ui-success, currentColor) 6%, var(--ui-surface, transparent));
}
.hs-msg-highlight {
  border-color: var(--ui-accent, currentColor);
  background: color-mix(in srgb, var(--ui-accent, currentColor) 10%, var(--ui-surface, transparent));
}
.hs-mention {
  display: inline-block;
  padding: 0 5px;
  border-radius: 5px;
  font-weight: 600;
  background: color-mix(in srgb, var(--ui-accent, currentColor) 14%, transparent);
  color: var(--ui-accent, currentColor);
}
.hs-seq-link {
  display: inline-block;
  padding: 0 4px;
  border-radius: 4px;
  font-family: var(--dt-font-mono, ui-monospace, monospace);
  font-size: 11.5px;
  font-weight: 600;
  border: 0;
  cursor: pointer;
  background: color-mix(in srgb, currentColor 10%, transparent);
  color: var(--ui-text, currentColor);
}
.hs-seq-link:hover {
  background: color-mix(in srgb, var(--ui-accent, currentColor) 20%, transparent);
  color: var(--ui-accent, currentColor);
}
.hs-label {
  display: block;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: var(--ui-text-secondary, currentColor);
  margin-bottom: 4px;
}

/* Handoff Graph & Event Replay */
.hs-graph-wrap {
  position: relative;
  width: 100%;
  min-height: 300px;
  border-radius: 10px;
  border: 1px solid var(--ui-border, color-mix(in srgb, currentColor 14%, transparent));
  background: color-mix(in srgb, var(--ui-bg, Canvas) 88%, var(--ui-surface, transparent));
  overflow: hidden;
}
.hs-graph-svg {
  display: block;
  width: 100%;
  height: 100%;
}
.hs-edge-active {
  stroke-dasharray: 5 4;
  animation: hs-dash 1.2s linear infinite;
}
.hs-replay-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 9px;
  border: 1px solid var(--ui-border, color-mix(in srgb, currentColor 15%, transparent));
  background: color-mix(in srgb, var(--ui-bg, Canvas) 82%, var(--ui-surface, transparent));
  flex-wrap: wrap;
}
.hs-reel-stage {
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid var(--ui-border, color-mix(in srgb, currentColor 15%, transparent));
  background: color-mix(in srgb, var(--ui-bg, Canvas) 90%, var(--ui-surface, transparent));
}
.hs-reel-img {
  display: block;
  width: 100%;
  max-height: 420px;
  object-fit: contain;
  background: color-mix(in srgb, currentColor 4%, transparent);
}
.hs-reel-strip {
  display: flex;
  gap: 8px;
  overflow-x: auto;
  padding: 4px 2px;
}
.hs-reel-thumb {
  flex: 0 0 116px;
  border-radius: 8px;
  overflow: hidden;
  border: 2px solid var(--ui-border, color-mix(in srgb, currentColor 16%, transparent));
  background: var(--ui-surface, transparent);
  cursor: pointer;
  padding: 0;
  text-align: left;
}
.hs-reel-thumb[data-active="1"] {
  border-color: var(--ui-accent, currentColor);
}
.hs-reel-compare {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  padding: 8px;
}
@media (max-width: 720px) {
  .hs-reel-compare { grid-template-columns: 1fr; }
}
.hs-seg {
  display: inline-flex;
  border-radius: 7px;
  border: 1px solid var(--ui-border, color-mix(in srgb, currentColor 18%, transparent));
  overflow: hidden;
  background: var(--ui-bg, transparent);
}
.hs-seg button {
  border: 0;
  background: transparent;
  color: var(--ui-text-secondary, currentColor);
  padding: 4px 9px;
  font-size: 11.5px;
  font-weight: 500;
  cursor: pointer;
  min-height: 26px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.hs-seg button[data-active="1"] {
  background: var(--ui-accent, currentColor);
  color: var(--ui-accent-foreground, var(--ui-bg, Canvas));
}

@keyframes hs-dash {
  to { stroke-dashoffset: -18; }
}
@keyframes hs-pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.4; transform: scale(0.85); }
}
@keyframes hs-bob {
  0%, 100% { transform: translateY(0px); }
  50% { transform: translateY(-2px); }
}
@keyframes hs-led-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.45; }
}
@keyframes hs-spark-float {
  0%, 100% { transform: translateY(0px); opacity: 0.95; }
  50% { transform: translateY(-1px); opacity: 0.45; }
}
@media (prefers-reduced-motion: reduce) {
  .hs-sprite-working, .hs-sprite-led, .hs-spark, .hs-dot-working { animation: none !important; }
}
`

// ── Pixel Nous Research Girl Sprite Component ────────────────────────────────

function NousGirlSprite({
  size = 36,
  role = 'builder',
  status = 'waiting',
  roles = null,
  seed = '',
  animate = true,
  accessory = null,
  targetType = 'model',
}) {
  const [blinking, setBlinking] = useState(false)

  useEffect(() => {
    if (!animate || status === 'killed' || size < 22) return
    let active = true
    let timer = null
    let offset = 0
    for (let i = 0; i < seed.length; i++) offset += seed.charCodeAt(i) * 37
    const schedule = first => {
      const wait = first ? 1400 + (offset % 3200) : 3400 + ((offset + Date.now()) % 3600)
      timer = setTimeout(() => {
        if (!active) return
        setBlinking(true)
        timer = setTimeout(() => {
          if (!active) return
          setBlinking(false)
          schedule(false)
        }, 160)
      }, wait)
    }
    schedule(true)
    return () => {
      active = false
      if (timer) clearTimeout(timer)
    }
  }, [animate, status, size, seed])

  const hue = hueForRole(role, roles)
  const accKey = accessory || accessoryForRole(role, roles, targetType)
  const accSpec = size >= 24 && accKey && accKey !== 'none' ? ACCESSORY_GRIDS[accKey] : null
  const compiled = blinking ? SPRITE_BLINK : SPRITE_OPEN
  const inkFill = 'hsl(225 25% 10%)'
  const faceFill = 'hsl(220 35% 97%)'
  const blushFill = 'hsl(218 22% 78%)'
  const headFill = `hsl(${hue} 84% 56%)`
  const ledFill =
    status === 'done'
      ? 'hsl(142 82% 72%)'
      : status === 'failed'
        ? 'hsl(0 88% 72%)'
        : `hsl(${hue} 96% 84%)`
  const haloFill = 'color-mix(in srgb, var(--ui-text, currentColor) 26%, transparent)'
  const badgeBg = 'color-mix(in srgb, var(--ui-bg, Canvas) 92%, var(--ui-surface, transparent))'

  const colorFor = ch => {
    if (ch === 'K' || ch === 'E') return inkFill
    if (ch === 'F' || ch === 'S' || ch === 'W') return faceFill
    if (ch === 'B') return blushFill
    if (ch === 'H' || ch === 'A') return headFill
    if (ch === 'G' || ch === 'L') return ledFill
    return inkFill
  }

  const wrapClass =
    'hs-sprite-wrap' +
    (animate && status === 'working' ? ' hs-sprite-working' : '') +
    (status === 'killed' ? ' hs-sprite-killed' : '')

  const ox = 2
  const oy = 3

  const accNodes = []
  if (accSpec) {
    if (accSpec.backed) {
      accNodes.push(
        h('rect', {
          key: 'acc-bg',
          x: accSpec.x - 1,
          y: accSpec.y - 1,
          width: 11,
          height: accSpec.rows.length + 2,
          rx: 1.5,
          fill: badgeBg,
          opacity: 0.94,
        })
      )
    }
    accSpec.rows.forEach((row, ry) => {
      for (let rx = 0; rx < row.length; rx++) {
        const ch = row[rx]
        if (ch === '.') continue
        accNodes.push(
          h('rect', {
            key: `a-${ry}-${rx}`,
            x: accSpec.x + rx,
            y: accSpec.y + ry,
            width: 1,
            height: 1,
            fill: colorFor(ch),
          })
        )
      }
    })
  }

  return h('span', {
    className: wrapClass,
    style: { width: `${size}px`, height: `${size}px`, '--hs-hue': hue },
    'aria-hidden': 'true',
  },
    h('svg', {
      width: size,
      height: size,
      viewBox: '0 0 32 32',
      shapeRendering: 'crispEdges',
      style: { display: 'block', imageRendering: 'pixelated' },
    },
      ...compiled.haloRuns.map(([x, y, w], idx) =>
        h('rect', { key: `h${idx}`, x: x + ox, y: y + oy, width: w, height: 1, fill: haloFill })
      ),
      ...compiled.runs.map(([x, y, w, ch], idx) =>
        h('rect', {
          key: `p${idx}`,
          x: x + ox,
          y: y + oy,
          width: w,
          height: 1,
          fill: colorFor(ch),
          className: ch === 'G' && status === 'working' ? 'hs-sprite-led' : undefined,
        })
      ),
      ...accNodes,
      // Hybrid profile pip (bottom-left) when running a named Hermes profile
      targetType === 'profile' && size >= 28 && h('g', null,
        h('rect', { x: 1, y: 24, width: 6, height: 6, rx: 1, fill: badgeBg, opacity: 0.94 }),
        h('rect', { x: 2, y: 25, width: 4, height: 4, fill: headFill }),
        h('rect', { x: 3, y: 26, width: 2, height: 2, fill: faceFill })
      ),
      // Live status indicator top-right
      status === 'working' && size >= 28 && h('g', { className: 'hs-spark' },
        h('rect', { x: 25, y: 3, width: 2, height: 2, fill: ledFill }),
        h('rect', { x: 28, y: 6, width: 2, height: 2, fill: headFill })
      ),
      status === 'done' && size >= 28 && h('g', null,
        h('rect', { x: 25, y: 2, width: 5, height: 5, fill: 'hsl(142 70% 42%)' }),
        h('rect', { x: 26, y: 4, width: 1, height: 2, fill: faceFill }),
        h('rect', { x: 27, y: 5, width: 1, height: 1, fill: faceFill }),
        h('rect', { x: 28, y: 3, width: 1, height: 2, fill: faceFill })
      ),
      status === 'failed' && size >= 28 && h('g', { className: 'hs-spark' },
        h('rect', { x: 25, y: 2, width: 5, height: 6, fill: 'hsl(0 78% 52%)' }),
        h('rect', { x: 27, y: 3, width: 1, height: 2, fill: faceFill }),
        h('rect', { x: 27, y: 6, width: 1, height: 1, fill: faceFill })
      )
    )
  )
}

// ── Helpers ──────────────────────────────────────────────────────────────────

function normalizeModelCatalog(raw) {
  if (!raw || typeof raw !== 'object') {
    return { current_provider: '', current_model: '', providers: [] }
  }
  const providers = (Array.isArray(raw.providers) ? raw.providers : [])
    .filter(p => p && (p.slug || p.id))
    .map(p => {
      const slug = String(p.slug || p.id).trim()
      const rawModels = Array.isArray(p.models) ? p.models : []
      const models = rawModels
        .map(m => {
          if (typeof m === 'string') return { id: m.trim(), label: m.trim(), featured: false }
          if (m && typeof m === 'object') {
            const id = String(m.id || m.model || m.name || '').trim()
            if (!id) return null
            return { id, label: String(m.label || m.name || id).trim(), featured: Boolean(m.featured) }
          }
          return null
        })
        .filter(Boolean)
      return {
        slug,
        name: String(p.name || slug).trim(),
        authenticated: Boolean(p.authenticated !== undefined ? p.authenticated : true),
        is_current: Boolean(p.is_current),
        models,
      }
    })
  return {
    current_provider: String(raw.provider || raw.current_provider || '').trim(),
    current_model: String(raw.model || raw.current_model || '').trim(),
    providers,
  }
}

async function fetchState(swarmId) {
  if (!CTX) return null
  $loading.set(true)
  try {
    const sid = swarmId !== undefined ? swarmId : $selectedSwarmId.get()
    const qs = sid ? `?swarm_id=${encodeURIComponent(sid)}` : ''
    const data = await CTX.rest(`/state${qs}`)
    const prevActive = $stateData.get()?.active
    $stateData.set(data)
    $backendError.set(null)
    if (data && data.active && data.active.id && !$selectedSwarmId.get()) {
      $selectedSwarmId.set(data.active.id)
    }
    if (prevActive && data?.active && prevActive.id === data.active.id && prevActive.status !== 'done' && data.active.status === 'done') {
      CTX.pet?.say?.(`Swarm "${data.active.goal.title}" finished!`, { id: 'swarm-done', ttlMs: 8000 })
    }
    return data
  } catch (err) {
    $backendError.set(err && err.message ? err.message : String(err))
    return null
  } finally {
    $loading.set(false)
  }
}

async function fetchLiveModels({ refresh = false } = {}) {
  $modelsLoading.set(true)
  try {
    let catalog = null
    if (host && typeof host.request === 'function') {
      try {
        const res = await host.request('model.options', {
          include_unconfigured: false,
          refresh: Boolean(refresh),
        })
        if (res && Array.isArray(res.providers)) {
          catalog = normalizeModelCatalog(res)
          if (CTX) {
            CTX.rest('/models/sync', { method: 'POST', body: catalog }).catch(() => {})
          }
        }
      } catch (_) {}
    }
    if (!catalog && CTX) {
      try {
        const backendModels = await CTX.rest('/models')
        catalog = normalizeModelCatalog(backendModels)
      } catch (_) {
        catalog = { current_provider: '', current_model: '', providers: [] }
      }
    }
    if (catalog) $liveModels.set(catalog)
    return catalog
  } finally {
    $modelsLoading.set(false)
  }
}

function formatModelBadge(provider, model) {
  const p = (provider || '').trim()
  const m = (model || '').trim()
  if (!p && !m) return 'inherit active'
  if (p && m) {
    const shortM = m.length > 26 ? `${m.slice(0, 24)}…` : m
    return `${p} · ${shortM}`
  }
  return p || m
}

function formatTargetBadge(obj) {
  if (!obj) return 'inherit active'
  const t = obj.target_type || 'model'
  if (t === 'profile') {
    const pname = obj.target_profile || (obj.target_label || '').replace(/^profile:/, '')
    return pname ? `profile:${pname}` : 'profile (unset)'
  }
  if (t === 'external') {
    const ext = obj.external_adapter || (obj.target_label || '').replace(/^ext:/, '') || 'custom'
    return `ext:${ext}`
  }
  return formatModelBadge(obj.provider, obj.model)
}

function statusPillClass(status) {
  if (status === 'working') return 'hs-pill hs-pill-working'
  if (status === 'done') return 'hs-pill hs-pill-done'
  if (status === 'failed') return 'hs-pill hs-pill-failed'
  if (status === 'waiting') return 'hs-pill hs-pill-waiting'
  return 'hs-pill'
}

function statusDotClass(status) {
  return `hs-dot hs-dot-${status || 'waiting'}`
}

function iconEl(name, size = 14) {
  if (Codicon) return h(Codicon, { name: name || 'hubot', style: { fontSize: `${size}px` } })
  return null
}

function renderMessageBody(text, onJumpSeq) {
  const parts = String(text || '').split(/(@#?[a-z0-9][a-z0-9_-]{0,31}|#\d+)/gi)
  return parts.map((part, idx) => {
    if (part.startsWith('@')) {
      return h('span', { key: idx, className: 'hs-mention' }, part)
    }
    if (/^#\d+$/.test(part)) {
      const seqNum = Number(part.slice(1))
      return h('button', {
        key: idx,
        type: 'button',
        className: 'hs-seq-link',
        title: `Jump to board post ${part}`,
        onClick: () => onJumpSeq && onJumpSeq(seqNum),
      }, part)
    }
    return part
  })
}

function fmtAgo(ts) {
  if (!ts) return ''
  try {
    if (typeof relativeTime === 'function') return relativeTime(ts * 1000)
  } catch (_) {}
  const secs = Math.max(0, Math.floor(Date.now() / 1000 - ts))
  if (secs < 60) return `${secs}s ago`
  if (secs < 3600) return `${Math.floor(secs / 60)}m ago`
  return `${Math.floor(secs / 3600)}h ago`
}

function openSwarmSettings(subpage) {
  try {
    if (typeof pluginSettingsHref === 'function') {
      host.navigate(pluginSettingsHref(PLUGIN_ID, subpage))
      return
    }
  } catch (_) {}
  host.navigate(`/settings?tab=plugins&plugin=${PLUGIN_ID}${subpage ? `&ppage=${subpage}` : ''}`)
}

function buildKickoffPrompt(swarm) {
  const rosterNote = (swarm.workers && swarm.workers.length)
    ? ` Existing bots on the roster: ${swarm.workers.map(w => `@${w.name} [${w.status}] (${w.role_id}: ${w.piece})`).join(', ')} — launch or retry waiting/failed bots with swarm_assign_worker (or adjust as needed).`
    : ' Split the goal into 2–4 non-colliding pieces and immediately spawn workers with swarm_add_worker(swarm_id="' + swarm.id + '", launch=true).'
  return (
    `You are the Swarm Coordinator for swarm \`${swarm.id}\`: "${swarm.goal.title}"` +
    (swarm.goal.line ? ` (${swarm.goal.line})` : '') +
    `.\n\nFollow these steps immediately:\n` +
    `1. Call \`swarm_list_models\` to inspect the user's configured role-to-model assignments.\n` +
    `2. ${rosterNote.trim()}\n` +
    `3. Call \`swarm_update_plan\` with clear outcome threads so the Swarm Overview reflects the plan.\n` +
    `4. Use \`swarm_wait\` / \`swarm_read_board\` to collect worker results, run a verifier if code changed, mark the swarm done with \`swarm_update_plan(status="done", done_summary="...")\`, and summarize everything clearly.`
  )
}

function setCoordLive(swarmId, patch) {
  const cur = $coordLive.get() || {}
  const prev = cur[swarmId] || {}
  $coordLive.set({ ...cur, [swarmId]: { ...prev, ...patch, updatedAt: Date.now() } })
}

async function launchKickoffInChat(swarm, settings) {
  const prompt = buildKickoffPrompt(swarm)
  const roles = (settings && settings.roles) || ($stateData.get()?.settings?.roles) || []
  const coordRole = roles.find(r => r.id === 'coordinator') || {}
  const provider = (coordRole.provider || swarm.coordinator?.provider || '').trim()
  const model = (coordRole.model || swarm.coordinator?.model || '').trim()
  const effort = (coordRole.reasoning_effort || '').trim()

  // Primary path: spin up a dedicated real Coordinator session via Hermes Gateway JSON-RPC
  // so launching works directly from the /swarm page (no mounted chat composer needed!).
  if (host && typeof host.request === 'function') {
    try {
      setCoordLive(swarm.id, { busy: true, statusText: 'Starting Coordinator session…' })
      const createParams = {
        title: `Swarm: ${String(swarm.goal?.title || swarm.title || swarm.id).slice(0, 64)}`,
        source: 'gui',
      }
      if (provider) createParams.provider = provider
      if (model) createParams.model = model
      if (effort) createParams.reasoning_effort = effort
      if (swarm.cwd) createParams.cwd = swarm.cwd

      let created
      try {
        created = await host.request('session.create', createParams)
      } catch (createErr) {
        if (createParams.provider || createParams.model) {
          const fallbackParams = { title: createParams.title, source: 'gui' }
          if (createParams.cwd) fallbackParams.cwd = createParams.cwd
          created = await host.request('session.create', fallbackParams)
        } else {
          throw createErr
        }
      }
      const runtimeId = created && created.session_id
      const storedId = (created && created.stored_session_id) || runtimeId
      if (!runtimeId) throw new Error('Gateway did not return a session_id')

      setCoordLive(swarm.id, {
        runtimeId,
        storedId,
        busy: true,
        statusText: `Coordinator (${formatModelBadge(provider, model)}) planning & spawning bots…`,
      })

      if (CTX) {
        CTX.rest(`/swarms/${encodeURIComponent(swarm.id)}`, {
          method: 'PATCH',
          body: { coordinator_session_id: storedId },
        }).catch(() => {})
      }

      await host.request('prompt.submit', {
        session_id: runtimeId,
        text: prompt,
      })

      haptic?.('tap')
      host.notify({
        kind: 'success',
        message: `Coordinator launched on ${formatModelBadge(provider, model)}! Watch bots appear live on the deck.`,
      })
      fetchState(swarm.id)
      return true
    } catch (err) {
      setCoordLive(swarm.id, { busy: false, statusText: `Launch error: ${err?.message || err}` })
      host.notifyError?.(err, 'Could not auto-launch Coordinator session')
    }
  }

  // Fallback: try mounted composer or clipboard
  try {
    if (host.composer && typeof host.composer.submit === 'function') {
      const sid = host.state?.focusedSessionId?.get?.() ?? null
      const sent = host.composer.submit(sid, prompt) || host.composer.submit(null, prompt)
      if (sent) {
        haptic?.('tap')
        host.notify({ kind: 'success', message: `Launched swarm "${swarm.goal.title}" in active Hermes chat!` })
        return true
      }
    }
  } catch (_) {}
  await CTX?.os?.writeClipboard?.(prompt)
  host.notify({ kind: 'info', message: 'Kickoff prompt copied to clipboard — paste into a Hermes chat to start.' })
  return false
}

// ── Reusable Provider + Model Picker ─────────────────────────────────────────

function ModelSelector({ catalog, provider, model, onChange, compact = false }) {
  const providers = useMemo(() => {
    const list = (catalog && catalog.providers) || []
    return list.filter(p => p.authenticated || p.is_current || p.slug === provider)
  }, [catalog, provider])

  const selectedProvider = useMemo(
    () => providers.find(p => p.slug === provider) || null,
    [providers, provider]
  )

  const modelsForProvider = useMemo(() => {
    if (!selectedProvider) return []
    const base = selectedProvider.models || []
    if (model && !base.some(m => m.id === model)) {
      return [{ id: model, label: `${model} (saved)`, featured: false }, ...base]
    }
    return base
  }, [selectedProvider, model])

  const onProviderChange = e => {
    const nextProv = e.target.value
    if (!nextProv) {
      onChange('', '')
      return
    }
    const found = providers.find(p => p.slug === nextProv)
    const firstModel = found && found.models && found.models.length > 0 ? found.models[0].id : ''
    onChange(nextProv, firstModel)
  }

  return h('div', {
    className: compact ? 'hs-row hs-wrap' : 'hs-row',
    style: { gap: '8px', alignItems: 'stretch', flexWrap: 'wrap' },
  },
    h('div', { style: { flex: '1 1 150px', minWidth: '140px' } },
      !compact && h('label', { className: 'hs-label' }, 'Provider'),
      h('select', {
        className: 'hs-select',
        value: provider || '',
        onChange: onProviderChange,
        'aria-label': 'Provider',
      },
        h('option', { value: '' }, 'Inherit active Hermes model'),
        ...providers.map(p =>
          h('option', { key: p.slug, value: p.slug },
            `${p.name}${p.is_current ? ' (active)' : ''}${p.models.length ? ` · ${p.models.length}` : ''}`
          )
        )
      )
    ),
    h('div', { style: { flex: '1.5 1 200px', minWidth: '170px' } },
      !compact && h('label', { className: 'hs-label' }, 'Model'),
      !provider
        ? h('input', {
            className: 'hs-input hs-muted',
            value: catalog && catalog.current_model ? `Auto (${catalog.current_model})` : 'Inherits active chat model',
            disabled: true,
          })
        : modelsForProvider.length > 0
          ? h('select', {
              className: 'hs-select',
              value: model || '',
              onChange: e => onChange(provider, e.target.value),
              'aria-label': 'Model',
            },
              h('option', { value: '' }, 'Provider default'),
              ...modelsForProvider.map(m =>
                h('option', { key: m.id, value: m.id }, `${m.featured ? '★ ' : ''}${m.label}`)
              )
            )
          : h('input', {
              className: 'hs-input',
              placeholder: 'Enter model id (e.g. claude-sonnet-4)',
              value: model || '',
              onChange: e => onChange(provider, e.target.value),
            })
    )
  )
}

// ── Settings Page: Models & Roles ("Who handles what") ───────────────────────

function SettingsRolesPage() {
  const stateData = useValue($stateData)
  const liveCatalog = useValue($liveModels)
  const modelsLoading = useValue($modelsLoading)

  const [draft, setDraft] = useState(null)
  const [saving, setSaving] = useState(false)
  const [addingRole, setAddingRole] = useState(false)
  const [newRoleLabel, setNewRoleLabel] = useState('')
  const [newRoleDesc, setNewRoleDesc] = useState('')
  const [newRoleHue, setNewRoleHue] = useState(285)
  const [newRoleProvider, setNewRoleProvider] = useState('')
  const [newRoleModel, setNewRoleModel] = useState('')
  const [newRoleInstr, setNewRoleInstr] = useState('')

  useEffect(() => {
    fetchState()
    fetchLiveModels()
  }, [])

  useEffect(() => {
    if (stateData && stateData.settings && !draft) {
      setDraft(JSON.parse(JSON.stringify(stateData.settings)))
    }
  }, [stateData, draft])

  const catalog = liveCatalog || (stateData && normalizeModelCatalog(stateData.models)) || { providers: [] }
  const targets = (stateData && stateData.targets) || { profiles: [], external_adapters: [] }
  const roles = (draft && draft.roles) || []
  const presets = (draft && draft.toolset_presets) || {}
  const accessories = (draft && draft.accessories) || {}

  const updateRole = (idx, patch) => {
    setDraft(prev => {
      if (!prev) return prev
      const nextRoles = prev.roles.map((r, i) => (i === idx ? { ...r, ...patch } : r))
      return { ...prev, roles: nextRoles }
    })
  }

  const removeRole = idx => {
    setDraft(prev => {
      if (!prev) return prev
      return { ...prev, roles: prev.roles.filter((_, i) => i !== idx) }
    })
  }

  const addCustomRole = () => {
    const label = newRoleLabel.trim()
    if (!label) return
    const id = label.toLowerCase().replace(/[^a-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 32) || 'custom'
    setDraft(prev => {
      if (!prev) return prev
      if (prev.roles.some(r => r.id === id)) {
        host.notify({ kind: 'warning', message: `Role "${id}" already exists.` })
        return prev
      }
      return {
        ...prev,
        roles: [
          ...prev.roles,
          {
            id,
            label,
            icon: 'hubot',
            hue: Number(newRoleHue) || 285,
            accessory: 'wrench',
            builtin: false,
            description: newRoleDesc.trim() || `Custom specialist role: ${label}`,
            target_type: 'model',
            target_profile: '',
            external_adapter: '',
            external_command: '',
            provider: newRoleProvider,
            model: newRoleModel,
            reasoning_effort: '',
            toolset_preset: 'inherit',
            instructions: newRoleInstr.trim() || `Handle assigned ${label} work and post @coordinator [done] when finished.`,
          },
        ],
      }
    })
    setNewRoleLabel('')
    setNewRoleDesc('')
    setNewRoleProvider('')
    setNewRoleModel('')
    setNewRoleInstr('')
    setAddingRole(false)
  }

  const save = async () => {
    if (!CTX || !draft) return
    setSaving(true)
    try {
      const res = await CTX.rest('/settings', {
        method: 'PUT',
        body: { roles: draft.roles, defaults: draft.defaults },
      })
      if (res && res.settings) setDraft(res.settings)
      await fetchState()
      haptic?.('tap')
      host.notify({ kind: 'success', message: 'Swarm role & model settings saved.' })
    } catch (err) {
      host.notifyError?.(err, 'Could not save Swarm settings')
    } finally {
      setSaving(false)
    }
  }

  const authedCount = (catalog.providers || []).filter(p => p.authenticated || p.is_current).length
  const totalModels = (catalog.providers || []).reduce((acc, p) => acc + (p.models ? p.models.length : 0), 0)

  return h('div', { className: 'hs-root', style: { height: 'auto', overflow: 'visible' } },
    h('div', { className: 'hs-col', style: { gap: '14px', padding: '4px 0 24px' } },
      h('div', { className: 'hs-card hs-between hs-wrap' },
        h('div', { className: 'hs-row' },
          h(NousGirlSprite, { size: 42, role: 'coordinator', status: 'working', roles, seed: 'settings-hdr' }),
          h('div', { className: 'hs-col', style: { gap: '2px' } },
            h('div', { style: { fontWeight: 600, fontSize: '14px' } }, 'Who Handles What — Role & Model Routing'),
            h('div', { className: 'hs-muted', style: { fontSize: '12px' } },
              `Connected: ${authedCount} provider(s) · ${totalModels} available model(s)` +
              (catalog.current_model ? ` · Active default: ${catalog.current_provider}/${catalog.current_model}` : '')
            ),
            h('div', { className: 'hs-muted', style: { fontSize: '11px' } },
              'Tip: Also works with native delegate_task via `/delegation swarm-roles`.'
            )
          )
        ),
        h('div', { className: 'hs-row' },
          h('button', {
            type: 'button',
            className: 'hs-btn',
            disabled: modelsLoading,
            onClick: () => fetchLiveModels({ refresh: true }),
          }, iconEl('refresh', 13), modelsLoading ? 'Refreshing…' : 'Refresh Models'),
          h('button', {
            type: 'button',
            className: 'hs-btn hs-btn-primary',
            disabled: saving || !draft,
            onClick: save,
          }, iconEl('check', 13), saving ? 'Saving…' : 'Save Settings')
        )
      ),

      !draft
        ? h('div', { className: 'hs-card hs-muted' }, 'Loading Swarm settings from backend… (Make sure hermes-swarm agent half is enabled.)')
        : h('div', { className: 'hs-col', style: { gap: '10px' } },
            ...roles.map((role, idx) =>
              h('div', { key: role.id, className: 'hs-card hs-col', style: { gap: '10px' } },
                h('div', { className: 'hs-between hs-wrap' },
                  h('div', { className: 'hs-row' },
                    h(NousGirlSprite, {
                      size: 46,
                      role: role.id,
                      status: 'waiting',
                      roles,
                      seed: role.id,
                      accessory: role.accessory,
                      targetType: role.target_type || 'model',
                    }),
                    h('div', null,
                      h('div', { style: { fontWeight: 600 } }, role.label, ' ', h('span', { className: 'hs-mono hs-muted', style: { fontSize: '11px' } }, `(${role.id})`)),
                      h('div', { className: 'hs-muted', style: { fontSize: '11.5px' } }, role.description)
                    )
                  ),
                  h('div', { className: 'hs-row' },
                    h('span', { className: 'hs-pill hs-mono hs-pill-role', style: { '--hs-hue': hueForRole(role.id, roles) } },
                      formatTargetBadge(role)
                    ),
                    !role.builtin && h('button', {
                      type: 'button',
                      className: 'hs-btn hs-btn-danger',
                      onClick: () => removeRole(idx),
                    }, iconEl('trash', 12), 'Remove')
                  )
                ),

                // 3-way Execution Backend Selector (Model | Hermes Profile | External CLI)
                role.id !== 'coordinator' && h('div', { className: 'hs-row hs-wrap', style: { gap: '8px' } },
                  h('span', { className: 'hs-label', style: { marginBottom: 0 } }, 'Runs on:'),
                  h('div', { className: 'hs-seg' },
                    ...[['model', 'Hermes Model'], ['profile', 'Hermes Profile'], ['external', 'External CLI']].map(([k, lbl]) =>
                      h('button', {
                        key: k,
                        type: 'button',
                        'data-active': (role.target_type || 'model') === k ? '1' : '0',
                        onClick: () => updateRole(idx, {
                          target_type: k,
                          ...(k === 'external' && !role.external_adapter ? { external_adapter: 'claude' } : {}),
                        }),
                      }, lbl)
                    )
                  )
                ),

                (role.target_type || 'model') === 'model' && h(ModelSelector, {
                  catalog,
                  provider: role.provider || '',
                  model: role.model || '',
                  onChange: (prov, mod) => updateRole(idx, { provider: prov, model: mod }),
                }),

                role.target_type === 'profile' && h('div', { className: 'hs-row hs-wrap', style: { gap: '8px' } },
                  h('div', { style: { flex: '1.3 1 200px' } },
                    h('label', { className: 'hs-label' }, 'Named Hermes Profile (~/.hermes/profiles/)'),
                    (targets.profiles && targets.profiles.length > 0)
                      ? h('select', {
                          className: 'hs-select',
                          value: role.target_profile || '',
                          onChange: e => updateRole(idx, { target_profile: e.target.value }),
                        },
                          h('option', { value: '' }, 'Select a Hermes profile…'),
                          ...targets.profiles.map(p =>
                            h('option', { key: p.name, value: p.name },
                              `${p.name}${p.model ? ` (${p.model})` : ''}${p.has_soul ? ' · SOUL' : ''}`
                            )
                          )
                        )
                      : h('input', {
                          className: 'hs-input',
                          placeholder: 'Enter profile name (e.g. coder, qa, security)',
                          value: role.target_profile || '',
                          onChange: e => updateRole(idx, { target_profile: e.target.value }),
                        })
                  ),
                  h('div', { style: { flex: '1 1 200px' } },
                    h('label', { className: 'hs-label' }, 'Profile Behavior'),
                    h('div', { className: 'hs-muted', style: { fontSize: '11.5px', paddingTop: '4px' } },
                      'Runs with that profile’s own SOUL.md, skills, credentials, and model.'
                    )
                  )
                ),

                role.target_type === 'external' && h('div', { className: 'hs-col', style: { gap: '8px' } },
                  h('div', { className: 'hs-row hs-wrap', style: { gap: '8px' } },
                    h('div', { style: { flex: '1 1 200px' } },
                      h('label', { className: 'hs-label' }, 'External CLI / Agent Adapter'),
                      h('select', {
                        className: 'hs-select',
                        value: role.external_adapter || 'claude',
                        onChange: e => updateRole(idx, { external_adapter: e.target.value }),
                      },
                        ...(targets.external_adapters || []).map(a =>
                          h('option', { key: a.id, value: a.id },
                            `${a.label}${a.binary ? (a.available ? ' ✓ installed' : ' (not on PATH)') : ''}`
                          )
                        )
                      )
                    ),
                    (role.external_adapter === 'custom') && h('div', { style: { flex: '2 1 260px' } },
                      h('label', { className: 'hs-label' }, 'Custom Command Template (use {prompt})'),
                      h('input', {
                        className: 'hs-input hs-mono',
                        placeholder: 'e.g. grok -p {prompt}',
                        value: role.external_command || '',
                        onChange: e => updateRole(idx, { external_command: e.target.value }),
                      })
                    )
                  )
                ),

                h('div', { className: 'hs-row hs-wrap', style: { gap: '10px' } },
                  h('div', { style: { flex: '1 1 130px' } },
                    h('label', { className: 'hs-label' }, 'Reasoning Effort'),
                    h('select', {
                      className: 'hs-select',
                      value: role.reasoning_effort || '',
                      onChange: e => updateRole(idx, { reasoning_effort: e.target.value }),
                    },
                      h('option', { value: '' }, 'Provider default'),
                      h('option', { value: 'low' }, 'Low (fast)'),
                      h('option', { value: 'medium' }, 'Medium'),
                      h('option', { value: 'high' }, 'High (deep reasoning)'),
                      h('option', { value: 'xhigh' }, 'Extra high')
                    )
                  ),
                  h('div', { style: { flex: '1.2 1 150px' } },
                    h('label', { className: 'hs-label' }, 'Toolset Scope'),
                    h('select', {
                      className: 'hs-select',
                      value: role.toolset_preset || 'inherit',
                      onChange: e => updateRole(idx, { toolset_preset: e.target.value }),
                    },
                      ...Object.entries(presets).map(([k, v]) =>
                        h('option', { key: k, value: k }, `${v.label}`)
                      )
                    )
                  ),
                  h('div', { style: { flex: '1.1 1 140px' } },
                    h('label', { className: 'hs-label' }, 'Pixel Accessory'),
                    h('select', {
                      className: 'hs-select',
                      value: role.accessory || accessoryForRole(role.id, roles, role.target_type),
                      onChange: e => updateRole(idx, { accessory: e.target.value }),
                    },
                      ...Object.entries(accessories).map(([k, lbl]) =>
                        h('option', { key: k, value: k }, lbl)
                      )
                    )
                  ),
                  h('div', { style: { flex: '0.9 1 120px' } },
                    h('label', { className: 'hs-label' }, `Headphone Hue (${role.hue ?? hueForRole(role.id, roles)}°)`),
                    h('input', {
                      type: 'range',
                      min: 0,
                      max: 359,
                      value: role.hue ?? hueForRole(role.id, roles),
                      onChange: e => updateRole(idx, { hue: Number(e.target.value) }),
                      style: { width: '100%' },
                    })
                  )
                ),
                h('div', null,
                  h('label', { className: 'hs-label' }, 'Role Instructions'),
                  h('textarea', {
                    className: 'hs-textarea',
                    rows: 2,
                    value: role.instructions || '',
                    onChange: e => updateRole(idx, { instructions: e.target.value }),
                  })
                )
              )
            ),

            addingRole
              ? h('div', { className: 'hs-card hs-col', style: { gap: '10px' } },
                  h('div', { className: 'hs-row' },
                    h(NousGirlSprite, { size: 38, role: 'custom-preview', status: 'working', roles: [{ id: 'custom-preview', hue: Number(newRoleHue) }], seed: 'new-role' }),
                    h('div', { style: { fontWeight: 600 } }, 'Add Custom Swarm Role')
                  ),
                  h('div', { className: 'hs-row hs-wrap' },
                    h('div', { style: { flex: '1 1 180px' } },
                      h('label', { className: 'hs-label' }, 'Role Name'),
                      h('input', {
                        className: 'hs-input',
                        placeholder: 'e.g. Frontend Specialist, Security Auditor',
                        value: newRoleLabel,
                        onChange: e => setNewRoleLabel(e.target.value),
                      })
                    ),
                    h('div', { style: { flex: '2 1 240px' } },
                      h('label', { className: 'hs-label' }, 'Short Description'),
                      h('input', {
                        className: 'hs-input',
                        placeholder: 'What pieces does this role handle?',
                        value: newRoleDesc,
                        onChange: e => setNewRoleDesc(e.target.value),
                      })
                    ),
                    h('div', { style: { flex: '0.8 1 110px' } },
                      h('label', { className: 'hs-label' }, 'Sprite Hue'),
                      h('input', {
                        type: 'range',
                        min: 0,
                        max: 359,
                        value: newRoleHue,
                        onChange: e => setNewRoleHue(Number(e.target.value)),
                        style: { width: '100%' },
                      })
                    )
                  ),
                  h(ModelSelector, {
                    catalog,
                    provider: newRoleProvider,
                    model: newRoleModel,
                    onChange: (p, m) => { setNewRoleProvider(p); setNewRoleModel(m) },
                  }),
                  h('div', null,
                    h('label', { className: 'hs-label' }, 'Default Instructions'),
                    h('textarea', {
                      className: 'hs-textarea',
                      placeholder: 'Instructions injected into workers assigned this role…',
                      value: newRoleInstr,
                      onChange: e => setNewRoleInstr(e.target.value),
                    })
                  ),
                  h('div', { className: 'hs-row' },
                    h('button', { type: 'button', className: 'hs-btn hs-btn-primary', onClick: addCustomRole }, 'Add Role'),
                    h('button', { type: 'button', className: 'hs-btn', onClick: () => setAddingRole(false) }, 'Cancel')
                  )
                )
              : h('div', { className: 'hs-between' },
                  h('button', {
                    type: 'button',
                    className: 'hs-btn',
                    onClick: () => setAddingRole(true),
                  }, iconEl('add', 13), 'Add Custom Role'),
                  h('button', {
                    type: 'button',
                    className: 'hs-btn hs-btn-primary',
                    disabled: saving,
                    onClick: save,
                  }, iconEl('check', 13), saving ? 'Saving…' : 'Save Settings')
                )
          )
    )
  )
}

// ── Settings Sub-page: Swarm Defaults ────────────────────────────────────────

function SettingsDefaultsPage() {
  const stateData = useValue($stateData)
  const [draft, setDraft] = useState(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => { fetchState() }, [])
  useEffect(() => {
    if (stateData && stateData.settings && !draft) {
      setDraft(JSON.parse(JSON.stringify(stateData.settings)))
    }
  }, [stateData, draft])

  const defaults = (draft && draft.defaults) || {}
  const patchDef = patch => setDraft(prev => prev ? { ...prev, defaults: { ...prev.defaults, ...patch } } : prev)

  const save = async () => {
    if (!CTX || !draft) return
    setSaving(true)
    try {
      const res = await CTX.rest('/settings', { method: 'PUT', body: { roles: draft.roles, defaults: draft.defaults } })
      if (res && res.settings) setDraft(res.settings)
      await fetchState()
      host.notify({ kind: 'success', message: 'Swarm defaults saved.' })
    } catch (err) {
      host.notifyError?.(err, 'Failed to save defaults')
    } finally {
      setSaving(false)
    }
  }

  return h('div', { className: 'hs-root', style: { height: 'auto', overflow: 'visible' } },
    h('div', { className: 'hs-card hs-col', style: { gap: '12px' } },
      h('div', { className: 'hs-between' },
        h('div', { style: { fontWeight: 600, fontSize: '14px' } }, 'Swarm Execution Defaults'),
        h('button', {
          type: 'button',
          className: 'hs-btn hs-btn-primary',
          disabled: saving || !draft,
          onClick: save,
        }, saving ? 'Saving…' : 'Save Defaults')
      ),
      h('div', { className: 'hs-row hs-wrap', style: { gap: '12px' } },
        h('div', { style: { flex: '1 1 180px' } },
          h('label', { className: 'hs-label' }, 'Max Concurrent Working Bots (1–16)'),
          h('input', {
            type: 'number',
            min: 1,
            max: 16,
            className: 'hs-input',
            value: defaults.max_concurrent_workers ?? 4,
            onChange: e => patchDef({ max_concurrent_workers: Number(e.target.value) || 4 }),
          })
        ),
        h('div', { style: { flex: '1 1 180px' } },
          h('label', { className: 'hs-label' }, 'Default Board Channel'),
          h('input', {
            className: 'hs-input',
            value: defaults.default_channel || 'main',
            onChange: e => patchDef({ default_channel: e.target.value }),
          })
        ),
        h('div', { style: { flex: '1 1 180px' } },
          h('label', { className: 'hs-label' }, 'Stall Alert Threshold (minutes)'),
          h('input', {
            type: 'number',
            min: 1,
            max: 120,
            className: 'hs-input',
            value: defaults.stall_alert_minutes ?? 5,
            onChange: e => patchDef({ stall_alert_minutes: Number(e.target.value) || 5 }),
          })
        )
      ),
      h('label', { className: 'hs-row', style: { cursor: 'pointer' } },
        h('input', {
          type: 'checkbox',
          checked: Boolean(defaults.auto_add_verifier),
          onChange: e => patchDef({ auto_add_verifier: e.target.checked }),
        }),
        h('span', null, 'Recommend adding a dedicated Verifier bot on code swarms')
      ),
      h('label', { className: 'hs-row', style: { cursor: 'pointer' } },
        h('input', {
          type: 'checkbox',
          checked: Boolean(defaults.auto_post_worker_summary ?? true),
          onChange: e => patchDef({ auto_post_worker_summary: e.target.checked }),
        }),
        h('span', null, 'Auto-post worker final summary to the shared board if worker exits without posting [done]')
      )
    )
  )
}

// ── New Swarm Composer with Blueprint Templates & One-Click Launch ───────────

function NewSwarmForm({ settings, onCreated, onCancel }) {
  const [title, setTitle] = useState('')
  const [goalLine, setGoalLine] = useState('')
  const [templateId, setTemplateId] = useState('')
  const [busy, setBusy] = useState(false)

  const roles = (settings && settings.roles) || []
  const templates = (settings && settings.templates) || []
  const selectedTpl = templates.find(t => t.id === templateId) || null

  const create = async ({ launchChat }) => {
    if (!title.trim() || !CTX) return
    setBusy(true)
    try {
      const res = await CTX.rest('/swarms', {
        method: 'POST',
        body: { title: title.trim(), goal_line: goalLine.trim(), template_id: templateId },
      })
      if (res && res.swarm) {
        $selectedSwarmId.set(res.swarm.id)
        await fetchState(res.swarm.id)
        if (launchChat) {
          await launchKickoffInChat(res.swarm, settings)
        } else {
          host.notify({ kind: 'success', message: `Swarm "${res.swarm.title}" created.` })
        }
        onCreated && onCreated(res.swarm)
      }
    } catch (err) {
      host.notifyError?.(err, 'Could not create swarm')
    } finally {
      setBusy(false)
    }
  }

  return h('div', { className: 'hs-card hs-col', style: { gap: '12px', marginBottom: '12px' } },
    h('div', { className: 'hs-between' },
      h('div', { className: 'hs-row' },
        h(NousGirlSprite, { size: 30, role: 'coordinator', status: 'working', roles, seed: 'new-swarm' }),
        h('strong', null, 'Launch a New Swarm')
      ),
      h('button', { type: 'button', className: 'hs-btn', onClick: onCancel }, 'Close')
    ),
    h('div', { className: 'hs-row hs-wrap' },
      h('div', { style: { flex: '1.3 1 240px' } },
        h('label', { className: 'hs-label' }, 'Goal Title'),
        h('input', {
          className: 'hs-input',
          placeholder: 'e.g. Refactor auth middleware and add integration tests',
          value: title,
          onChange: e => setTitle(e.target.value),
          autoFocus: true,
        })
      ),
      h('div', { style: { flex: '1 1 220px' } },
        h('label', { className: 'hs-label' }, 'Target Outcome (optional)'),
        h('input', {
          className: 'hs-input',
          placeholder: 'Short one-line definition of done…',
          value: goalLine,
          onChange: e => setGoalLine(e.target.value),
        })
      )
    ),

    // Swarm Blueprint Picker
    h('div', { className: 'hs-col', style: { gap: '6px' } },
      h('label', { className: 'hs-label' }, 'Team Blueprint (optional)'),
      h('div', { className: 'hs-row hs-wrap', style: { gap: '6px' } },
        h('button', {
          type: 'button',
          className: templateId === '' ? 'hs-btn hs-btn-primary' : 'hs-btn',
          onClick: () => setTemplateId(''),
        }, 'Custom (Coordinator decides)'),
        ...templates.map(tpl =>
          h('button', {
            key: tpl.id,
            type: 'button',
            className: templateId === tpl.id ? 'hs-btn hs-btn-primary' : 'hs-btn',
            onClick: () => setTemplateId(tpl.id),
          }, `${tpl.label} (${tpl.workers.length})`)
        )
      ),
      selectedTpl && h('div', { className: 'hs-card hs-col', style: { gap: '8px', padding: '10px 12px' } },
        h('div', { className: 'hs-sub', style: { fontSize: '12px' } }, selectedTpl.summary),
        h('div', { className: 'hs-row hs-wrap', style: { gap: '8px' } },
          ...selectedTpl.workers.map(w => {
            const roleCfg = roles.find(r => r.id === w.role)
            return h('div', { key: w.name, className: 'hs-pill', style: { padding: '4px 9px' } },
              h(NousGirlSprite, { size: 22, role: w.role, status: 'waiting', roles, seed: w.name, animate: false }),
              h('strong', null, `@${w.name}`),
              h('span', { className: 'hs-muted' }, `· ${w.role}`),
              h('span', { className: 'hs-mono hs-muted' }, `(${formatTargetBadge(roleCfg)})`)
            )
          })
        )
      )
    ),

    h('div', { className: 'hs-row hs-wrap' },
      h('button', {
        type: 'button',
        className: 'hs-btn hs-btn-primary',
        disabled: busy || !title.trim(),
        onClick: () => create({ launchChat: true }),
      }, iconEl('rocket', 13), busy ? 'Launching…' : 'Create & Launch in Chat'),
      h('button', {
        type: 'button',
        className: 'hs-btn',
        disabled: busy || !title.trim(),
        onClick: () => create({ launchChat: false }),
      }, iconEl('add', 13), 'Create Only'),
      h('button', { type: 'button', className: 'hs-btn', onClick: () => openSwarmSettings() },
        iconEl('settings-gear', 13), 'Edit Models & Roles'
      )
    )
  )
}

// ── Live Pixel Swarm Stage (Visual Crew Floorplan) ───────────────────────────

// ── Spatial Handoff Graph & Event Replay (#3) ────────────────────────────────

function buildHandoffEdges(messages, workerNames) {
  const validNodes = new Set(['coordinator', ...workerNames])
  const edgeMap = new Map()
  for (const m of messages) {
    const src = validNodes.has(m.author) ? m.author : 'coordinator'
    const targets = []
    for (const raw of (m.mentions || [])) {
      if (raw === 'all') {
        for (const w of workerNames) {
          if (w !== src) targets.push(w)
        }
      } else if (validNodes.has(raw) && raw !== src) {
        targets.push(raw)
      }
    }
    if (targets.length === 0 && src !== 'coordinator') {
      targets.push('coordinator')
    }
    for (const dst of targets) {
      const key = `${src}->${dst}`
      const cur = edgeMap.get(key) || { src, dst, count: 0, lastSeq: 0, lastBody: '', isDone: false }
      cur.count += 1
      cur.lastSeq = m.seq
      cur.lastBody = m.body
      cur.isDone = Boolean(m.is_done)
      edgeMap.set(key, cur)
    }
  }
  return Array.from(edgeMap.values())
}

function HandoffGraphView({ swarm, roles, replaySeq, onSelectBot, onJumpSeq }) {
  const workers = swarm.workers || []
  const allMsgs = swarm.messages || []
  const visibleMsgs = useMemo(
    () => (replaySeq != null ? allMsgs.filter(m => m.seq <= replaySeq) : allMsgs),
    [allMsgs, replaySeq]
  )
  const latestMsg = visibleMsgs.length > 0 ? visibleMsgs[visibleMsgs.length - 1] : null
  const workerNames = useMemo(() => workers.map(w => w.name), [workers])
  const edges = useMemo(() => buildHandoffEdges(visibleMsgs, workerNames), [visibleMsgs, workerNames])

  // Compute node coordinates in a responsive 760 x H SVG coordinate system
  const W = 760
  const count = workers.length
  const rows = count <= 4 ? 1 : 2
  const H = rows === 1 ? 300 : 410

  const coords = useMemo(() => {
    const map = { coordinator: { x: W / 2, y: 66, role: 'coordinator', status: swarm.status === 'done' ? 'done' : 'working', targetType: 'model', label: 'coordinator', sub: formatModelBadge(swarm.coordinator?.provider, swarm.coordinator?.model) } }
    if (count === 0) return map
    const firstRow = rows === 1 ? workers : workers.slice(0, Math.ceil(count / 2))
    const secondRow = rows === 1 ? [] : workers.slice(Math.ceil(count / 2))

    const placeRow = (list, yPos) => {
      const pad = 92
      const span = Math.max(1, W - pad * 2)
      list.forEach((w, i) => {
        const x = list.length === 1 ? W / 2 : pad + (span * i) / (list.length - 1)
        let st = w.status
        if (replaySeq != null) {
          const wMsgs = visibleMsgs.filter(m => m.author === w.name)
          const wasBriefed = visibleMsgs.some(m => (m.mentions || []).includes(w.name))
          if (wMsgs.some(m => m.is_done)) st = 'done'
          else if (wasBriefed || wMsgs.length > 0) st = 'working'
          else st = 'waiting'
        }
        map[w.name] = {
          x,
          y: yPos,
          role: w.role_id,
          status: st,
          targetType: w.target_type || 'model',
          label: `@${w.name}`,
          sub: formatTargetBadge(w),
          worker: w,
        }
      })
    }
    placeRow(firstRow, rows === 1 ? 220 : 196)
    if (secondRow.length > 0) placeRow(secondRow, 336)
    return map
  }, [workers, count, rows, swarm, replaySeq, visibleMsgs])

  const activeEdgeKeys = useMemo(() => {
    if (!latestMsg) return new Set()
    const keys = new Set()
    const src = coords[latestMsg.author] ? latestMsg.author : 'coordinator'
    for (const t of (latestMsg.mentions || [])) {
      if (t === 'all') {
        for (const w of workerNames) if (w !== src) keys.add(`${src}->${w}`)
      } else if (coords[t] && t !== src) {
        keys.add(`${src}->${t}`)
      }
    }
    if (keys.size === 0 && src !== 'coordinator') keys.add(`${src}->coordinator`)
    return keys
  }, [latestMsg, coords, workerNames])

  return h('div', { className: 'hs-graph-wrap', style: { height: `${H}px` } },
    h('svg', { className: 'hs-graph-svg', viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'xMidYMid meet' },
      h('defs', null,
        h('marker', {
          id: 'hs-arrow',
          viewBox: '0 0 10 10',
          refX: 8,
          refY: 5,
          markerWidth: 6,
          markerHeight: 6,
          orient: 'auto-start-reverse',
        },
          h('path', { d: 'M 0 1 L 10 5 L 0 9 z', fill: 'var(--ui-accent, currentColor)', opacity: 0.85 })
        )
      ),

      // Curved handoff paths + animated pixel data packets
      ...edges.map((edge, idx) => {
        const a = coords[edge.src]
        const b = coords[edge.dst]
        if (!a || !b) return null
        const dx = b.x - a.x
        const dy = b.y - a.y
        const dist = Math.hypot(dx, dy) || 1
        const r = 34
        const sx = a.x + (dx / dist) * r
        const sy = a.y + (dy / dist) * r
        const ex = b.x - (dx / dist) * (r + 4)
        const ey = b.y - (dy / dist) * (r + 4)
        const curve = (idx % 2 === 0 ? 1 : -1) * Math.min(34, dist * 0.14)
        const mx = (sx + ex) / 2 - (dy / dist) * curve
        const my = (sy + ey) / 2 + (dx / dist) * curve
        const pathD = `M ${sx.toFixed(1)} ${sy.toFixed(1)} Q ${mx.toFixed(1)} ${my.toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)}`
        const key = `${edge.src}->${edge.dst}`
        const isActive = activeEdgeKeys.has(key)
        const strokeCol = edge.isDone
          ? 'var(--ui-success, hsl(142 70% 48%))'
          : isActive
            ? 'var(--ui-accent, hsl(217 85% 60%))'
            : 'color-mix(in srgb, var(--ui-text, currentColor) 28%, transparent)'

        return h('g', {
          key,
          style: { cursor: 'pointer' },
          onClick: () => onJumpSeq && onJumpSeq(edge.lastSeq),
        },
          h('path', {
            d: pathD,
            fill: 'none',
            stroke: strokeCol,
            strokeWidth: isActive ? 2.4 : 1.5,
            className: isActive ? 'hs-edge-active' : undefined,
            markerEnd: 'url(#hs-arrow)',
          }),
          isActive && h('rect', {
            x: -3.5,
            y: -3.5,
            width: 7,
            height: 7,
            rx: 1,
            fill: edge.isDone ? 'var(--ui-success, hsl(142 80% 55%))' : 'var(--ui-accent, hsl(217 90% 65%))',
          },
            h('animateMotion', {
              dur: '1.35s',
              repeatCount: 'indefinite',
              path: pathD,
            })
          ),
          h('g', { transform: `translate(${mx.toFixed(1)}, ${my.toFixed(1)})` },
            h('rect', {
              x: -17,
              y: -9,
              width: 34,
              height: 18,
              rx: 9,
              fill: 'var(--ui-bg, Canvas)',
              stroke: strokeCol,
              strokeWidth: 1,
            }),
            h('text', {
              x: 0,
              y: 3.5,
              textAnchor: 'middle',
              fontSize: 9.5,
              fontFamily: 'var(--dt-font-mono, monospace)',
              fill: 'var(--ui-text, currentColor)',
            }, `#${edge.lastSeq}${edge.count > 1 ? `·${edge.count}` : ''}`)
          )
        )
      }),

      // Spatial Bot Nodes (foreignObject hosts our crisp animated NousGirlSprite!)
      ...Object.entries(coords).map(([key, node]) => {
        const hue = hueForRole(node.role, roles)
        const isSender = latestMsg && latestMsg.author === key
        return h('foreignObject', {
          key,
          x: node.x - 68,
          y: node.y - 40,
          width: 136,
          height: 92,
        },
          h('div', {
            style: {
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              gap: '2px',
              cursor: key === 'coordinator' ? 'default' : 'pointer',
              padding: '4px 6px',
              borderRadius: '9px',
              border: isSender
                ? `1.5px solid hsl(${hue} 85% 58%)`
                : '1px solid var(--ui-border, color-mix(in srgb, currentColor 14%, transparent))',
              background: 'color-mix(in srgb, var(--ui-bg, Canvas) 90%, var(--ui-surface, transparent))',
              textAlign: 'center',
            },
            onClick: () => key !== 'coordinator' && onSelectBot && onSelectBot(key),
          },
            h(NousGirlSprite, {
              size: 40,
              role: node.role,
              status: node.status,
              roles,
              seed: `graph-${key}`,
              targetType: node.targetType,
            }),
            h('div', { style: { fontWeight: 600, fontSize: '11px', lineHeight: 1.15, maxWidth: '124px' }, className: 'hs-truncate' }, node.label),
            h('div', { style: { fontSize: '9.5px', lineHeight: 1.1, maxWidth: '124px' }, className: 'hs-mono hs-muted hs-truncate' }, node.sub)
          )
        )
      })
    )
  )
}

function PixelSwarmStage({ swarm, roles, settings, onSelectBot, onJumpSeq }) {
  const workers = swarm.workers || []
  const messages = swarm.messages || []
  const [stageMode, setStageMode] = useState('deck') // 'deck' | 'graph' | 'replay'
  const [replayIdx, setReplayIdx] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speedMs, setSpeedMs] = useState(1100)

  const coordLiveMap = useValue($coordLive)
  const busyBySession = useValue((host && host.state && host.state.busyBySession) || $emptyObj) || {}
  const live = (coordLiveMap && coordLiveMap[swarm.id]) || null
  const coordSessionId = (live && live.storedId) || (swarm.coordinator && swarm.coordinator.session_id) || ''
  const coordBusy = Boolean(
    (live && live.busy) ||
    (live && live.runtimeId && busyBySession[live.runtimeId]) ||
    (coordSessionId && busyBySession[coordSessionId])
  )

  useEffect(() => {
    if (stageMode !== 'replay') {
      setPlaying(false)
      return
    }
    if (messages.length > 0 && replayIdx >= messages.length) {
      setReplayIdx(messages.length - 1)
    }
  }, [stageMode, messages.length, replayIdx])

  useEffect(() => {
    if (!playing || stageMode !== 'replay' || messages.length === 0) return
    const timer = setInterval(() => {
      setReplayIdx(prev => {
        if (prev + 1 >= messages.length) {
          setPlaying(false)
          return prev
        }
        return prev + 1
      })
    }, speedMs)
    return () => clearInterval(timer)
  }, [playing, stageMode, speedMs, messages.length])

  const replayMsg = stageMode === 'replay' && messages.length > 0 ? messages[Math.min(replayIdx, messages.length - 1)] : null
  const replaySeq = replayMsg ? replayMsg.seq : null

  const latestByBot = useMemo(() => {
    const map = {}
    for (const m of messages) {
      if (replaySeq != null && m.seq > replaySeq) break
      map[m.author] = m
    }
    return map
  }, [messages, replaySeq])

  const coordStatus =
    swarm.status === 'done'
      ? 'done'
      : (coordBusy || swarm.worker_counts?.working)
        ? 'working'
        : 'waiting'

  const openCoordChat = () => {
    if (coordSessionId && host && typeof host.openSession === 'function') {
      host.openSession(coordSessionId)
    }
  }

  return h('div', { className: 'hs-stage hs-col', style: { gap: '12px' } },
    h('div', { className: 'hs-between hs-wrap' },
      h('div', { className: 'hs-row' },
        h(NousGirlSprite, {
          size: 44,
          role: 'coordinator',
          status: coordStatus,
          roles,
          seed: `coord-${swarm.id}`,
        }),
        h('div', { className: 'hs-col', style: { gap: '2px' } },
          h('div', { className: 'hs-row hs-wrap', style: { gap: '6px' } },
            h('strong', { style: { fontSize: '13px' } }, 'Coordinator Deck'),
            h('span', { className: 'hs-pill hs-mono hs-pill-role', style: { '--hs-hue': hueForRole('coordinator', roles) } },
              formatModelBadge(swarm.coordinator?.provider, swarm.coordinator?.model)
            ),
            coordBusy && h('span', { className: 'hs-pill hs-pill-working' },
              h('span', { className: 'hs-dot hs-dot-working' }),
              'active'
            )
          ),
          h('div', { className: 'hs-muted', style: { fontSize: '11.5px' } },
            (live && live.statusText)
              ? live.statusText
              : workers.length
                ? `${workers.length} specialist sprite(s) on deck — switch between Deck, Handoff Graph, or Event Replay`
                : 'No coordinator session running yet — click Launch Coordinator to spin up workers.'
          )
        )
      ),
      h('div', { className: 'hs-row hs-wrap', style: { gap: '6px' } },
        h('div', { className: 'hs-seg' },
          h('button', { type: 'button', 'data-active': stageMode === 'deck' ? '1' : '0', onClick: () => setStageMode('deck') },
            iconEl('layout', 11), 'Deck'
          ),
          h('button', { type: 'button', 'data-active': stageMode === 'graph' ? '1' : '0', onClick: () => setStageMode('graph') },
            iconEl('type-hierarchy', 11), 'Handoff Graph'
          ),
          h('button', {
            type: 'button',
            'data-active': stageMode === 'replay' ? '1' : '0',
            onClick: () => { setStageMode('replay'); setReplayIdx(0); setPlaying(false) },
          }, iconEl('history', 11), 'Replay')
        ),
        coordSessionId && h('button', {
          type: 'button',
          className: 'hs-btn',
          onClick: openCoordChat,
        }, iconEl('comment', 12), 'Open Coordinator Chat'),
        (!coordBusy && workers.length === 0 && swarm.status !== 'done') && h('button', {
          type: 'button',
          className: 'hs-btn hs-btn-primary',
          onClick: () => launchKickoffInChat(swarm, settings),
        }, iconEl('rocket', 12), 'Launch Coordinator')
      )
    ),

    // Replay Scrubber Bar
    stageMode === 'replay' && h('div', { className: 'hs-col', style: { gap: '8px' } },
      messages.length === 0
        ? h('div', { className: 'hs-card hs-muted' }, 'No board events recorded yet to replay.')
        : [
            h('div', { key: 'bar', className: 'hs-replay-bar' },
              h('button', {
                type: 'button',
                className: 'hs-btn hs-btn-primary',
                onClick: () => {
                  if (!playing && replayIdx >= messages.length - 1) setReplayIdx(0)
                  setPlaying(!playing)
                },
              }, iconEl(playing ? 'debug-pause' : 'play', 12), playing ? 'Pause' : 'Play'),
              h('button', {
                type: 'button',
                className: 'hs-btn',
                disabled: replayIdx <= 0,
                onClick: () => { setPlaying(false); setReplayIdx(i => Math.max(0, i - 1)) },
              }, iconEl('chevron-left', 12)),
              h('input', {
                type: 'range',
                min: 0,
                max: Math.max(0, messages.length - 1),
                value: Math.min(replayIdx, Math.max(0, messages.length - 1)),
                onChange: e => { setPlaying(false); setReplayIdx(Number(e.target.value)) },
                style: { flex: '1 1 160px' },
              }),
              h('button', {
                type: 'button',
                className: 'hs-btn',
                disabled: replayIdx >= messages.length - 1,
                onClick: () => { setPlaying(false); setReplayIdx(i => Math.min(messages.length - 1, i + 1)) },
              }, iconEl('chevron-right', 12)),
              h('span', { className: 'hs-mono hs-muted', style: { fontSize: '11.5px' } },
                `#${replayMsg?.seq || 0} (${replayIdx + 1}/${messages.length})`
              ),
              h('select', {
                className: 'hs-select',
                style: { width: '74px', minHeight: '26px', padding: '2px 6px' },
                value: speedMs,
                onChange: e => setSpeedMs(Number(e.target.value)),
              },
                h('option', { value: 1400 }, '1×'),
                h('option', { value: 750 }, '2×'),
                h('option', { value: 380 }, '4×')
              )
            ),
            replayMsg && h('div', { key: 'ev', className: `hs-msg ${replayMsg.is_done ? 'hs-msg-done' : ''}` },
              h('div', { className: 'hs-between', style: { fontSize: '11px', marginBottom: '3px' } },
                h('div', { className: 'hs-row' },
                  h('span', { className: 'hs-mono hs-muted' }, `#${replayMsg.seq}`),
                  h('strong', null, `@${replayMsg.author}`),
                  h('span', { className: 'hs-pill hs-mono' }, `#${replayMsg.channel}`),
                  replayMsg.is_done && h('span', { className: 'hs-pill hs-pill-done' }, 'done')
                ),
                h('span', { className: 'hs-muted' }, fmtAgo(replayMsg.created_at))
              ),
              h('div', { style: { whiteSpace: 'pre-wrap' } }, ...renderMessageBody(replayMsg.body, onJumpSeq))
            ),
          ]
    ),

    // Spatial Handoff Graph (shown in both 'graph' and 'replay' modes!)
    (stageMode === 'graph' || stageMode === 'replay') && h(HandoffGraphView, {
      swarm,
      roles,
      replaySeq,
      onSelectBot,
      onJumpSeq,
    }),

    // Classic Workstation Deck
    stageMode === 'deck' && workers.length > 0 && h('div', { className: 'hs-stage-grid' },
      ...workers.map(w => {
        const last = latestByBot[w.name]
        const bubbleText = w.error
          ? `Error: ${w.error}`
          : last
            ? `#${last.seq}: ${last.body.replace(/^@\S+\s*/, '')}`
            : (w.piece || w.brief)
        const hue = hueForRole(w.role_id, roles)
        return h('div', {
          key: w.id,
          className: 'hs-desk',
          'data-status': w.status,
          style: { '--hs-hue': hue },
          onClick: () => onSelectBot(w.name),
          title: `Inspect @${w.name} (${w.role_id})`,
        },
          h('div', { className: 'hs-between', style: { width: '100%' } },
            h('span', { className: 'hs-pill hs-pill-role', style: { '--hs-hue': hue, fontSize: '10px', padding: '1px 6px' } }, w.role_id),
            h('span', { className: statusPillClass(w.status), style: { fontSize: '10px', padding: '1px 6px' } },
              h('span', { className: statusDotClass(w.status) }),
              w.status
            )
          ),
          h(NousGirlSprite, { size: 58, role: w.role_id, status: w.status, roles, seed: w.id, targetType: w.target_type || 'model' }),
          h('div', { style: { fontWeight: 600, fontSize: '12.5px' } }, `@${w.name}`),
          h('div', { className: 'hs-bubble' }, bubbleText),
          h('div', { className: 'hs-mono hs-muted hs-truncate', style: { width: '100%', fontSize: '10.5px' } },
            formatTargetBadge(w)
          )
        )
      })
    )
  )
}

// ── Screenshot Progress Reel (#6) ────────────────────────────────────────────

function ProgressReelPanel({ swarm, roles, onJumpSeq, compact = false }) {
  const [frames, setFrames] = useState([])
  const [loading, setLoading] = useState(false)
  const [idx, setIdx] = useState(0)
  const [compare, setCompare] = useState(false)
  const [playing, setPlaying] = useState(false)
  const [addPath, setAddPath] = useState('')
  const [addCap, setAddCap] = useState('')
  const [adding, setAdding] = useState(false)

  const reelCount = (swarm.reel && swarm.reel.length) || 0

  const loadFrames = async () => {
    if (!CTX || !swarm?.id) return
    setLoading(true)
    try {
      const res = await CTX.rest(`/swarms/${encodeURIComponent(swarm.id)}/reel`)
      if (res && Array.isArray(res.frames)) {
        setFrames(res.frames)
        setIdx(cur => (cur >= res.frames.length ? Math.max(0, res.frames.length - 1) : cur))
      }
    } catch (_) {} finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadFrames()
  }, [swarm.id, reelCount])

  useEffect(() => {
    if (!playing || frames.length < 2) return
    const timer = setInterval(() => {
      setIdx(prev => (prev + 1) % frames.length)
    }, 1400)
    return () => clearInterval(timer)
  }, [playing, frames.length])

  const submitFrame = async e => {
    e.preventDefault()
    if (!CTX || !addPath.trim()) return
    setAdding(true)
    try {
      await CTX.rest(`/swarms/${encodeURIComponent(swarm.id)}/reel`, {
        method: 'POST',
        body: { path: addPath.trim(), caption: addCap.trim(), author: 'user' },
      })
      setAddPath('')
      setAddCap('')
      await loadFrames()
      await fetchState(swarm.id)
      host.notify({ kind: 'success', message: 'Added screenshot to Progress Reel.' })
    } catch (err) {
      host.notifyError?.(err, 'Could not add screenshot')
    } finally {
      setAdding(false)
    }
  }

  const activeFrame = frames[Math.min(idx, Math.max(0, frames.length - 1))] || null
  const baselineFrame = frames[0] || null

  return h('div', { className: 'hs-col', style: { gap: '10px' } },
    h('div', { className: 'hs-between hs-wrap' },
      h('div', { className: 'hs-row' },
        iconEl('device-camera', 14),
        h('strong', null, `Progress Reel (${frames.length})`),
        loading && h('span', { className: 'hs-muted', style: { fontSize: '11px' } }, 'loading…')
      ),
      h('div', { className: 'hs-row hs-wrap', style: { gap: '6px' } },
        frames.length >= 2 && h('button', {
          type: 'button',
          className: compare ? 'hs-btn hs-btn-primary' : 'hs-btn',
          onClick: () => setCompare(!compare),
        }, iconEl('split-horizontal', 12), compare ? 'Single View' : 'Before / After'),
        frames.length >= 2 && h('button', {
          type: 'button',
          className: playing ? 'hs-btn hs-btn-primary' : 'hs-btn',
          onClick: () => setPlaying(!playing),
        }, iconEl(playing ? 'debug-pause' : 'play', 12), playing ? 'Pause' : 'Play Reel'),
        h('button', { type: 'button', className: 'hs-btn', onClick: loadFrames }, iconEl('refresh', 12))
      )
    ),

    frames.length === 0
      ? h('div', { className: 'hs-card hs-col', style: { gap: '6px' } },
          h('div', { className: 'hs-muted' },
            'No visual frames yet. Any worker post containing ',
            h('code', { className: 'hs-mono' }, 'Screenshot: /abs/path.png | caption'),
            ' or calling ',
            h('code', { className: 'hs-mono' }, 'swarm_add_screenshot'),
            ' appears here automatically.'
          )
        )
      : h('div', { className: 'hs-col', style: { gap: '8px' } },
          h('div', { className: 'hs-reel-stage' },
            compare && baselineFrame && activeFrame
              ? h('div', { className: 'hs-reel-compare' },
                  h('div', { className: 'hs-col', style: { gap: '4px' } },
                    h('div', { className: 'hs-label' }, `BASELINE (Frame 1) — ${baselineFrame.caption || baselineFrame.path}`),
                    baselineFrame.data_url
                      ? h('img', { className: 'hs-reel-img', src: baselineFrame.data_url, alt: baselineFrame.caption || 'Baseline' })
                      : h('div', { className: 'hs-card hs-muted' }, baselineFrame.error || 'Image unavailable')
                  ),
                  h('div', { className: 'hs-col', style: { gap: '4px' } },
                    h('div', { className: 'hs-label' }, `FRAME ${idx + 1} — ${activeFrame.caption || activeFrame.path}`),
                    activeFrame.data_url
                      ? h('img', { className: 'hs-reel-img', src: activeFrame.data_url, alt: activeFrame.caption || 'Current' })
                      : h('div', { className: 'hs-card hs-muted' }, activeFrame.error || 'Image unavailable')
                  )
                )
              : activeFrame && h('div', { className: 'hs-col', style: { gap: 0 } },
                  activeFrame.data_url
                    ? h('img', { className: 'hs-reel-img', src: activeFrame.data_url, alt: activeFrame.caption || 'Frame' })
                    : h('div', { className: 'hs-card hs-muted', style: { margin: '10px' } }, activeFrame.error || 'Image unavailable'),
                  h('div', { className: 'hs-between hs-wrap', style: { padding: '8px 12px', borderTop: '1px solid var(--ui-border, color-mix(in srgb, currentColor 12%, transparent))' } },
                    h('div', { className: 'hs-row' },
                      h(NousGirlSprite, { size: 22, role: 'builder', status: 'done', roles, seed: activeFrame.id, animate: false }),
                      h('strong', null, activeFrame.caption || activeFrame.path.split('/').pop()),
                      h('span', { className: 'hs-muted', style: { fontSize: '11.5px' } }, `by @${activeFrame.author}`)
                    ),
                    h('div', { className: 'hs-row', style: { gap: '6px' } },
                      activeFrame.seq > 0 && h('button', {
                        type: 'button',
                        className: 'hs-seq-link',
                        onClick: () => onJumpSeq && onJumpSeq(activeFrame.seq),
                      }, `#${activeFrame.seq}`),
                      h('span', { className: 'hs-mono hs-muted', style: { fontSize: '11px' } }, `Frame ${idx + 1}/${frames.length}`)
                    )
                  )
                )
          ),
          h('div', { className: 'hs-reel-strip' },
            ...frames.map((f, i) =>
              h('button', {
                key: f.id,
                type: 'button',
                className: 'hs-reel-thumb',
                'data-active': i === idx ? '1' : '0',
                onClick: () => { setPlaying(false); setIdx(i) },
              },
                f.data_url
                  ? h('img', { src: f.data_url, alt: f.caption || `Frame ${i + 1}`, style: { width: '100%', height: '64px', objectFit: 'cover', display: 'block' } })
                  : h('div', { style: { height: '64px', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '10px' }, className: 'hs-muted' }, 'No preview'),
                h('div', { style: { padding: '4px 6px', fontSize: '10.5px' }, className: 'hs-truncate' },
                  `${i + 1}. ${f.caption || f.path.split('/').pop()}`
                )
              )
            )
          )
        ),

    !compact && h('form', { className: 'hs-card hs-row hs-wrap', onSubmit: submitFrame },
      h('input', {
        className: 'hs-input',
        style: { flex: '1.5 1 220px' },
        placeholder: 'Absolute screenshot path (.png/.jpg/.webp)…',
        value: addPath,
        onChange: e => setAddPath(e.target.value),
      }),
      h('input', {
        className: 'hs-input',
        style: { flex: '1 1 180px' },
        placeholder: 'Short caption (what changed)',
        value: addCap,
        onChange: e => setAddCap(e.target.value),
      }),
      h('button', { type: 'submit', className: 'hs-btn hs-btn-primary', disabled: adding || !addPath.trim() },
        iconEl('add', 12), 'Add Frame'
      )
    )
  )
}

// ── Tab 1: Overview ──────────────────────────────────────────────────────────

function OverviewTab({ swarm, settings, onSelectBot, onJumpSeq }) {
  const roles = (settings && settings.roles) || []
  const wc = swarm.worker_counts || {}
  const liveTotal = Math.max(0, (wc.total || 0) - (wc.killed || 0))
  const pct = liveTotal > 0 ? Math.round(((wc.done || 0) / liveTotal) * 100) : 0
  const coordLiveMap = useValue($coordLive)
  const busyBySession = useValue((host && host.state && host.state.busyBySession) || $emptyObj) || {}
  const live = (coordLiveMap && coordLiveMap[swarm.id]) || null
  const coordSessionId = (live && live.storedId) || (swarm.coordinator && swarm.coordinator.session_id) || ''
  const coordBusy = Boolean(
    (live && live.busy) ||
    (live && live.runtimeId && busyBySession[live.runtimeId]) ||
    (coordSessionId && busyBySession[coordSessionId])
  )
  const workerMap = useMemo(() => {
    const map = {}
    for (const w of swarm.workers || []) map[w.name] = w
    return map
  }, [swarm.workers])

  // Active model / profile / external target mix summary
  const modelMix = useMemo(() => {
    const counts = new Map()
    for (const w of swarm.workers || []) {
      if (w.status === 'killed') continue
      const key = formatTargetBadge(w)
      counts.set(key, (counts.get(key) || 0) + 1)
    }
    return Array.from(counts.entries())
  }, [swarm.workers])

  return h('div', { className: 'hs-col', style: { gap: '14px' } },
    // Goal Banner
    h('div', { className: 'hs-card hs-col', style: { gap: '10px' } },
      h('div', { className: 'hs-between hs-wrap' },
        h('div', { className: 'hs-col', style: { gap: '3px', flex: '1 1 260px' } },
          h('div', { style: { fontSize: '15px', fontWeight: 600 } }, swarm.goal.title),
          swarm.goal.line && h('div', { className: 'hs-sub' }, swarm.goal.line)
        ),
        h('div', { className: 'hs-row hs-wrap' },
          h('span', { className: statusPillClass(swarm.status === 'done' ? 'done' : wc.working ? 'working' : 'waiting') },
            swarm.status === 'done' ? 'Completed' : `${wc.working || 0} working · ${wc.done || 0}/${liveTotal} done`
          ),
          coordSessionId && h('button', {
            type: 'button',
            className: 'hs-btn',
            onClick: () => host && typeof host.openSession === 'function' && host.openSession(coordSessionId),
          }, iconEl('comment', 12), 'Open Chat'),
          (!coordBusy && swarm.status !== 'done') && h('button', {
            type: 'button',
            className: coordSessionId ? 'hs-btn' : 'hs-btn hs-btn-primary',
            onClick: () => launchKickoffInChat(swarm, settings),
          }, iconEl('rocket', 12), coordSessionId ? 'New Coordinator Turn' : 'Launch Coordinator')
        )
      ),
      h('div', { className: 'hs-bar-track' },
        h('div', { className: 'hs-bar-fill', style: { width: `${pct}%` } })
      ),
      h('div', { className: 'hs-between hs-wrap', style: { fontSize: '11.5px', gap: '8px' } },
        h('div', { className: 'hs-row hs-wrap', style: { gap: '6px' } },
          modelMix.length > 0
            ? modelMix.map(([label, cnt]) =>
                h('span', { key: label, className: 'hs-pill hs-mono' }, `${label} ×${cnt}`)
              )
            : h('span', { className: 'hs-muted' }, swarm.cwd || 'Ready for workers')
        ),
        h('span', { className: 'hs-muted hs-mono' }, `${pct}% complete`)
      )
    ),

    // Live Pixel Nous Girl Swarm Stage (Deck / Handoff Graph / Event Replay)
    h(PixelSwarmStage, { swarm, roles, settings, onSelectBot, onJumpSeq }),

    // Compact Progress Reel preview when UI screenshots exist
    (swarm.reel && swarm.reel.length > 0) && h('div', { className: 'hs-card' },
      h(ProgressReelPanel, { swarm, roles, onJumpSeq, compact: true })
    ),

    // Attention / Blockers
    (swarm.attention && swarm.attention.length > 0) && h('div', { className: 'hs-col', style: { gap: '8px' } },
      h('div', { style: { fontWeight: 600, fontSize: '12px', letterSpacing: '0.03em' }, className: 'hs-sub' }, 'NEEDS ATTENTION'),
      ...swarm.attention.map(att =>
        h('div', { key: att.id, className: 'hs-card', style: { borderColor: 'color-mix(in srgb, var(--ui-danger, currentColor) 40%, transparent)' } },
          h('div', { className: 'hs-between' },
            h('strong', null, att.title),
            h('span', { className: 'hs-pill hs-pill-failed' }, att.kind || 'attention')
          ),
          att.why && h('div', { className: 'hs-sub', style: { marginTop: '4px', fontSize: '12px' } }, att.why)
        )
      )
    ),

    // Workstreams / Threads grouped by outcome
    (swarm.threads && swarm.threads.length > 0) && h('div', { className: 'hs-col', style: { gap: '8px' } },
      h('div', { style: { fontWeight: 600, fontSize: '12px', letterSpacing: '0.03em' }, className: 'hs-sub' }, 'WORKSTREAMS'),
      h('div', { className: 'hs-grid' },
        ...swarm.threads.map(th =>
          h('div', { key: th.id, className: 'hs-card hs-col', style: { gap: '8px' } },
            h('div', { className: 'hs-between' },
              h('strong', null, th.title),
              h('span', { className: 'hs-muted', style: { fontSize: '11px' } }, `${(th.tasks || []).length} bot(s)`)
            ),
            th.goal && h('div', { className: 'hs-sub', style: { fontSize: '12px' } }, th.goal),
            th.now && h('div', { className: 'hs-muted', style: { fontSize: '11.5px' } }, th.now),
            h('div', { className: 'hs-row hs-wrap', style: { gap: '6px' } },
              ...(th.tasks || []).map(wName => {
                const w = workerMap[wName]
                return h('button', {
                  key: wName,
                  type: 'button',
                  className: statusPillClass(w ? w.status : 'waiting'),
                  style: { cursor: 'pointer' },
                  onClick: () => onSelectBot(wName),
                },
                  h(NousGirlSprite, { size: 16, role: w ? w.role_id : 'builder', status: w ? w.status : 'waiting', roles, seed: wName, animate: false }),
                  `@${wName}`
                )
              })
            )
          )
        )
      )
    )
  )
}

// ── Tab 2: Bots & Pieces ─────────────────────────────────────────────────────

function BotsTab({ swarm, settings, catalog, onJumpSeq }) {
  const selectedName = useValue($selectedBotName)
  const workers = swarm.workers || []
  const roles = (settings && settings.roles) || []

  const selected = useMemo(() => {
    if (selectedName) {
      const found = workers.find(w => w.name === selectedName)
      if (found) return found
    }
    return workers[0] || null
  }, [workers, selectedName])

  const [showAdd, setShowAdd] = useState(false)
  const [newName, setNewName] = useState('')
  const [newRole, setNewRole] = useState('builder')
  const [newPiece, setNewPiece] = useState('')
  const [newBrief, setNewBrief] = useState('')
  const [newProv, setNewProv] = useState('')
  const [newMod, setNewMod] = useState('')
  const [steerText, setSteerText] = useState('')
  const [editProv, setEditProv] = useState('')
  const [editMod, setEditMod] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (selected) {
      setEditProv(selected.provider || '')
      setEditMod(selected.model || '')
    }
  }, [selected && selected.id, selected && selected.provider, selected && selected.model])

  const onRolePickForNew = roleId => {
    setNewRole(roleId)
    const r = roles.find(x => x.id === roleId)
    if (r) {
      setNewProv(r.provider || '')
      setNewMod(r.model || '')
    }
  }

  const addBot = async e => {
    e.preventDefault()
    if (!CTX || !newName.trim() || !newBrief.trim()) return
    setBusy(true)
    try {
      await CTX.rest(`/swarms/${encodeURIComponent(swarm.id)}/workers`, {
        method: 'POST',
        body: {
          name: newName.trim().toLowerCase(),
          role: newRole,
          piece: newPiece.trim(),
          brief: newBrief.trim(),
          provider: newProv,
          model: newMod,
          launch: false,
        },
      })
      $selectedBotName.set(newName.trim().toLowerCase())
      setNewName('')
      setNewPiece('')
      setNewBrief('')
      setShowAdd(false)
      await fetchState(swarm.id)
      host.notify({ kind: 'success', message: `Added @${newName.trim().toLowerCase()} to swarm.` })
    } catch (err) {
      host.notifyError?.(err, 'Could not add bot')
    } finally {
      setBusy(false)
    }
  }

  const switchModel = async () => {
    if (!CTX || !selected) return
    setBusy(true)
    try {
      await CTX.rest(`/swarms/${encodeURIComponent(swarm.id)}/workers/${encodeURIComponent(selected.name)}/model`, {
        method: 'POST',
        body: { provider: editProv, model: editMod, relaunch: false },
      })
      await fetchState(swarm.id)
      host.notify({ kind: 'success', message: `Updated @${selected.name}'s model.` })
    } catch (err) {
      host.notifyError?.(err, 'Could not switch model')
    } finally {
      setBusy(false)
    }
  }

  const sendSteer = async e => {
    e.preventDefault()
    if (!CTX || !selected || !steerText.trim()) return
    setBusy(true)
    try {
      const res = await CTX.rest(`/swarms/${encodeURIComponent(swarm.id)}/workers/${encodeURIComponent(selected.name)}/steer`, {
        method: 'POST',
        body: { text: steerText.trim(), author: 'user' },
      })
      setSteerText('')
      await fetchState(swarm.id)
      host.notify({
        kind: 'info',
        message: res && res.steered_live ? `Steered live @${selected.name}.` : `Posted #${res?.seq} for @${selected.name}.`,
      })
    } catch (err) {
      host.notifyError?.(err, 'Could not steer bot')
    } finally {
      setBusy(false)
    }
  }

  const killBot = async () => {
    if (!CTX || !selected) return
    setBusy(true)
    try {
      await CTX.rest(`/swarms/${encodeURIComponent(swarm.id)}/workers/${encodeURIComponent(selected.name)}/kill`, {
        method: 'POST',
        body: { reason: 'Stopped from Swarm UI' },
      })
      await fetchState(swarm.id)
      host.notify({ kind: 'info', message: `Stopped @${selected.name}.` })
    } catch (err) {
      host.notifyError?.(err, 'Could not stop bot')
    } finally {
      setBusy(false)
    }
  }

  const retryBot = async () => {
    if (!CTX || !selected) return
    setBusy(true)
    try {
      const ttype = selected.target_type || 'model'
      if (ttype === 'profile' || ttype === 'external') {
        const res = await CTX.rest(`/swarms/${encodeURIComponent(swarm.id)}/workers/${encodeURIComponent(selected.name)}/run`, {
          method: 'POST',
          body: { instruction: selected.brief || '' },
        })
        await fetchState(swarm.id)
        host.notify({
          kind: res?.execution?.launched ? 'success' : 'warning',
          message: res?.execution?.launched
            ? `Launched @${selected.name} (${formatTargetBadge(selected)}).`
            : `Could not launch @${selected.name}: ${res?.execution?.reason || 'check settings'}`,
        })
      } else {
        const liveMap = $coordLive.get() || {}
        const live = liveMap[swarm.id]
        const targetSid = (live && live.runtimeId) || (swarm.coordinator && swarm.coordinator.session_id) || ''
        if (targetSid && host && typeof host.request === 'function') {
          await host.request('prompt.submit', {
            session_id: targetSid,
            text: `Retry swarm worker @${selected.name} in swarm \`${swarm.id}\` by calling \`swarm_assign_worker(swarm_id="${swarm.id}", name="${selected.name}", instruction="")\` (keeping its updated model/settings), then wait for its result with \`swarm_wait\`.`,
          })
          setCoordLive(swarm.id, { busy: true, statusText: `Coordinator retrying @${selected.name}…` })
          host.notify({ kind: 'success', message: `Asked Coordinator to retry @${selected.name}.` })
        } else {
          await launchKickoffInChat(swarm, settings)
        }
      }
    } catch (err) {
      host.notifyError?.(err, `Could not retry @${selected.name}`)
    } finally {
      setBusy(false)
    }
  }

  const botMessages = useMemo(() => {
    if (!selected) return []
    const nm = selected.name.toLowerCase()
    return (swarm.messages || []).filter(
      m => m.author === nm || (Array.isArray(m.mentions) && (m.mentions.includes(nm) || m.mentions.includes('all')))
    )
  }, [swarm.messages, selected])

  return h('div', { className: 'hs-split' },
    // Left column: Roster
    h('div', { className: 'hs-col', style: { minHeight: 0, overflowY: 'auto', paddingRight: '2px' } },
      h('div', { className: 'hs-between' },
        h('strong', null, `Roster (${workers.length})`),
        h('button', { type: 'button', className: 'hs-btn', onClick: () => setShowAdd(!showAdd) },
          iconEl(showAdd ? 'close' : 'add', 12), showAdd ? 'Cancel' : 'Add Bot'
        )
      ),
      showAdd && h('form', { className: 'hs-card hs-col', style: { gap: '8px' }, onSubmit: addBot },
        h('input', {
          className: 'hs-input',
          placeholder: 'Bot name (e.g. parser, verifier)',
          value: newName,
          onChange: e => setNewName(e.target.value),
        }),
        h('select', {
          className: 'hs-select',
          value: newRole,
          onChange: e => onRolePickForNew(e.target.value),
        },
          ...roles.map(r => h('option', { key: r.id, value: r.id }, `${r.label} (${formatModelBadge(r.provider, r.model)})`))
        ),
        h('input', {
          className: 'hs-input',
          placeholder: 'Piece owned (3–8 words)',
          value: newPiece,
          onChange: e => setNewPiece(e.target.value),
        }),
        h('textarea', {
          className: 'hs-textarea',
          placeholder: 'Self-contained brief & done condition…',
          value: newBrief,
          onChange: e => setNewBrief(e.target.value),
        }),
        h(ModelSelector, {
          catalog,
          provider: newProv,
          model: newMod,
          compact: true,
          onChange: (p, m) => { setNewProv(p); setNewMod(m) },
        }),
        h('button', {
          type: 'submit',
          className: 'hs-btn hs-btn-primary',
          disabled: busy || !newName.trim() || !newBrief.trim(),
        }, 'Add Bot to Swarm')
      ),
      ...workers.map(w =>
        h('div', {
          key: w.id,
          className: `hs-card hs-card-hover hs-row ${selected && selected.id === w.id ? 'hs-card-selected' : ''}`,
          style: { gap: '10px', alignItems: 'center' },
          onClick: () => $selectedBotName.set(w.name),
        },
          h(NousGirlSprite, { size: 42, role: w.role_id, status: w.status, roles, seed: w.id, targetType: w.target_type || 'model' }),
          h('div', { className: 'hs-col', style: { flex: '1 1 0%', minWidth: 0, gap: '3px' } },
            h('div', { className: 'hs-between' },
              h('strong', { className: 'hs-truncate' }, `@${w.name}`),
              h('span', { className: statusPillClass(w.status) }, w.status)
            ),
            h('div', { className: 'hs-sub hs-truncate', style: { fontSize: '11.5px' } }, w.piece || w.brief),
            h('div', { className: 'hs-between', style: { fontSize: '10.5px' } },
              h('span', { className: 'hs-pill hs-pill-role', style: { '--hs-hue': hueForRole(w.role_id, roles), padding: '0 6px' } }, w.role_id),
              h('span', { className: 'hs-mono hs-muted hs-truncate' }, formatTargetBadge(w))
            )
          )
        )
      )
    ),

    // Right column: Selected Bot Inspector
    h('div', { className: 'hs-col', style: { minHeight: 0, overflowY: 'auto' } },
      !selected
        ? h('div', { className: 'hs-card hs-muted' }, 'Select a bot on the left to inspect her piece, switch her model, or steer her live.')
        : h('div', { className: 'hs-col', style: { gap: '12px' } },
            h('div', { className: 'hs-card hs-col', style: { gap: '10px' } },
              h('div', { className: 'hs-between hs-wrap' },
                h('div', { className: 'hs-row' },
                  h(NousGirlSprite, { size: 48, role: selected.role_id, status: selected.status, roles, seed: `detail-${selected.id}`, targetType: selected.target_type || 'model' }),
                  h('div', { className: 'hs-col', style: { gap: '3px' } },
                    h('div', { className: 'hs-row hs-wrap' },
                      h('strong', { style: { fontSize: '15px' } }, `@${selected.name}`),
                      h('span', { className: 'hs-pill hs-pill-role', style: { '--hs-hue': hueForRole(selected.role_id, roles) } }, selected.role_id),
                      h('span', { className: 'hs-pill hs-mono' }, `#${selected.channel || 'main'}`)
                    ),
                    h('div', { className: 'hs-row hs-wrap hs-muted hs-mono', style: { fontSize: '11px', gap: '12px' } },
                      h('span', null, `API calls: ${selected.api_calls || 0}`),
                      h('span', null, `Elapsed: ${selected.duration_seconds || 0}s`),
                      selected.subagent_id && h('span', null, `Subagent: ${selected.subagent_id}`)
                    )
                  )
                ),
                h('div', { className: 'hs-row' },
                  h('span', { className: statusPillClass(selected.status) }, selected.status),
                  (selected.status === 'failed' || selected.status === 'stopped' || selected.status === 'waiting') && h('button', {
                    type: 'button',
                    className: 'hs-btn hs-btn-primary',
                    disabled: busy,
                    onClick: retryBot,
                  }, iconEl('debug-restart', 12), selected.status === 'waiting' ? 'Launch Bot' : 'Retry Bot'),
                  selected.status !== 'killed' && h('button', {
                    type: 'button',
                    className: 'hs-btn hs-btn-danger',
                    disabled: busy,
                    onClick: killBot,
                  }, iconEl('debug-stop', 12), 'Stop Bot')
                )
              ),
              h('div', null,
                h('div', { className: 'hs-label' }, 'ASSIGNED PIECE'),
                h('div', { style: { fontWeight: 500 } }, selected.piece)
              ),
              h('div', null,
                h('div', { className: 'hs-label' }, 'BRIEF'),
                h('div', { className: 'hs-sub', style: { whiteSpace: 'pre-wrap' } }, selected.brief)
              )
            ),

            // Live Model Assignment card
            selected.status !== 'killed' && h('div', { className: 'hs-card hs-col', style: { gap: '8px' } },
              h('div', { className: 'hs-between' },
                h('strong', null, 'Assigned Model'),
                h('button', {
                  type: 'button',
                  className: 'hs-btn hs-btn-primary',
                  disabled: busy || (editProv === (selected.provider || '') && editMod === (selected.model || '')),
                  onClick: switchModel,
                }, 'Apply Model Change')
              ),
              h(ModelSelector, {
                catalog,
                provider: editProv,
                model: editMod,
                onChange: (p, m) => { setEditProv(p); setEditMod(m) },
              })
            ),

            // Final Summary or Error
            (selected.summary || selected.error) && h('div', {
              className: 'hs-card hs-col',
              style: selected.error ? { borderColor: 'color-mix(in srgb, var(--ui-danger, currentColor) 45%, transparent)' } : undefined,
            },
              h('div', { className: 'hs-label' }, selected.error ? 'ERROR' : 'LATEST OUTPUT SUMMARY'),
              h('div', { style: { whiteSpace: 'pre-wrap', fontSize: '12.5px' } }, selected.error || selected.summary)
            ),

            // Steer Box
            selected.status !== 'killed' && h('form', { className: 'hs-card hs-row', onSubmit: sendSteer },
              h('input', {
                className: 'hs-input',
                placeholder: `Steer or message @${selected.name}…`,
                value: steerText,
                onChange: e => setSteerText(e.target.value),
              }),
              h('button', {
                type: 'submit',
                className: 'hs-btn hs-btn-primary',
                disabled: busy || !steerText.trim(),
              }, iconEl('send', 12), 'Steer')
            ),

            // Filtered Board Activity
            h('div', { className: 'hs-col', style: { gap: '6px' } },
              h('div', { className: 'hs-label' }, `BOARD ACTIVITY (${botMessages.length})`),
              ...botMessages.slice(-20).map(m =>
                h('div', { key: m.seq, className: `hs-msg ${m.is_done ? 'hs-msg-done' : ''}` },
                  h('div', { className: 'hs-between', style: { fontSize: '11px', marginBottom: '4px' } },
                    h('div', { className: 'hs-row' },
                      h('span', { className: 'hs-mono hs-muted' }, `#${m.seq}`),
                      h('strong', null, `@${m.author}`),
                      m.is_done && h('span', { className: 'hs-pill hs-pill-done' }, 'done')
                    ),
                    h('span', { className: 'hs-muted' }, fmtAgo(m.created_at))
                  ),
                  h('div', { style: { whiteSpace: 'pre-wrap' } }, ...renderMessageBody(m.body, onJumpSeq))
                )
              )
            )
          )
    )
  )
}

// ── Tab 3: Shared Message Board (with Search, Filters & #seq Jumps) ──────────

function BoardTab({ swarm, settings }) {
  const [channel, setChannel] = useState('*')
  const [filterMode, setFilterMode] = useState('all') // 'all' | 'done' | 'mentions'
  const [search, setSearch] = useState('')
  const [target, setTarget] = useState('')
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const highlightSeq = useValue($highlightSeq)
  const msgRefs = useRef({})

  const roles = (settings && settings.roles) || []
  const channels = swarm.channels || [{ name: 'main' }]
  const workers = (swarm.workers || []).filter(w => w.status !== 'killed')
  const workerRoleMap = useMemo(() => {
    const map = { coordinator: 'coordinator' }
    for (const w of swarm.workers || []) map[w.name] = w.role_id
    return map
  }, [swarm.workers])

  const messages = useMemo(() => {
    let list = swarm.messages || []
    if (channel !== '*') list = list.filter(m => m.channel === channel)
    if (filterMode === 'done') list = list.filter(m => m.is_done)
    if (filterMode === 'mentions') list = list.filter(m => m.mentions && m.mentions.length > 0)
    const q = search.trim().toLowerCase()
    if (q) {
      list = list.filter(
        m => m.body.toLowerCase().includes(q) || m.author.toLowerCase().includes(q) || `#${m.seq}` === q
      )
    }
    return list
  }, [swarm.messages, channel, filterMode, search])

  const jumpToSeq = seqNum => {
    setChannel('*')
    setFilterMode('all')
    setSearch('')
    $highlightSeq.set(seqNum)
    setTimeout(() => {
      const el = msgRefs.current[seqNum]
      if (el && typeof el.scrollIntoView === 'function') {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
    }, 40)
    setTimeout(() => {
      if ($highlightSeq.get() === seqNum) $highlightSeq.set(null)
    }, 2400)
  }

  useEffect(() => {
    if (highlightSeq != null) {
      const el = msgRefs.current[highlightSeq]
      if (el && typeof el.scrollIntoView === 'function') {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
    }
  }, [highlightSeq])

  const send = async e => {
    e.preventDefault()
    if (!CTX || !text.trim()) return
    setBusy(true)
    try {
      const prefix = target ? `@${target} ` : ''
      await CTX.rest(`/swarms/${encodeURIComponent(swarm.id)}/board`, {
        method: 'POST',
        body: {
          author: 'user',
          channel: channel === '*' ? 'main' : channel,
          text: `${prefix}${text.trim()}`,
        },
      })
      setText('')
      await fetchState(swarm.id)
    } catch (err) {
      host.notifyError?.(err, 'Could not post to board')
    } finally {
      setBusy(false)
    }
  }

  return h('div', { className: 'hs-col', style: { height: '100%', minHeight: 0 } },
    h('div', { className: 'hs-between hs-wrap', style: { gap: '8px', flexShrink: 0 } },
      h('div', { className: 'hs-row hs-wrap', style: { gap: '5px' } },
        h('button', {
          type: 'button',
          className: channel === '*' ? 'hs-btn hs-btn-primary' : 'hs-btn',
          onClick: () => setChannel('*'),
        }, `All (${(swarm.messages || []).length})`),
        ...channels.map(ch =>
          h('button', {
            key: ch.name,
            type: 'button',
            className: channel === ch.name ? 'hs-btn hs-btn-primary' : 'hs-btn',
            onClick: () => setChannel(ch.name),
          }, `#${ch.name}`)
        )
      ),
      h('div', { className: 'hs-row hs-wrap', style: { gap: '5px' } },
        h('button', {
          type: 'button',
          className: filterMode === 'done' ? 'hs-btn hs-btn-primary' : 'hs-btn',
          onClick: () => setFilterMode(filterMode === 'done' ? 'all' : 'done'),
        }, '[done] only'),
        h('input', {
          className: 'hs-input',
          style: { width: '170px', minHeight: '28px' },
          placeholder: 'Filter board or #seq…',
          value: search,
          onChange: e => setSearch(e.target.value),
        })
      )
    ),
    h('div', { className: 'hs-col', style: { flex: '1 1 0%', minHeight: 0, overflowY: 'auto', gap: '7px', padding: '4px 0' } },
      messages.length === 0
        ? h('div', { className: 'hs-card hs-muted' }, 'No matching messages on the board.')
        : messages.map(m =>
            h('div', {
              key: m.seq,
              ref: el => { msgRefs.current[m.seq] = el },
              className: `hs-msg ${m.is_done ? 'hs-msg-done' : ''} ${highlightSeq === m.seq ? 'hs-msg-highlight' : ''}`,
            },
              h('div', { className: 'hs-between', style: { fontSize: '11px', marginBottom: '4px' } },
                h('div', { className: 'hs-row' },
                  workerRoleMap[m.author] && h(NousGirlSprite, {
                    size: 18,
                    role: workerRoleMap[m.author],
                    status: m.is_done ? 'done' : 'waiting',
                    roles,
                    seed: `msg-${m.seq}`,
                    animate: false,
                  }),
                  h('span', { className: 'hs-mono hs-muted' }, `#${m.seq}`),
                  h('strong', null, `@${m.author}`),
                  h('span', { className: 'hs-pill hs-mono' }, `#${m.channel}`),
                  m.is_done && h('span', { className: 'hs-pill hs-pill-done' }, 'done')
                ),
                h('span', { className: 'hs-muted' }, fmtAgo(m.created_at))
              ),
              h('div', { style: { whiteSpace: 'pre-wrap' } }, ...renderMessageBody(m.body, jumpToSeq))
            )
          )
    ),
    h('form', { className: 'hs-row', style: { flexShrink: 0, paddingTop: '6px' }, onSubmit: send },
      h('select', {
        className: 'hs-select',
        style: { width: '140px', flexShrink: 0 },
        value: target,
        onChange: e => setTarget(e.target.value),
        'aria-label': 'Mention target',
      },
        h('option', { value: '' }, 'No @mention'),
        h('option', { value: 'all' }, '@all'),
        h('option', { value: 'coordinator' }, '@coordinator'),
        ...workers.map(w => h('option', { key: w.name, value: w.name }, `@${w.name}`))
      ),
      h('input', {
        className: 'hs-input',
        placeholder: 'Post to board (live @mentioned bots are steered immediately)…',
        value: text,
        onChange: e => setText(e.target.value),
      }),
      h('button', { type: 'submit', className: 'hs-btn hs-btn-primary', disabled: busy || !text.trim() },
        iconEl('send', 12), 'Post'
      )
    )
  )
}

// ── Full Page: Swarm Control Center (/swarm) ─────────────────────────────────

function SwarmAppPage() {
  const data = useValue($stateData)
  const activeTab = useValue($activeTab)
  const selectedId = useValue($selectedSwarmId)
  const backendError = useValue($backendError)
  const liveCatalog = useValue($liveModels)
  const [showNew, setShowNew] = useState(false)

  useEffect(() => {
    fetchState()
    fetchLiveModels()
  }, [])

  const swarms = (data && data.swarms) || []
  const swarm = (data && data.active) || null
  const settings = (data && data.settings) || null
  const roles = (settings && settings.roles) || []
  const catalog = liveCatalog || (data && normalizeModelCatalog(data.models)) || { providers: [] }

  const onSwarmChange = e => {
    const id = e.target.value
    $selectedSwarmId.set(id)
    $selectedBotName.set(null)
    fetchState(id)
  }

  const onSelectBot = name => {
    $selectedBotName.set(name)
    $activeTab.set('bots')
  }

  const onJumpSeq = seqNum => {
    $highlightSeq.set(seqNum)
    $activeTab.set('board')
  }

  const markDone = async () => {
    if (!CTX || !swarm) return
    try {
      await CTX.rest(`/swarms/${encodeURIComponent(swarm.id)}`, {
        method: 'PATCH',
        body: { status: swarm.status === 'done' ? 'active' : 'done' },
      })
      await fetchState(swarm.id)
    } catch (err) {
      host.notifyError?.(err, 'Could not update swarm status')
    }
  }

  const exportReport = async () => {
    if (!CTX || !swarm) return
    try {
      const res = await CTX.rest(`/swarms/${encodeURIComponent(swarm.id)}/export`)
      if (res && res.markdown) {
        await CTX.os?.writeClipboard?.(res.markdown)
        host.notify({ kind: 'success', message: 'Swarm Markdown report copied to clipboard!' })
      }
    } catch (err) {
      host.notifyError?.(err, 'Could not export swarm report')
    }
  }

  return h('div', { className: 'hs-root' },
    // Header
    h('div', { className: 'hs-header' },
      h('div', { className: 'hs-row hs-wrap', style: { flex: '1 1 280px' } },
        h(NousGirlSprite, {
          size: 26,
          role: 'coordinator',
          status: swarm?.worker_counts?.working ? 'working' : 'waiting',
          roles,
          seed: 'header',
        }),
        h('strong', { style: { fontSize: '14px' } }, 'Hermes Swarm'),
        swarms.length > 0 && h('select', {
          className: 'hs-select',
          style: { width: 'auto', minWidth: '200px', maxWidth: '340px' },
          value: (swarm && swarm.id) || selectedId || '',
          onChange: onSwarmChange,
        },
          ...swarms.map(s =>
            h('option', { key: s.id, value: s.id },
              `[${s.status}] ${s.title} (${s.worker_counts?.total || 0} bots)`
            )
          )
        )
      ),
      h('div', { className: 'hs-row hs-wrap' },
        h('button', { type: 'button', className: 'hs-btn hs-btn-primary', onClick: () => setShowNew(!showNew) },
          iconEl('add', 13), 'New Swarm'
        ),
        swarm && h('button', { type: 'button', className: 'hs-btn', onClick: exportReport, title: 'Copy Markdown Swarm Report' },
          iconEl('markdown', 13), 'Export'
        ),
        swarm && h('button', { type: 'button', className: 'hs-btn', onClick: markDone },
          iconEl(swarm.status === 'done' ? 'debug-restart' : 'check-all', 13),
          swarm.status === 'done' ? 'Reopen' : 'Mark Done'
        ),
        h('button', { type: 'button', className: 'hs-btn', onClick: () => openSwarmSettings() },
          iconEl('settings-gear', 13), 'Models & Roles'
        ),
        h('button', { type: 'button', className: 'hs-btn', onClick: () => { fetchState(); fetchLiveModels() } },
          iconEl('refresh', 13)
        )
      )
    ),

    // Tabs
    swarm && h('div', { className: 'hs-tabs' },
      h('button', {
        type: 'button',
        className: 'hs-tab',
        'data-active': activeTab === 'overview' ? '1' : '0',
        onClick: () => $activeTab.set('overview'),
      }, iconEl('dashboard', 13), 'Overview'),
      h('button', {
        type: 'button',
        className: 'hs-tab',
        'data-active': activeTab === 'bots' ? '1' : '0',
        onClick: () => $activeTab.set('bots'),
      }, iconEl('hubot', 13), `Bots & Pieces (${(swarm.workers || []).length})`),
      h('button', {
        type: 'button',
        className: 'hs-tab',
        'data-active': activeTab === 'board' ? '1' : '0',
        onClick: () => $activeTab.set('board'),
      }, iconEl('comment-discussion', 13), `Board (${(swarm.messages || []).length})`),
      h('button', {
        type: 'button',
        className: 'hs-tab',
        'data-active': activeTab === 'reel' ? '1' : '0',
        onClick: () => $activeTab.set('reel'),
      }, iconEl('device-camera', 13), `Reel (${(swarm.reel || []).length})`)
    ),

    // Main body
    h('div', { className: 'hs-scroll' },
      backendError && h('div', {
        className: 'hs-card',
        style: { marginBottom: '12px', borderColor: 'color-mix(in srgb, var(--ui-warning, currentColor) 45%, transparent)' },
      },
        h('strong', null, 'Swarm backend unreachable: '),
        h('span', { className: 'hs-sub' }, backendError),
        h('div', { className: 'hs-muted', style: { fontSize: '11.5px', marginTop: '4px' } },
          'Enable the hermes-swarm agent plugin (`hermes plugins enable hermes-swarm`) and restart the gateway.'
        )
      ),

      showNew && h(NewSwarmForm, {
        settings,
        onCreated: () => setShowNew(false),
        onCancel: () => setShowNew(false),
      }),

      !swarm
        ? h('div', { className: 'hs-card hs-col', style: { gap: '12px', maxWidth: '620px' } },
            h('div', { className: 'hs-row', style: { gap: '12px' } },
              h(NousGirlSprite, { size: 56, role: 'coordinator', status: 'working', roles, seed: 'empty-hero' }),
              h('div', { className: 'hs-col', style: { gap: '3px' } },
                h('strong', { style: { fontSize: '15px' } }, 'Assemble Your Hermes Swarm'),
                h('div', { className: 'hs-sub' },
                  'Run specialized Nous Girl bots in parallel on a shared board — each powered by whichever Hermes model you assign to her role.'
                )
              )
            ),
            h('div', { className: 'hs-row hs-wrap' },
              h('button', { type: 'button', className: 'hs-btn hs-btn-primary', onClick: () => setShowNew(true) },
                iconEl('rocket', 13), 'Launch Your First Swarm'
              ),
              h('button', { type: 'button', className: 'hs-btn', onClick: () => openSwarmSettings() },
                iconEl('settings-gear', 13), 'Configure Models & Roles'
              )
            )
          )
        : activeTab === 'overview'
          ? h(OverviewTab, { swarm, settings, onSelectBot, onJumpSeq })
          : activeTab === 'bots'
            ? h(BotsTab, { swarm, settings, catalog, onJumpSeq })
            : activeTab === 'reel'
              ? h(ProgressReelPanel, { swarm, roles, onJumpSeq })
              : h(BoardTab, { swarm, settings })
    )
  )
}

// ── Companion Right Side Pane ────────────────────────────────────────────────

function SwarmSidePane() {
  const data = useValue($stateData)
  const swarm = data && data.active
  const roles = (data && data.settings && data.settings.roles) || []
  const [quickMsg, setQuickMsg] = useState('')

  useEffect(() => { fetchState() }, [])

  const sendQuick = async e => {
    e.preventDefault()
    if (!CTX || !swarm || !quickMsg.trim()) return
    try {
      await CTX.rest(`/swarms/${encodeURIComponent(swarm.id)}/board`, {
        method: 'POST',
        body: { author: 'user', channel: 'main', text: quickMsg.trim() },
      })
      setQuickMsg('')
      await fetchState(swarm.id)
    } catch (err) {
      host.notifyError?.(err, 'Could not post')
    }
  }

  return h('div', { className: 'hs-root' },
    h('div', { className: 'hs-between', style: { padding: '8px 10px', borderBottom: '1px solid var(--ui-border, color-mix(in srgb, currentColor 14%, transparent))' } },
      h('div', { className: 'hs-row', style: { gap: '6px' } },
        h(NousGirlSprite, { size: 22, role: 'coordinator', status: swarm?.worker_counts?.working ? 'working' : 'waiting', roles, seed: 'pane-hdr' }),
        h('strong', { style: { fontSize: '12.5px' } }, 'Swarm Live')
      ),
      h('div', { className: 'hs-row', style: { gap: '4px' } },
        h('button', {
          type: 'button',
          className: 'hs-btn',
          style: { padding: '2px 6px', minHeight: '24px' },
          title: 'Models & Roles Settings',
          onClick: () => openSwarmSettings(),
        }, iconEl('settings-gear', 12)),
        h('button', {
          type: 'button',
          className: 'hs-btn',
          style: { padding: '2px 6px', minHeight: '24px' },
          title: 'Open full Swarm page',
          onClick: () => host.navigate(ROUTE_PATH),
        }, iconEl('link-external', 12))
      )
    ),
    h('div', { className: 'hs-pane-scroll hs-col', style: { gap: '10px' } },
      !swarm
        ? h('div', { className: 'hs-card hs-col', style: { gap: '8px', alignItems: 'center', textAlign: 'center' } },
            h(NousGirlSprite, { size: 42, role: 'coordinator', status: 'waiting', roles, seed: 'pane-empty' }),
            h('div', { className: 'hs-muted', style: { fontSize: '12px' } }, 'No active swarm. Run `/swarm` in chat or launch one from the Swarm tab.'),
            h('button', { type: 'button', className: 'hs-btn hs-btn-primary', onClick: () => host.navigate(ROUTE_PATH) }, 'Open Swarm')
          )
        : [
            h('div', { key: 'goal', className: 'hs-card hs-col', style: { gap: '4px', padding: '9px 10px' } },
              h('div', { style: { fontWeight: 600, fontSize: '12.5px' } }, swarm.goal.title),
              swarm.goal.line && h('div', { className: 'hs-muted', style: { fontSize: '11.5px' } }, swarm.goal.line)
            ),
            h('div', { key: 'bots', className: 'hs-col', style: { gap: '6px' } },
              h('div', { className: 'hs-label' }, `CREW (${(swarm.workers || []).length})`),
              ...(swarm.workers || []).map(w =>
                h('div', {
                  key: w.id,
                  className: 'hs-card hs-card-hover hs-row',
                  style: { gap: '8px', padding: '7px 9px', alignItems: 'center' },
                  onClick: () => {
                    $selectedBotName.set(w.name)
                    $activeTab.set('bots')
                    host.navigate(ROUTE_PATH)
                  },
                },
                  h(NousGirlSprite, { size: 36, role: w.role_id, status: w.status, roles, seed: `pane-${w.id}`, targetType: w.target_type || 'model' }),
                  h('div', { className: 'hs-col', style: { flex: '1 1 0%', minWidth: 0, gap: '2px' } },
                    h('div', { className: 'hs-between' },
                      h('strong', { style: { fontSize: '12px' } }, `@${w.name}`),
                      h('span', { className: statusPillClass(w.status), style: { fontSize: '10px', padding: '0 6px' } }, w.status)
                    ),
                    h('div', { className: 'hs-sub hs-truncate', style: { fontSize: '11px' } }, w.piece || w.brief),
                    h('div', { className: 'hs-mono hs-muted hs-truncate', style: { fontSize: '10px' } },
                      `${w.role_id} · ${formatTargetBadge(w)}`
                    )
                  )
                )
              )
            ),
            h('div', { key: 'board', className: 'hs-col', style: { gap: '5px' } },
              h('div', { className: 'hs-label' }, 'LATEST BOARD'),
              ...(swarm.messages || []).slice(-5).map(m =>
                h('div', { key: m.seq, className: `hs-msg ${m.is_done ? 'hs-msg-done' : ''}`, style: { padding: '6px 8px', fontSize: '11.5px' } },
                  h('div', { className: 'hs-between', style: { fontSize: '10.5px' } },
                    h('strong', null, `#${m.seq} @${m.author}`),
                    h('span', { className: 'hs-muted' }, fmtAgo(m.created_at))
                  ),
                  h('div', { style: { marginTop: '2px', whiteSpace: 'pre-wrap' } }, m.body.slice(0, 140))
                )
              )
            ),
            h('form', { key: 'post', className: 'hs-row', onSubmit: sendQuick },
              h('input', {
                className: 'hs-input',
                style: { fontSize: '11.5px', minHeight: '26px' },
                placeholder: 'Steer @bot or post…',
                value: quickMsg,
                onChange: e => setQuickMsg(e.target.value),
              }),
              h('button', { type: 'submit', className: 'hs-btn hs-btn-primary', style: { minHeight: '26px', padding: '2px 8px' } },
                iconEl('send', 11)
              )
            ),
          ]
    )
  )
}

// ── Status Bar Live Chip (with tiny Pixel Nous Girl sprite!) ─────────────────

function SwarmStatusChip() {
  const data = useValue($stateData)
  const swarm = data && data.active
  if (!swarm) return null
  const roles = (data && data.settings && data.settings.roles) || []
  const wc = swarm.worker_counts || {}
  const label = wc.working > 0
    ? `Swarm: ${wc.working} working · ${wc.done || 0} done`
    : `Swarm: ${wc.done || 0}/${Math.max(0, (wc.total || 0) - (wc.killed || 0))} done`
  return h('button', {
    type: 'button',
    className: 'inline-flex items-center gap-1 px-1.5 text-[11px] font-medium',
    style: {
      color: wc.working > 0 ? 'var(--ui-accent, currentColor)' : 'var(--ui-text-tertiary, currentColor)',
      background: 'none',
      border: 0,
      cursor: 'pointer',
    },
    title: `${swarm.goal.title} — click to open Swarm Control Center`,
    onClick: () => {
      haptic?.('tap')
      host.navigate(ROUTE_PATH)
    },
  },
    h(NousGirlSprite, { size: 16, role: 'coordinator', status: wc.working > 0 ? 'working' : 'waiting', roles, seed: 'chip', animate: false }),
    label
  )
}

// ── Plugin Entrypoint ────────────────────────────────────────────────────────

export default {
  id: PLUGIN_ID,
  name: 'Hermes Swarm',
  defaultEnabled: true,
  register(ctx) {
    CTX = ctx

    const style = document.createElement('style')
    style.setAttribute('data-hermes-swarm', 'css')
    style.textContent = SWARM_CSS
    document.head.appendChild(style)
    ctx.onDispose(() => {
      style.remove()
      if (CTX === ctx) CTX = null
    })

    ctx.registerMany([
      {
        id: 'page',
        area: ROUTES_AREA,
        data: { path: ROUTE_PATH },
        render: () => h(SwarmAppPage),
      },
      {
        id: 'nav',
        area: SIDEBAR_NAV_AREA,
        data: { path: ROUTE_PATH, label: 'Swarm', codicon: 'organization' },
      },
      {
        id: 'pane',
        area: PANES_AREA,
        title: 'Swarm',
        data: { placement: 'right', width: '320px', collapsible: true },
        render: () => h(SwarmSidePane),
      },
      {
        id: 'chip',
        area: STATUSBAR_AREAS.left,
        order: 135,
        render: () => h(SwarmStatusChip),
      },
      {
        id: 'cmd-open',
        area: PALETTE_AREA,
        data: {
          label: 'Swarm: Open Control Center',
          keywords: ['swarm', 'agents', 'bots', 'board', 'nous'],
          run: () => host.navigate(ROUTE_PATH),
        },
      },
      {
        id: 'cmd-settings',
        area: PALETTE_AREA,
        data: {
          label: 'Swarm: Configure Models & Roles (Who Handles What)',
          keywords: ['swarm', 'models', 'roles', 'settings'],
          run: () => openSwarmSettings(),
        },
      },
    ])

    const settingsPage = {
      id: 'settings',
      title: 'Swarm',
      icon: 'organization',
      order: 20,
      render: () => h(SettingsRolesPage),
      children: [
        { id: 'defaults', title: 'Defaults', render: () => h(SettingsDefaultsPage) },
      ],
    }
    if (typeof ctx.registerSettingsPage === 'function') {
      ctx.registerSettingsPage(settingsPage)
    } else if (SETTINGS_PLUGINS_AREA) {
      ctx.register({
        id: 'settings',
        area: SETTINGS_PLUGINS_AREA,
        title: settingsPage.title,
        render: settingsPage.render,
        data: { icon: settingsPage.icon, order: settingsPage.order, children: settingsPage.children },
      })
    }

    ctx.onEvent(`plugin.${PLUGIN_ID}.changed`, () => fetchState())
    ctx.onEvent(`plugin.${PLUGIN_ID}.settings.updated`, () => fetchState())

    // Mirror live Coordinator session activity right onto the Coordinator Deck
    ctx.onEvent('*', ev => {
      if (!ev || !ev.session_id) return
      const liveMap = $coordLive.get() || {}
      for (const [swarmId, info] of Object.entries(liveMap)) {
        if (!info || (info.runtimeId !== ev.session_id && info.storedId !== ev.session_id)) continue
        if (ev.type === 'tool.progress' || ev.type === 'tool.start') {
          const tname = ev.payload?.tool || ev.payload?.name || 'tool'
          setCoordLive(swarmId, { busy: true, statusText: `Coordinator running ${tname}…` })
          if (String(tname).startsWith('swarm_')) fetchState(swarmId)
        } else if (ev.type === 'message.start') {
          setCoordLive(swarmId, { busy: true, statusText: 'Coordinator thinking…' })
        } else if (ev.type === 'message.complete') {
          setCoordLive(swarmId, { busy: false, statusText: 'Coordinator turn complete — click Open Coordinator Chat for summary.' })
          fetchState(swarmId)
        } else if (ev.type === 'error') {
          setCoordLive(swarmId, { busy: false, statusText: `Coordinator error: ${ev.payload?.message || 'see chat'}` })
        }
      }
    })

    let lastRev = -1
    const poll = async () => {
      try {
        const r = await ctx.rest('/rev')
        if (r && typeof r.rev === 'number' && r.rev !== lastRev) {
          lastRev = r.rev
          $rev.set(r.rev)
          await fetchState()
        }
      } catch (_) {}
    }
    ctx.setInterval(poll, 3000)
    poll()
    fetchLiveModels()
  },
}
