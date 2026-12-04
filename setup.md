# Setup

This repo is now a multi-cloud monorepo. Use the root `.env.example` and cloud-specific setup guides.

1. Copy env: `cp .env.example .env`
2. Pick provider: `CLOUD_PROVIDER=azure|aws|gcp`
3. Follow cloud setup:
   - [Azure setup](cloud/azure/docs/setup.md)
   - [AWS setup](cloud/aws/docs/setup.md)
   - [GCP setup](cloud/gcp/docs/setup.md)
4. Start shared control plane/UI: see [README.md](README.md)

Each cloud is self-contained under `cloud/<provider>/`. See [cloud/README.md](cloud/README.md) for the index of cloud READMEs, scripts, docs, and infrastructure.
