#!/bin/bash
# EC2 user-data: bootstraps a fresh Amazon Linux 2023 instance to run the
# full docker-compose stack (db + backend + frontend).
#
# Assumes:
#   - Instance has an IAM role attached with the bedrock:InvokeModel
#     permission -- that's the only Bedrock action bedrock.py calls
#     (synchronous InvokeModel, no streaming), so it's necessary and
#     currently sufficient. If S3 photo storage or CloudWatch logging are
#     added later (see docs/TECHNICAL_DOCUMENTATION.md Future Enhancements), the
#     role will need s3:PutObject/GetObject and/or logs:PutLogEvents too --
#     revisit this comment then.
#   - REPO_URL below is set correctly, and repo is public or the instance
#     has git credentials configured another way.
#   - Security group allows inbound 80 (frontend, matches docker-compose.yml's
#     "80:80" mapping) and optionally 8000 (backend API, for direct debugging).
#
# Customize env vars in /opt/postop/.env after first boot, then:
#   cd /opt/postop && docker compose up -d --build

# NOTE: this script has been reviewed line-by-line against the repo but not
# run against a real EC2 box (no AWS access yet). The `dnf install docker`
# package availability and the docker-compose CLI-plugin release URL are the
# two steps most likely to only fail on real Amazon Linux 2023 -- worth a
# dry run on an actual instance before relying on this for the demo.
set -euxo pipefail

dnf update -y
dnf install -y docker git

systemctl enable --now docker
usermod -aG docker ec2-user

# docker compose v2 plugin
mkdir -p /usr/local/lib/docker/cli-plugins
curl -SL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64 \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
chmod +x /usr/local/lib/docker/cli-plugins/docker-compose

REPO_URL="https://github.com/InteronHackathon2026/Team-03.git"
INSTALL_DIR="/opt/postop"

git clone "$REPO_URL" "$INSTALL_DIR"
cd "$INSTALL_DIR"

# .env is NOT committed -- create it here with real values before first run,
# or edit it on the box after boot. MODEL_PROVIDER=mock is the safe default
# until AWS credentials/model access are confirmed.
cat > .env <<'EOF'
MODEL_PROVIDER=mock
AWS_REGION=us-east-2
BEDROCK_MODEL_ID=us.anthropic.claude-haiku-4-5-20251001-v1:0
EOF

docker compose up -d --build
