#!/bin/bash
# ── UPMP Server Setup Script ──────────────────────────────────────────────────
# Run once on a fresh Ubuntu 22.04 / 24.04 VPS
# Usage: bash scripts/server_setup.sh
set -e

echo "==> Updating system..."
sudo apt-get update && sudo apt-get upgrade -y

echo "==> Installing Docker..."
sudo apt-get install -y ca-certificates curl gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | \
  sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin

# Allow current user to run docker without sudo
sudo usermod -aG docker $USER

echo "==> Installing Certbot (SSL)..."
sudo apt-get install -y certbot

echo "==> Creating app directory..."
sudo mkdir -p /opt/upmp
sudo chown $USER:$USER /opt/upmp

echo "==> Creating SSL directory..."
mkdir -p /opt/upmp/ssl

echo "==> Creating uploads directory..."
mkdir -p /opt/upmp/uploads

echo "==> Setting up firewall..."
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw --force enable

echo ""
echo "✅ Server setup complete!"
echo ""
echo "Next steps:"
echo "  1. Clone your repo:  git clone <repo-url> /opt/upmp"
echo "  2. Copy env file:    cp .env.production.example .env && nano .env"
echo "  3. Get SSL cert:     sudo certbot certonly --standalone -d yourdomain.com"
echo "  4. Copy SSL certs:   sudo cp /etc/letsencrypt/live/yourdomain.com/fullchain.pem /opt/upmp/ssl/"
echo "                       sudo cp /etc/letsencrypt/live/yourdomain.com/privkey.pem /opt/upmp/ssl/"
echo "  5. Start services:   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build"
echo "  6. Run migrations:   docker compose exec api alembic upgrade head"
echo "  7. Seed data:        docker compose exec api python script.py"
