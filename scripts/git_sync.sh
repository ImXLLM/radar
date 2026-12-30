#!/usr/bin/env bash
# KAIROS-SOLO // SECURE REPOSITORY SYNCHRONIZATION SCRIPT
# Pushes clean codebase to https://github.com/ImXLLM/radar.git
# Sanitizes remote origin immediately after push to eliminate credential leaks.

set -euo pipefail

GITHUB_TOKEN="${GITHUB_TOKEN:-}"

if [ -z "${GITHUB_TOKEN}" ]; then
    echo "[!] ERROR: GITHUB_TOKEN environment variable is not set." >&2
    exit 1
fi

REPO_URL="github.com/ImXLLM/radar.git"
CLEAN_REMOTE="https://${REPO_URL}"
AUTH_REMOTE="https://${GITHUB_TOKEN}@${REPO_URL}"

echo "[*] Initializing Git repository & setting identity..."
git init -b main 2>/dev/null || git checkout -b main 2>/dev/null || true
git config user.name "ImXLLM"
git config user.email "commander@kairos"

echo "[*] Staging files adhering to hardened .gitignore..."
git add .

COMMIT_MSG="${1:-feat(rl,meme): KAIROS-SOLO v0.2.0-ALPHA cabal hunter and reinforcement learning engine}"

if git diff-index --quiet HEAD -- 2>/dev/null; then
    echo "[*] No working tree changes to commit."
else
    echo "[*] Creating commit: ${COMMIT_MSG}..."
    git commit -m "${COMMIT_MSG}"
fi

echo "[*] Binding remote origin..."
git remote remove origin 2>/dev/null || true
git remote add origin "${AUTH_REMOTE}"

echo "[*] Pushing to remote repository (branch: main)..."
# Suppress token printing in bash trace
git push -u origin main --force 2>/dev/null || git push -u origin main --force

echo "[*] Sanitizing remote origin to remove credentials..."
git remote set-url origin "${CLEAN_REMOTE}"

echo "[OK] SYNCHRONIZATION COMPLETE. Remote origin sanitized: $(git remote get-url origin)"
