# OpenClaw on AWS ECS Fargate - Deployment Guide

## Architecture

- **ECS Fargate** task running the OpenClaw container (Telegram bot)
- **EFS** (Elastic File System) for persistent state (pairing, config, skills)
- **ECR** for Docker image storage
- **CodeBuild** triggered via `scripts/build.sh` to build and push images
- **CDK (Python)** for all infrastructure as code

## Troubleshooting Notes

### 1. EFS Mount "Access Denied" (Exit Code 32)

- **Cause:** `grant_read_write()` creates a file system policy requiring IAM auth, but the volume config didn't enable IAM
- **Fix:** Added `authorization_config` with `iam='ENABLED'` to `EfsVolumeConfiguration`

### 2. File Permission Denied on EFS (Exit Code 1)

- **Cause:** EFS root owned by root, container runs as `node` (UID 1000)
- **Fix:** Added EFS Access Point with `posix_user` and `create_acl` set to UID/GID 1000

### 3. OOM Kill (Exit Code 137)

- **Cause:** Container exceeded 2048 MB memory limit
- **Fix:** Increased `memory_limit_mib` from 2048 to 4096

### 4. Health Check Failures (Exit Code 137)

- **Cause:** Gateway startup (~20s) exceeded the health check window
- **Fix:** Updated health check: `start_period=120s`, `interval=60s`, `timeout=10s`, `retries=5`, plus `health_check_grace_period=300s` on the service

### 5. Custom Skills Not Loading

- **Cause 1:** Tried adding skills to `openclaw.json` as an array (invalid format)
- **Cause 2:** Tried as an object (only accepts built-in skill names)
- **Fix:** Restructured skills from flat `.md` files to `skills/<name>/SKILL.md` folder convention (OpenClaw auto-detects this)

### 6. Stale Skills on EFS

- **Cause:** Old flat `.md` files persisted on EFS across deployments
- **Fix:** Updated `entrypoint.sh` to `rm -rf` the skills directory before copying fresh ones from the image

### 7. Telegram Bot Freezing / Not Responding

- **Cause 1:** Local Docker container + ECS task both polling Telegram with the same bot token (`getUpdates` conflict)
- **Fix:** Stop the local container before running on ECS
- **Cause 2:** Auto-scaling schedule killed the task at 2:00 AM UTC
- **Cause 3:** Anthropic API usage limit reached; check limits at console.anthropic.com

### 8. ECS Exec Not Working

- **Cause:** Task role missing SSM permissions
- **Fix:** Added `ssmmessages:*` policy to the task role and enabled `execute-command` on the service

### 9. CDK Bootstrap Broken

- **Cause:** Orphaned S3 bucket and IAM role from a previous CDKToolkit stack
- **Fix:** Manually deleted the orphaned S3 bucket and IAM role, then re-bootstrapped with `cdk bootstrap`

## Key Files Modified

| File | Changes |
|------|---------|
| `stacks/openclaw_stack.py` | EFS Access Point, IAM auth, memory increase, health check tuning, SSM permissions, service grace period |
| `openclaw/entrypoint.sh` | Skills seeding to agent dir, clean old skills before copy |
| `openclaw/skills/` | Restructured from flat `.md` to `<name>/SKILL.md` folders |

## Deployment Commands

### Deploy infrastructure (CDK)

```cmd
cdk deploy AgarthaOpenClaw --require-approval never
```

### Build and push Docker image (CodeBuild)

```cmd
bash scripts/build.sh
```

### Force new ECS deployment

```cmd
aws ecs update-service --cluster agartha-openclaw --service agartha-openclaw --desired-count 1 --force-new-deployment
```

### Check task status

```cmd
aws ecs describe-tasks --cluster agartha-openclaw --tasks <TASK_ARN> --query "tasks[0].{status: lastStatus, health: healthStatus, started: startedAt}"
```

### View logs

```cmd
aws logs tail /agartha/agartha-openclaw --since 10m
```

## Pairing Approval (via ECS Exec)

Open an interactive shell into the container:

```powershell
$TASK_ARN = aws ecs list-tasks --cluster agartha-openclaw --service agartha-openclaw --query 'taskArns[0]' --output text; aws ecs execute-command --cluster agartha-openclaw --task $TASK_ARN --container openclaw --interactive --command "/bin/sh"
```

Then approve the pairing code:

```sh
openclaw pairing approve telegram <CODE>
```

Or as a single command:

```powershell
$TASK_ARN = aws ecs list-tasks --cluster agartha-openclaw --service agartha-openclaw --query 'taskArns[0]' --output text; aws ecs execute-command --cluster agartha-openclaw --task $TASK_ARN --container openclaw --interactive --command "openclaw pairing approve telegram <CODE>"
```

## Important Notes

- **Never run two instances** of the bot with the same Telegram token (local + ECS); it causes a `getUpdates` conflict.
- **Pairing codes expire quickly**: shell into the container first, then request the code on Telegram and approve immediately.
- **EFS persists across deployments**: the entrypoint cleans and re-copies skills on every boot to avoid stale files.
- **Auto-scaling schedule**: check `stacks/openclaw_stack.py` for scale-down times that may stop the task.
- **CDK bootstrap**: if broken, manually delete orphaned S3 buckets and IAM roles before re-bootstrapping.
