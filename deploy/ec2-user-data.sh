#!/bin/bash
# EC2 user-data: bootstraps a fresh Ubuntu 22.04 LTS instance to run the
# full docker-compose stack (db + backend + frontend).
#
# Assumes:
#   - Instance has the HackathonEC2BedrockRole IAM instance role attached,
#     granting bedrock:InvokeModel on the Claude Haiku 4.5 inference-profile
#     ARN -- that's the only Bedrock action bedrock.py calls (synchronous
#     InvokeModel, no streaming), so it's necessary and currently sufficient.
#     No static AWS keys are needed on the instance; boto3 picks up the role
#     automatically via the instance metadata service. If S3 photo storage or
#     CloudWatch logging are added later (see docs/TECHNICAL_DOCUMENTATION.md
#     Future Enhancements), the role will need s3:PutObject/GetObject and/or
#     logs:PutLogEvents too -- revisit this comment then.
#   - REPO_URL below is set correctly, and repo is public or the instance
#     has git credentials configured another way.
#   - Instance is launched into the existing "Hackathon-Team03-SG" security
#     group (organizer-provided -- do not create a new one), which allows
#     inbound 80 (frontend, matches docker-compose.yml's "80:80" mapping)
#     from the internet and 22 (SSH) restricted to the team's IP. Port 8000
#     (backend API, direct debugging) is not open in that group by default;
#     add it there if needed rather than in this script.
#
# Customize env vars in /opt/postop/.env after first boot, then:
#   cd /opt/postop && docker compose up -d --build

# NOTE: this script has been reviewed line-by-line against the repo but not
# yet run against a real EC2 box. Launching is a manual step done separately
# once the key pair file is available -- this script only prepares the box
# once it boots.
set -euxo pipefail

export DEBIAN_FRONTEND=noninteractive
apt-get update -y
# docker.io from Ubuntu 22.04's default repos is recent enough (Docker
# Engine 20.10+) to work with the manually-installed Compose v2 CLI plugin
# below -- no need for Docker's official apt repo just for this.
apt-get install -y docker.io git

systemctl enable --now docker
usermod -aG docker ubuntu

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
# or edit it on the box after boot. MODEL_PROVIDER=bedrock is safe on this
# instance specifically because HackathonEC2BedrockRole supplies InvokeModel
# access via the instance role -- no AWS keys to mount or configure, unlike
# local dev/testing (see README's "Running with AWS Bedrock" section, which
# mounts ~/.aws for that case).
cat > .env <<'EOF'
MODEL_PROVIDER=bedrock
AWS_REGION=us-east-2
BEDROCK_MODEL_ID=us.anthropic.claude-haiku-4-5-20251001-v1:0
EOF

docker compose up -d --build
