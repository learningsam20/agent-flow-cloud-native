#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$ROOT"
python3 scripts/common/validate-env.py
echo "AWS env looks structurally valid. Provision tables with cloud/aws/scripts/provision-free-tier.sh and deploy the Lambda + Standard state machines with cloud/aws/scripts/deploy-lambda-sfn.sh. AWS workflows do not require a public HTTPS control plane."
