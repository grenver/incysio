#!/bin/bash
# EC2 user-data: bootstraps a fresh Amazon Linux 2023 instance to run the
# full docker-compose stack (db + backend + frontend).
#
# Assumes:
#   - Instance has an IAM role attached with bedrock:InvokeModel permission
#     (so MODEL_PROVIDER=bedrock works with no static keys on the box).
#   - REPO_URL below is set correctly, and repo is public or the instance
#     has git credentials configured another way.
#   - Security group allows inbound 80 (frontend) and optionally 8000
#     (backend API, for direct debugging).
#
# Customize env vars in /opt/postop/.env after first boot, then:
#   cd /opt/postop && docker compose up -d --build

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
