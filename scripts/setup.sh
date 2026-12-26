#!/usr/bin/env bash
# 一次性：建立 Secret Manager 的 secret 與 Cloud Scheduler 排程。
# 用法：`direnv exec . scripts/setup.sh`（需要 .envrc 的變數），之後再跑 scripts/deploy.sh。
# garmin-api-key 沿用 umibot 已建立的 secret。
set -euo pipefail

PROJECT=bakugo-katsuki-666
export CLOUDSDK_CORE_PROJECT=$PROJECT  # 不吃 gcloud 目前的 project 設定
REGION=asia-east1
SA=kiyose-haiji@$PROJECT.iam.gserviceaccount.com
JOB=kiyosehaiji

secret() { # secret <名稱> <值>
  printf %s "$2" | gcloud secrets create "$1" --data-file=- --replication-policy=automatic
  gcloud secrets add-iam-policy-binding "$1" --member="serviceAccount:$SA" \
    --role=roles/secretmanager.secretAccessor >/dev/null
}

schedule() { # schedule <名稱> <cron> <容器 args 的 JSON>
  gcloud scheduler jobs create http "$1" --location=$REGION --schedule="$2" \
    --time-zone=Asia/Taipei --http-method=POST \
    --uri="https://run.googleapis.com/v2/projects/$PROJECT/locations/$REGION/jobs/$JOB:run" \
    --oauth-service-account-email=$SA \
    --oauth-token-scope=https://www.googleapis.com/auth/cloud-platform \
    --headers=Content-Type=application/json \
    --message-body="{\"overrides\":{\"containerOverrides\":[{\"args\":$3}]}}"
}

secret kiyosehaiji-telegram-bot-token "$TELEGRAM_BOT_TOKEN"
secret kiyosehaiji-strava-client-secret "$STRAVA_CLIENT_SECRET"
secret kiyosehaiji-strava-refresh-token "$STRAVA_REFRESH_TOKEN"

# 每天 09:56、21:56（避開整點 Garmin 常回 504）：過去 12 小時的跑步分析；週日 21:56 另外附本週總結與下週建議（由程式判斷）
schedule kiyosehaiji-run "56 9,21 * * *" '["auto"]'
