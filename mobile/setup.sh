#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "단단 PRO 전용 Firebase 프로젝트에만 배포하세요. 기존 Hosting 및 Firestore 규칙을 교체합니다."
read -rp "프로젝트 ID: " project
[[ "$project" =~ ^[a-z][a-z0-9-]{4,28}[a-z0-9]$ ]] || exit 1
read -rp "본인 Google 이메일: " owner
[[ "$owner" =~ ^[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]+$ ]] || exit 1
read -rp "웹 푸시 인증서 공개 키 (VAPID): " vapid
[[ "$vapid" =~ ^B[A-Za-z0-9_-]{86}$ ]] || { echo '87자 공개 키를 확인하세요.'; exit 1; }
read -rp "Blaze에서 비용이 발생할 수 있습니다. 전용 프로젝트에 배포하려면 프로젝트 ID를 다시 입력하세요: " confirm
[[ "$confirm" == "$project" ]] || exit 1
umask 077
printf 'OWNER_EMAIL=%s\n' "$owner" > "functions/.env.$project"
printf '{"vapid":"%s"}\n' "$vapid" > public/config.json
(cd functions && npm ci && npm test)
cli=(npx --yes firebase-tools@14)
"${cli[@]}" login --no-localhost
"${cli[@]}" deploy --only firestore:rules,functions:dandanApi,functions:dandanMonitor,hosting --project "$project"
echo "갤럭시 Chrome에서 https://$project.web.app 을 여세요."
