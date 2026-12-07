#!/bin/sh
set -e

OPENCLAW_DIR="/home/node/.openclaw"
CONFIG_TEMPLATE="${OPENCLAW_DIR}/config.template.json"
CONFIG_OUT="${OPENCLAW_DIR}/config.json"
IMAGE_ASSETS="/home/node/.openclaw-image"

# First-boot seed (EFS mount starts empty)
# If running on ECS with an EFS mount, the volume shadows the image directory.
# Seed SOUL.md and skills/ from the image bundle on first boot only.
if [ -d "${IMAGE_ASSETS}" ]; then
  echo "[entrypoint] Seeding static assets from image bundle..."
  # Always overwrite templates and static assets since they come from the image
  AGENT_DIR="${OPENCLAW_DIR}/agents/main/agent"
  mkdir -p "${AGENT_DIR}"
  [ -f "${IMAGE_ASSETS}/config.template.json" ] && \
    cp "${IMAGE_ASSETS}/config.template.json" "${CONFIG_TEMPLATE}"
  [ -f "${IMAGE_ASSETS}/SOUL.md" ] && \
    cp "${IMAGE_ASSETS}/SOUL.md" "${OPENCLAW_DIR}/SOUL.md"
  [ -f "${IMAGE_ASSETS}/SOUL.md" ] && \
    cp "${IMAGE_ASSETS}/SOUL.md" "${AGENT_DIR}/SOUL.md"
  if [ -d "${IMAGE_ASSETS}/skills" ]; then
    # Clean old skills before copying to prevent stale flat .md files on EFS
    rm -rf "${OPENCLAW_DIR}/skills"
    rm -rf "${AGENT_DIR}/skills"
    cp -r "${IMAGE_ASSETS}/skills" "${OPENCLAW_DIR}/"
    cp -r "${IMAGE_ASSETS}/skills" "${AGENT_DIR}/"
  fi
  echo "[entrypoint] Seed complete."
fi

# Initialize openclaw.json
# Always apply the template (agents.list, auth.profiles, model) but preserve
# gateway.auth.token and channels.telegram so Telegram stays paired across restarts.
OPENCLAW_TEMPLATE="${IMAGE_ASSETS:-${OPENCLAW_DIR}}/openclaw.json"
if [ -f "${OPENCLAW_TEMPLATE}" ]; then
  node -e "
    const fs = require('fs');
    const templatePath = '${OPENCLAW_TEMPLATE}';
    const configPath = '${OPENCLAW_DIR}/openclaw.json';
    let config = JSON.parse(fs.readFileSync(templatePath, 'utf8'));
    if (fs.existsSync(configPath) && templatePath !== configPath) {
      try {
        const existing = JSON.parse(fs.readFileSync(configPath, 'utf8'));
        // Preserve auth token to avoid re-pairing on every restart
        if (existing.gateway && existing.gateway.auth) {
          config.gateway = config.gateway || {};
          config.gateway.auth = existing.gateway.auth;
        }
        // Preserve Telegram channel state
        if (existing.channels && existing.channels.telegram) {
          config.channels = config.channels || {};
          config.channels.telegram = existing.channels.telegram;
        }
      } catch (e) { /* first boot, nothing to preserve */ }
    }
    fs.writeFileSync(configPath, JSON.stringify(config, null, 2));
    console.log('[entrypoint] openclaw.json ready.');
  "
fi

# Resolve config template
echo "[entrypoint] Resolving OpenClaw config from environment variables..."

node -e "
  const fs = require('fs');
  let config = fs.readFileSync('${CONFIG_TEMPLATE}', 'utf8');

  // Replace all \${VAR_NAME} placeholders with environment variable values
  config = config.replace(/\\\${([^}]+)}/g, function(match, varName) {
    const val = process.env[varName];
    if (val === undefined || val === '') {
      console.warn('[entrypoint] WARNING: env var ' + varName + ' is not set, leaving placeholder');
      return match;
    }
    return val;
  });

  fs.writeFileSync('${CONFIG_OUT}', config);
  console.log('[entrypoint] config.json written to ${CONFIG_OUT}');
"

# Agent auth profile
# Auto-generate auth-profiles.json so the agent uses Anthropic on first boot.
# Only written if missing; once OpenClaw writes runtime stats we leave it alone.
AUTH_DIR="${OPENCLAW_DIR}/agents/main/agent"
AUTH_FILE="${AUTH_DIR}/auth-profiles.json"

if [ ! -f "${AUTH_FILE}" ]; then
  echo "[entrypoint] Generating agent auth profile for Anthropic..."
  mkdir -p "${AUTH_DIR}"
  node -e "
    const fs = require('fs');
    const profile = {
      version: 1,
      profiles: {
        'anthropic:default': {
          type: 'api_key',
          provider: 'anthropic',
          key: process.env.ANTHROPIC_API_KEY || ''
        }
      },
      lastGood: { anthropic: 'anthropic:default' },
      usageStats: {}
    };
    fs.writeFileSync('${AUTH_FILE}', JSON.stringify(profile, null, 2));
    console.log('[entrypoint] auth-profiles.json written.');
  "
else
  echo "[entrypoint] Agent auth profile already exists, skipping."
fi

echo "[entrypoint] Starting OpenClaw gateway..."
exec node /app/dist/index.js gateway --bind lan
