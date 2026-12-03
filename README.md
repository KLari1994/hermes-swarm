# Hermes Swarm

A model-agnostic multi-agent Swarm plugin for Hermes Agent and Hermes Desktop.

Run specialized worker bots in parallel on a shared message board, watch each bot and its assigned piece live in Hermes Desktop, and pick which model, Hermes profile, or external CLI handles each role in **Settings > Plugins > Swarm**.

## What it includes

- **Pixel Nous Girl sprites with role accessories.** Each bot renders as an animated 32x32 pixel-art Nous Research Girl with blinking eyes, active bounce, customizable headphone hue, and role accessories (crown, compass, wrench, magnifying glass, shield, open book, terminal pip).
- **Live Swarm Stage.** Switch between three views of an active swarm: the workstation **Deck**, an animated **Handoff Graph** showing message flow between bots, and an **Event Replay** scrubber to step through a completed run.
- **Per-role routing ("Who handles what").** Map Coordinator, Architect, Builder, Researcher, Verifier, Narrator, or custom roles in **Settings > Plugins > Swarm** to:
  1. Any authenticated Hermes provider and model (Gemini, Anthropic, OpenAI/Codex, OpenRouter, custom providers, and others from live `model.options`).
  2. A named Hermes profile under `~/.hermes/profiles/` with its own `SOUL.md`, skills, and credentials.
  3. An external CLI agent (Claude Code, OpenAI Codex CLI, Devin CLI, Grok CLI, OpenCode, or a custom command template).
- **Native `delegate_task` integration.** Registers a `swarm-roles` `DelegationProvider` so built-in `delegate_task` can route by your configured Swarm roles via `/delegation swarm-roles`.
- **Swarm Control Center and live side pane.**
  - **Overview:** goal progress bar, active model mix, Live Swarm Stage, attention items, outcome-grouped workstreams, one-click Coordinator launch, team blueprints (Feature Build, Bug Hunt & Fix, Deep Research & Synthesis, Codebase / PR Audit), and Markdown report export.
  - **Bots & Pieces:** master-detail inspector for every worker with live elapsed time, API call counts, inline model switching, Retry/Launch, Steer, and Stop controls.
  - **Shared Board:** chronological `#seq` message board with channels (`#main`, custom channels), search, `[done]` filter, clickable `#seq` jump links, and `@mention` steering of active subagents.
  - **Progress Reel:** captures `Screenshot: /abs/path.png | caption` lines and `swarm_add_screenshot` calls into a filmstrip viewer with Before/After split compare and slideshow playback over local or SSH gateways.
  - **Companion Side Pane:** compact right-hand pane beside your chat showing active sprites, pieces, and recent board posts.
- **Model-agnostic coordinator tools and skill.** Ships 12 `swarm_*` tools, the bundled `hermes-swarm:swarm` coordinator skill, the `/swarm` slash command, and the `hermes swarm` CLI. Works with any model running as the coordinator.

## Install

### Option 1: Install from GitHub (recommended)

**CLI:**
```bash
hermes plugins install KLari1994/hermes-swarm --enable
hermes gateway restart
```

**Hermes Desktop:**
1. Open **Capabilities > Plugins > Install from Git** and enter `KLari1994/hermes-swarm` (keep the Desktop target checked), or open [Install in Hermes Desktop](hermes://plugin/install?repo=KLari1994/hermes-swarm&enable=1).
2. In **Capabilities > Plugins**, turn on the **Desktop** toggle for **Hermes Swarm**.
3. Open **Settings > Plugins > Swarm** to assign models, profiles, or external CLIs to each role.

### Option 2: Local development install

```bash
git clone https://github.com/KLari1994/hermes-swarm.git
cd hermes-swarm
chmod +x scripts/install.sh
./scripts/install.sh
hermes plugins enable hermes-swarm
hermes gateway restart
```

Pass `--copy` to `./scripts/install.sh --copy` if you prefer copied files instead of a symlink.

## Usage

**In Hermes Desktop:**
- Open **Swarm** from the sidebar, toggle the right-hand **Swarm** pane, or press `Cmd+K` and run **Swarm: Open Control Center**.
- Click **New Swarm**, optionally pick a team blueprint, and click **Create & Launch in Chat**. The Coordinator spins up a dedicated session on its configured model and dispatches workers automatically.

**In any Hermes chat or terminal:**
- Ask Hermes to load `hermes-swarm:swarm` and run a swarm for your task.
- Use slash commands: `/swarm`, `/swarm status`, `/swarm list`, `/swarm roles`, `/swarm models`, `/swarm new <goal>`, or `/swarm post @worker <message>`.
- Use the CLI: `hermes swarm status`, `hermes swarm list`, `hermes swarm roles`, `hermes swarm board`.

## Tools

| Tool | Purpose |
| --- | --- |
| `swarm_create` | Start a swarm with a title, goal line, and optional blueprint template |
| `swarm_add_worker` | Spawn a worker bot for a non-colliding piece using its role's routing |
| `swarm_status` | Inspect workers, statuses, models, threads, and board head `#seq` |
| `swarm_post_message` | Post to the shared board (`@name` steers a live subagent) |
| `swarm_read_board` | Read board messages after a `#seq` cursor |
| `swarm_wait` | Sleep until new board posts arrive or all working bots finish |
| `swarm_assign_worker` | Give an existing bot a follow-up turn or retry a failed bot |
| `swarm_switch_model` | Switch a worker's provider/model and optionally relaunch it |
| `swarm_kill_worker` | Stop and retire a worker |
| `swarm_update_plan` | Update goal, threads, attention items, milestones, or mark the swarm done |
| `swarm_list_models` | List available providers, models, profiles, external CLIs, and role mappings |
| `swarm_add_screenshot` | Attach a screenshot frame to the visual Progress Reel |

## Development and tests

```bash
python3 -m unittest discover -s tests -v
node --check desktop/plugin.js
node --test tests/test_desktop_plugin.mjs
hermes plugins validate ~/.hermes/plugins/hermes-swarm
```

## License

[MIT](LICENSE)
