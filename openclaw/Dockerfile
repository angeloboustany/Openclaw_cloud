FROM ghcr.io/openclaw/openclaw:latest

USER root

# Ensure .openclaw and all subdirs are writable by the node user (UID 1000).
# The base image may pre-create this directory as root, which blocks OpenClaw
# extensions (e.g. qqbot) from creating subdirs at runtime.
RUN mkdir -p /home/node/.openclaw \
    && chown -R node:node /home/node/.openclaw \
    && chmod -R 755 /home/node/.openclaw

# Store static assets in a separate bundle dir.
# When running locally (no EFS mount), entrypoint reads directly from .openclaw/.
# When running on ECS (EFS mounts over .openclaw/), entrypoint seeds from this
# bundle on first boot so the EFS volume gets the files without overwriting
# any state OpenClaw has already written (auth tokens, device pairings, etc).
RUN mkdir -p /home/node/.openclaw-image && chown -R node:node /home/node/.openclaw-image

COPY --chown=node:node openclaw.json /home/node/.openclaw-image/openclaw.json
COPY --chown=node:node config.json /home/node/.openclaw-image/config.template.json
COPY --chown=node:node SOUL.md /home/node/.openclaw-image/SOUL.md
COPY --chown=node:node skills/ /home/node/.openclaw-image/skills/

# Also copy directly into .openclaw/ for local Docker runs (no EFS, no seeding needed)
COPY --chown=node:node openclaw.json /home/node/.openclaw/openclaw.json
COPY --chown=node:node config.json /home/node/.openclaw/config.template.json
COPY --chown=node:node SOUL.md /home/node/.openclaw/SOUL.md
COPY --chown=node:node skills/ /home/node/.openclaw/skills/

# Entrypoint: resolves config template -> config.json, then starts the gateway
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

USER node

EXPOSE 18789

ENTRYPOINT ["/entrypoint.sh"]
