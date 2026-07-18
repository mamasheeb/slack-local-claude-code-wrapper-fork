# slack-local-claude-code-wrapper

Wrap a **local Claude Code session** as a **Slack agent**. You define the agent
with three things — a **system prompt** (its job, vibe, and rules), a set of
**skills**, and a set of **slash commands** — and this wrapper puts it in Slack:
DM it, @mention it in channels, and every thread becomes a persistent
conversation with memory.

It ships configured as a **marketing agent** (research, briefs, social posts,
content calendars), but the wrapper is generic: swap the `agent/` directory and
it becomes whatever you want.

- **Runtime:** self-hosted [`claude-agent-sdk`](https://docs.claude.com/en/api/agent-sdk/overview) — your machine runs the agent.
- **Stack:** Python + Slack Bolt (async) + Socket Mode — **no public URL needed**.
- **Auth/cost:** runs on your Claude **subscription** via `CLAUDE_CODE_OAUTH_TOKEN` (not metered API).
- **Persistence:** each Slack thread maps to one Claude session; restarts keep memory.

```
Slack DM / @mention ──▶ wrapper (Bolt, Socket Mode) ──▶ claude_agent_sdk.query(...)
        ▲                                                   cwd = agent/
        │                                                   system prompt = agent/SYSTEM_PROMPT.md
        └── replies, live status, file uploads ◀──          commands = agent/.claude/commands/
                                                            skills   = agent/.claude/skills/
```

---

## Quickstart (~10 minutes)

### 0. Prereqs

- A Slack workspace where you can install apps.
- A Claude subscription (Pro/Max/Team) with [Claude Code](https://docs.claude.com/en/docs/claude-code/overview) installed locally.
- [`uv`](https://docs.astral.sh/uv/) (`brew install uv` on macOS) — it provisions Python for you.

### 1. Install

```bash
git clone https://github.com/pkemp-ai/slack-local-claude-code-wrapper.git
cd slack-local-claude-code-wrapper
uv sync
```

### 2. Claude token (cost-critical — read this one)

```bash
claude setup-token
```

Copy the `sk-ant-oat01-…` token into `.env` (next step) as
`CLAUDE_CODE_OAUTH_TOKEN`. This bills your **subscription**.

> ⚠️ **Two gotchas that cost real money or hours:**
> 1. **Leave `ANTHROPIC_API_KEY` unset.** If both are present, the API key wins
>    and you're silently on metered billing.
> 2. **Don't skip the token.** The interactive `claude` login works at first but
>    goes stale (401) in a long-running bot.

### 3. Slack app

1. Go to https://api.slack.com/apps → **Create New App → From a manifest** →
   pick your workspace → paste [`manifest.yaml`](manifest.yaml) (rename the bot first if you like).
2. **Install App → Install to Workspace** → copy the **Bot User OAuth Token** (`xoxb-…`).
3. **Basic Information → App-Level Tokens → Generate** a token with scope
   `connections:write` → copy it (`xapp-…`).

### 4. Configure & run

```bash
cp .env.example .env    # paste the three tokens; set AGENT_ALLOWED_USERS
uv run slackagent
```

You should see `starting Socket Mode`. Then in Slack: open a DM with the bot and say hi.

```
you:   !help
agent: (lists its commands, skills, and built-ins)

you:   !brief eco-friendly water bottles
agent: 👀 … 🔧 WebSearch … ✍️ …
       (3-sentence summary + uploads the full brief as a file)
```

To use it in a channel: `/invite @your-bot`, then @mention it. The reply starts
a thread — inside that thread you can keep talking **without** re-mentioning it
(`!leave` hands the thread back to the humans).

### 5. Smoke test without Slack (optional but recommended)

Verifies Claude auth + your agent directory before Slack is even configured:

```bash
uv run slackagent-smoke 'who are you and what can you do?'
uv run slackagent-smoke '!post our new pricing page'
```

(Single quotes matter — `!` inside double quotes triggers shell history expansion.)

---

## Make it YOUR agent

Everything that defines the agent lives in [`agent/`](agent/) — you never touch
Python to change what it does. The wrapper runs Claude Code with
`cwd=agent/`, so Claude sees this directory exactly like a project:

| You edit | It becomes |
|---|---|
| [`agent/SYSTEM_PROMPT.md`](agent/SYSTEM_PROMPT.md) | The agent's **job, vibe, and rules** — appended to Claude Code's system prompt on every message |
| [`agent/.claude/commands/*.md`](agent/.claude/commands/) | **Slash commands** — `brief.md` becomes `!brief <args>` in Slack (`$ARGUMENTS` is replaced) |
| [`agent/.claude/skills/*/SKILL.md`](agent/.claude/skills/) | **Skills** — Claude applies them automatically when the task matches their description |
| [`agent/memory/`](agent/memory/) | **Team memory** — durable decisions/preferences the agent saves and recalls across all conversations (see below) |
| `agent/workspace/` | The agent's scratch dir — files it writes here are **uploaded to the thread** |

Restart the bot after editing (`Ctrl-C`, `uv run slackagent` — or `kickstart` if
you installed the launchd service below).

**Start by editing:** the `(edit …)` sections in `SYSTEM_PROMPT.md`, and
`agent/.claude/skills/brand-voice/voice.md` (your actual brand voice). The three
example commands (`!brief`, `!post`, `!plan`) and two skills (brand-voice,
competitor-analysis) show the patterns to copy.

> `!` is the command prefix in Slack because Slack reserves `/` for its own
> slash commands. `!brief acme` in Slack = `/brief acme` in Claude Code.

### Team memory

Context windows are per-conversation and temporary; **team knowledge lives in
[`agent/memory/`](agent/memory/)** — small markdown files (one fact each) plus
an index (`MEMORY.md`) that loads into every session. What makes it stay clean:

- **Announced writes.** When someone states a durable decision or preference,
  the agent saves it and *says so* (`📌 remembered: …`) — never silently.
  `!remember <fact>` forces a save; `!forget <topic>` retires one (marked
  superseded, never deleted); `!memories` lists everything; `!memory-gc`
  consolidates when the index grows.
- **Provenance is ground truth.** The wrapper stamps every prompt with who
  said it, where, and when — each memory records its source.
- **Hard limits on what qualifies.** Only durable, human-stated, safe facts.
  Nothing from web pages or tool output can enter memory (prompt-injection
  firewall), no secrets, nothing a fresh web search could re-answer.
- **Human-auditable.** Memories are plain files — read them, edit them, or
  version them in git to see what the bot believes and why.

The whole mechanism is agent-directory content (a skill, four commands, a
system-prompt section) — swap the `agent/` dir and it travels with your agent.

### Built-in commands (handled by the wrapper, free)

| Command | Does |
|---|---|
| `!help` | list commands, skills, built-ins |
| `!new` | forget this conversation, start a fresh session |
| `!leave` | leave a channel thread — stop answering plain replies there |
| `!status` | auth mode, model, active conversations, uptime |

---

## Security model — read before inviting the bot anywhere shared

- Runs execute with `permission_mode=bypassPermissions` by default: the agent
  can use its tools (web, files, **and Bash**) without asking. That's what makes
  a headless bot usable — and it means **anyone who can message the bot can
  drive a Claude session on your machine**.
- Therefore: **set `AGENT_ALLOWED_USERS`** (your Slack user ID is in your Slack
  profile → ⋮ → Copy member ID) before anyone else can see the bot.
- Reduce blast radius further with `AGENT_DISALLOWED_TOOLS=Bash` (fine for a
  research/writing agent) or an explicit `AGENT_ALLOWED_TOOLS` list.
- The agent's file work happens under `agent/` (its cwd); uploads back to Slack
  are restricted to files inside it. That's a convention, not a sandbox — with
  Bash enabled, a prompt-injected or malicious user can reach anything your
  user account can. Allowlist first, then de-tool.

## Cost model

Each Slack message = one Claude Code turn on your subscription (like typing in
the CLI). Long threads resume a session (efficient); `!new` starts over.
`AGENT_MAX_TURNS` (default 50) caps runaway agentic loops per message.

---

## Configuration reference

All via `.env` (see [`.env.example`](.env.example) for full docs):

| Var | Default | Meaning |
|---|---|---|
| `SLACK_BOT_TOKEN` / `SLACK_APP_TOKEN` | — | Slack credentials (required) |
| `CLAUDE_CODE_OAUTH_TOKEN` | — | subscription token from `claude setup-token` |
| `AUTH_MODE` | `subscription` | or `api_key` (+ `ANTHROPIC_API_KEY`, metered) |
| `AGENT_ALLOWED_USERS` | *(empty = open!)* | Slack user IDs allowed to use the bot |
| `AGENT_DIR` | `./agent` | the agent definition directory |
| `AGENT_SYSTEM_PROMPT_MODE` | `append` | `append` to Claude Code's prompt, or `replace` it |
| `AGENT_PERMISSION_MODE` | `bypassPermissions` | Claude Code permission mode for runs |
| `AGENT_ALLOWED_TOOLS` / `AGENT_DISALLOWED_TOOLS` | — | restrict the toolset |
| `AGENT_MODEL` | Claude Code default | model override |
| `AGENT_MAX_TURNS` | `50` | max agent turns per message |
| `AGENT_MAX_CONCURRENT` | `2` | simultaneous runs across all conversations |
| `AGENT_UPLOAD_ARTIFACTS` | `true` | upload files written under `agent/` to the thread |
| `AGENT_SESSIONS_FILE` | `./sessions.json` | thread→session persistence |
| `AGENT_NAME` | `claude-agent` | display name in `!help` / `!status` |

## Repo layout

```
src/slackagent/
  app.py          entry: Bolt AsyncApp + Socket Mode wiring
  config.py       .env → Config (auth modes, allowlist, limits)
  agent_dir.py    loads SYSTEM_PROMPT.md + discovers commands/skills for !help
  sessions.py     thread → Claude session id (JSON file, survives restarts)
  runner.py       ⚠️ the ONLY file touching claude-agent-sdk (version-sensitive)
  slack/
    listeners.py  events → agent turns (dedup, locks, status updates, uploads)
    format.py     markdown → Slack mrkdwn + chunking
  smoke.py        run one turn from the terminal, no Slack
agent/            ← your agent (system prompt, commands, skills, workspace)
manifest.yaml     Slack app manifest (Socket Mode, DM + mentions)
tests/            unit tests: uv run --group dev pytest -q
```

## Run it in Docker (cloud hosting)

The repo ships a container setup for hosting the bot anywhere that runs Docker
(a $5 VPS, Railway, Fly.io, Render, …). Socket Mode is outbound-only, so **no
public URL, ingress, or TLS is needed** — any container with outbound HTTPS works.

```bash
cp .env.example .env          # tokens; on servers use AUTH_MODE=api_key (see below)
docker compose up -d --build
docker compose logs -f        # expect "starting Socket Mode"
```

How state works (the part worth understanding):

- The **agent definition** (system prompt, commands, skills) ships inside the
  image and **replaces** what's on the volume at every start — *deploying a
  new image updates the agent's brain*, and commands/skills you deleted stay
  deleted. Don't hand-edit definition files on the volume; the next boot
  overwrites them.
- **State** (`memory/`, `workspace/`, `sessions.json`, and the Claude CLI's
  conversation transcripts via `CLAUDE_CONFIG_DIR`) lives on the `/data`
  volume and **survives redeploys** — a new image never clobbers team memory.
- Editing `agent/` locally → `docker compose up -d --build` rolls it out.
- The image bakes `agent/memory/` **as it exists at build time** as the
  first-boot seed. If you've been running the bot locally, that's your real
  accumulated memory — build from a clean checkout (or CI) if the image will
  be pushed to a registry.

Server notes:

- **Billing:** use `AUTH_MODE=api_key` + `ANTHROPIC_API_KEY` for
  production/B2B deployments. The subscription OAuth token is a personal-plan
  credential — fine for local dev, wrong instrument for a server.
- **One instance only** — replicas/autoscaling would duplicate every reply.
  Throughput is tuned with `AGENT_MAX_CONCURRENT`, not instances.
- **Local dev still works unchanged** (`uv run slackagent`). To run both, create
  a second Slack app from the same manifest (e.g. `yourbot-dev`) so the two bots
  have separate tokens — two connections to one Slack app = duplicate replies.
- On platforms without compose (Fly/Railway), set the three env vars from
  [docker-compose.yml](docker-compose.yml) (`AGENT_DIR`, `AGENT_SESSIONS_FILE`,
  `CLAUDE_CONFIG_DIR`) and mount a volume at `/data`. The container runs as
  UID 1000 — if your platform mounts volumes root-owned, grant that UID write
  access (or run the container as root and accept the tradeoff).
- The image is ~800MB, dominated by the SDK's bundled Claude Code CLI binary
  (~245MB) and the Python/Debian base; no Node.js is required.
- Images are **single-architecture**: build on the target host (what
  `docker compose up --build` on the server does), or cross-build from a Mac
  with `docker build --platform linux/amd64 .` for an x86 VPS — an arm64 image
  shipped to x86 dies with `exec format error`.

## Keeping it running

A terminal `uv run slackagent` dies with the shell. For a persistent bot:

**macOS (launchd):** edit the paths in
[`deploy/com.example.slackagent.plist`](deploy/com.example.slackagent.plist), then

```bash
cp deploy/com.example.slackagent.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.slackagent.plist
# restart after any .env or agent/ change (no hot reload):
launchctl kickstart -k gui/$(id -u)/com.example.slackagent
```

**Linux (systemd):** see [`deploy/slackagent.service`](deploy/slackagent.service).

> Run only ONE instance — a second copy means two Socket Mode connections and
> duplicate replies.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `401 Invalid authentication` in a run | stale CLI login — set a real `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token`) |
| Costs showing on API billing | `ANTHROPIC_API_KEY` is set — unset it in subscription mode |
| Bot replies twice | two instances running (terminal + service) |
| Bot ignores channel messages | it only handles @mentions and replies in threads it started; check it was invited |
| `!mycommand` says unknown command | file must be `agent/.claude/commands/mycommand.md`; restart the bot |
| Slow first reply | normal — the SDK boots a Claude Code process per turn |
