#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
command -v gh >/dev/null || { echo 'Install GitHub CLI first: https://cli.github.com'; exit 1; }
gh auth status >/dev/null 2>&1 || gh auth login
OWNER="$(gh api user --jq .login)"
REPO="${1:-surf-installer}"
if [[ ! "$REPO" =~ ^[A-Za-z0-9._-]+$ ]]; then
  echo 'Use a repository name with only letters, numbers, dots, underscores and hyphens.' >&2
  exit 1
fi
if gh repo view "$OWNER/$REPO" >/dev/null 2>&1; then
  echo "Repository already exists: $OWNER/$REPO. Choose a different new name." >&2
  exit 1
fi
git init -b main
if ! git config user.name >/dev/null; then git config user.name "$OWNER"; fi
if ! git config user.email >/dev/null; then
  USER_ID="$(gh api user --jq .id)"
  git config user.email "$USER_ID+$OWNER@users.noreply.github.com"
fi
git add surf_installer.py build.sh README.md README.txt .gitignore .github test_downloads.py publish-public.sh
git commit -m 'Add Surf Installer with themes and official quick downloads'
gh repo create "$OWNER/$REPO" --public --source=. --remote=origin --push \
  --description 'Plain Tk macOS installer with colour themes and official quick downloads'
echo "Published: https://github.com/$OWNER/$REPO"
