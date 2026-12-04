#!/usr/bin/env python3
from __future__ import annotations
import json, os, sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
env = root / '.env'
if not env.exists():
    print('Missing .env. Copy .env.example and configure it.')
    sys.exit(1)
vals = {}
for line in env.read_text().splitlines():
    line = line.strip()
    if not line or line.startswith('#') or '=' not in line:
        continue
    k,v = line.split('=',1)
    k=k.strip(); v=v.strip()
    # strip inline comments for unquoted simple values
    if ' #' in v and not (v.startswith('"') or v.startswith("'")):
        v = v.split(' #',1)[0].strip()
    vals[k] = v
provider = vals.get('CLOUD_PROVIDER','azure').lower()
required = {
    'azure': ['AZURE_FOUNDRY_PROJECT_ENDPOINT'],
    'aws': ['AWS_REGION'],
    'gcp': ['GCP_PROJECT_ID','GCP_VERTEX_MODEL'],
}
missing = [k for k in required.get(provider,[]) if not vals.get(k)]
if provider == 'aws':
    has_agent = bool(vals.get('AWS_BEDROCK_AGENT_ID') and vals.get('AWS_BEDROCK_AGENT_ALIAS_ID'))
    has_model = bool(vals.get('AWS_BEDROCK_MODEL_ID'))
    if not has_agent and not has_model:
        missing.append('AWS_BEDROCK_AGENT_ID+AWS_BEDROCK_AGENT_ALIAS_ID or AWS_BEDROCK_MODEL_ID')
print(json.dumps({'provider':provider,'missing':missing,'ok':not missing}, indent=2))
sys.exit(0 if not missing else 2)
