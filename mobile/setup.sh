#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
owner=$(gcloud config get-value account 2>/dev/null)
[[ "$owner" =~ ^[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+$ ]] || { echo 'Cloud Shell Google 로그인이 필요합니다.'; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R public firebase.json firestore.rules "$work/"
cd "$work"
sed -i "s/REPLACE_OWNER/$owner/g" firestore.rules
echo "Dandan PRO Spark · $owner"
if command -v firebase >/dev/null; then cli=(firebase); else cli=(npx --yes firebase-tools@15); fi
"${cli[@]}" deploy --only firestore:rules,hosting --project dandan-pro --non-interactive
