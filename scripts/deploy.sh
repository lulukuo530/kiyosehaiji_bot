#!/usr/bin/env bash
# 部署 / 重新部署 Cloud Run Job：改完程式後執行 `direnv exec . scripts/deploy.sh`。
# 第一次部署前先跑 scripts/setup.sh。排程不用重建。
set -euo pipefail

export CLOUDSDK_CORE_PROJECT=bakugo-katsuki-666  # 不吃 gcloud 目前的 project 設定
SA=bakugo-katsuki@$CLOUDSDK_CORE_PROJECT.iam.gserviceaccount.com

gcloud run jobs deploy kiyosehaiji --source . --region asia-east1 --quiet \
  --service-account="$SA" \
  --max-retries=1 --task-timeout=300s --memory=512Mi \
  --set-env-vars="TELEGRAM_CHAT_ID=$TELEGRAM_CHAT_ID,STRAVA_CLIENT_ID=$STRAVA_CLIENT_ID" \
  --set-secrets="TELEGRAM_BOT_TOKEN=kiyosehaiji-telegram-bot-token:latest,STRAVA_CLIENT_SECRET=kiyosehaiji-strava-client-secret:latest,STRAVA_REFRESH_TOKEN=kiyosehaiji-strava-refresh-token:latest,GARMIN_API_KEY=garmin-api-key:latest"
