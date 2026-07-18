# Container image for the Slack agent.
#
#   docker build -t slackagent .
#   docker compose up -d          # see docker-compose.yml (volume + env wiring)
#
# The claude-agent-sdk wheel bundles the Claude Code CLI as a native binary
# (manylinux wheels exist for amd64 + arm64), so no Node.js is needed.
# Images are single-arch: build on the target host, or cross-build with
# `docker build --platform linux/amd64 ...` when your server's CPU differs.
# Run exactly ONE instance per Slack app — two Socket Mode connections mean
# duplicate replies.

FROM ghcr.io/astral-sh/uv:0.11-python3.12-trixie-slim

# tini: the SDK spawns a CLI subprocess per turn; a real PID 1 reaps zombies.
# git + ca-certificates: commonly needed by agent Bash/web tools.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tini git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Don't bake uv's package cache (~290MB) into image layers.
ENV UV_NO_CACHE=1

# Non-root from the start: files are COPY'd with the right owner, so no
# whole-tree chown layer (which would duplicate the ~290MB venv in the image).
# /data is the conventional volume mountpoint for persistent state; creating
# it here gives Docker named volumes the right ownership on first use.
RUN useradd -m -u 1000 agent \
    && mkdir -p /data /app \
    && chown agent:agent /data /app
USER agent
WORKDIR /app

# Install dependencies first so code edits don't bust this (large) layer —
# it includes the ~80MB SDK wheel with the bundled CLI binary.
COPY --chown=agent:agent pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Now the app + the default agent definition.
COPY --chown=agent:agent . .
RUN uv sync --frozen --no-dev

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

ENTRYPOINT ["/usr/bin/tini", "--", "/app/deploy/docker-entrypoint.sh"]
CMD ["slackagent"]
