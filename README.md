# Hermes Swarm

An Antigravity-inspired, **model-agnostic multi-agent Swarm plugin** for **Hermes Agent & Hermes Desktop**.

Run multiple specialized worker bots in parallel on a shared message board, inspect every bot and its assigned piece live in Hermes Desktop, and choose **which available Hermes model handles each role** right in **Settings → Plugins → Swarm**.

---

## Features

- **Pixel-Art Nous Research Girl Sprites + Role Accessories**:
  - Hand-crafted pixel-art Nous Research Girl modeled on Hermes's official `nous-girl-black.svg`, with staggered eye blinks, bouncing active animation, glowing role-tinted studio headphones (customizable hue), and **role-specific pixel accessories** (golden crown, compass, wrench, magnifying glass, emerald shield, open book, terminal pip).
  - **Live Pixel Swarm Stage** (`Deck` | `Handoff Graph` | `Replay`): switch between the workstation deck, a spatial **Animated Handoff Graph** with pixel data-packets flying between communicating bots, and an **Event Replay Scrubber** to play back any swarm step-by-step.
- **Hybrid Model + Hermes Profile + External CLI Routing ("Who handles what")**:
  - Assign each role in **Settings → Plugins → Swarm** to:
    1. Any authenticated **Hermes Model** (live `model.options` across Gemini, Anthropic, OpenAI/Codex, OpenRouter, etc.),
    2. A named **Hermes Profile** (`~/.hermes/profiles/*` with its own `SOUL.md` & skills), or
    3. An **External CLI Agent** (Claude Code, OpenAI Codex CLI, Devin CLI, Grok CLI, OpenCode, or custom command).
  - Registers a native Hermes **`DelegationProvider` (`swarm-roles`)** supporting both model and profile routes (`/delegation swarm-roles`).
- **Screenshot Progress Reel**:
  - Automatically captures Antigravity-style `Screenshot: /abs/path.png | caption` board lines (and `swarm_add_screenshot` tool calls) into a **Progress Reel** with filmstrip navigation, **Before / After** split comparison, and slideshow playback (works over both local and remote SSH gateways!).
- **Unified Hermes Package** (`plugin.yaml` + `__init__.py` + `dashboard/plugin_api.py` + `desktop/plugin.js` + `skills/swarm/SKILL.md`):
  - **Swarm Control Center (`/swarm` in Desktop sidebar)**:
    - **Overview**: Goal banner, active model mix, **Live Pixel Swarm Stage**, Attention/Needs-You cards, outcome-grouped Workstreams/Threads, one-click **Send Kickoff to Chat**, and **Export Markdown Report**.
    - **Team Blueprints**: One-click templates (**Feature Build**, **Bug Hunt & Fix**, **Deep Research & Synthesis**, **Codebase / PR Audit**) that preview each role's pixel sprite and configured model before launching.
    - **Bots & Pieces**: Master-detail inspector for every bot — role, assigned piece, brief, live elapsed time & API calls, **inline live model switcher**, final summary/errors, filtered board history, and inline **Steer** / **Stop** controls.
    - **Shared Board**: Chronological `#seq` message board with channels (`#main`, `#area`), search & `[done]` filter, clickable `#seq` cross-reference jumps, and `@mention` highlighting (mentioning a working bot steers its live Hermes subagent!).
  - **Live Companion Side Pane (`Swarm`)**: Compact right-side pane alongside your Hermes chat showing animated pixel sprites for each bot, their pieces, and recent board posts.
  - **Settings → Plugins → Swarm ("Who handles what")**:
    - Dynamically populates from your live authenticated Hermes providers & models (`model.options`).
    - Assign any provider + model, reasoning effort, toolset scope, sprite headphone hue, and instructions to **Coordinator**, **Architect**, **Builder**, **Researcher**, **Verifier**, **Narrator**, or **add your own custom roles**.
    - Registers a native Hermes **`DelegationProvider` (`swarm-roles`)** so even built-in `delegate_task` can route by your Swarm roles (`/delegation swarm-roles`).
    - Configure **Swarm Defaults** (max concurrent workers, auto-verifier recommendation, auto-post final summary, stall alert threshold).
  - **Model-Agnostic Agent Tools & Skill**:
    - Works with *any* model running as the Hermes coordinator.
    - Workers launch via Hermes's public `ctx.subagent_lifecycle` API with each role's configured `provider`, `model`, and toolset scope.
    - Bundled skill `hermes-swarm:swarm` + `/swarm` slash command + `hermes swarm` CLI command.

---

## Install into Hermes

### Option 1 — Install directly from GitHub (recommended)

**CLI:**
```bash
hermes plugins install KLari1994/hermes-swarm --enable
hermes gateway restart
```

**Hermes Desktop:**
- Open **Capabilities → Plugins → Install from Git**, enter `KLari1994/hermes-swarm` (keep the Desktop target checked), or use the one-click install link:
  [Install in Hermes Desktop](hermes://plugin/install?repo=KLari1994/hermes-swarm&enable=1)
- In **Capabilities → Plugins**, find **Hermes Swarm** and switch on its **Desktop** toggle.
- Open **Settings → Plugins → Swarm** to assign models to each role ("Who handles what").

### Option 2 — Local development install

```bash
git clone https://github.com/KLari1994/hermes-swarm.git
cd hermes-swarm
chmod +x scripts/install.sh
./scripts/install.sh
hermes plugins enable hermes-swarm
hermes gateway restart
```

---

## Usage

- **From any Hermes chat**:
  - Ask Hermes: *"Load the `hermes-swarm:swarm` skill and run a swarm to …"*
  - Or run `/swarm` (status), `/swarm roles`, `/swarm models`, `/swarm new <goal>`, `/swarm post @worker <steer>`.
- **From Hermes Desktop**:
  - Click **Swarm** in the sidebar (or open the right-hand **Swarm** pane, or press `⌘K` → **Swarm: Open Control Center**).
  - Click **Models & Roles** to pick which Hermes models handle each role.

---

## Tests

```bash
python3 -m unittest discover -s tests -v
node --test tests/test_desktop_plugin.mjs
hermes plugins validate ~/.hermes/plugins/hermes-swarm
```
