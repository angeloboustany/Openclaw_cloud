#!/bin/bash
# scripts/build.sh
# Packages openclaw/ and triggers an AWS CodeBuild build.
# Run this instead of 'docker build && docker push'; the build happens in AWS.
#
# Prerequisites:
#   - AWS CLI configured (aws configure)
#   - AgarthaBuild stack deployed (cdk deploy AgarthaBuild)
#   - An S3 bucket available for the source zip (uses the existing lambda-packages bucket)

set -euo pipefail

REGION="us-east-1"
PROJECT_NAME="agartha-openclaw-build"
SOURCE_BUCKET="agartha-lambda-packages"   # from S3Stack
SOURCE_KEY="builds/openclaw-source.zip"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "==> Packaging openclaw/ source..."
cd "$REPO_ROOT/openclaw"
zip -r /tmp/openclaw-source.zip . -x "*.pyc" -x "__pycache__/*" -x ".DS_Store"

echo "==> Uploading source to s3://$SOURCE_BUCKET/$SOURCE_KEY ..."
aws s3 cp /tmp/openclaw-source.zip "s3://$SOURCE_BUCKET/$SOURCE_KEY" --region "$REGION"

echo "==> Starting CodeBuild project: $PROJECT_NAME ..."
BUILD_ID=$(aws codebuild start-build \
  --project-name "$PROJECT_NAME" \
  --region "$REGION" \
  --query 'build.id' \
  --output text)

echo "==> Build started: $BUILD_ID"
echo "==> Watch logs:"
echo "    https://console.aws.amazon.com/codesuite/codebuild/projects/$PROJECT_NAME/build/$BUILD_ID/log?region=$REGION"
echo ""
echo "==> Or tail logs with:"
echo "    aws logs tail /agartha/codebuild/openclaw --follow --region $REGION"
