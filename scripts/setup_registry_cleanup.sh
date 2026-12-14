#!/usr/bin/env bash
# 一次性：Artifact Registry 只保留每個映像最近 3 個版本，避免舊映像累積產生儲存費。
# 在 Cloud Shell 執行：bash scripts/setup_registry_cleanup.sh（可重複執行）
# 注意：cloud-run-source-deploy 跟 kacchan_umibot 共用，兩邊都會套用。
set -euo pipefail

export CLOUDSDK_CORE_PROJECT=bakugo-katsuki-666
REPO=cloud-run-source-deploy
REGION=asia-east1
POLICY=$(mktemp)
trap 'rm -f "$POLICY"' EXIT

# Keep 優先於 Delete：超過 1 天的舊版本刪掉，但每個映像最近 3 個一定保留
cat >"$POLICY" <<'JSON'
[
  {"name": "keep-recent-3", "action": {"type": "Keep"}, "mostRecentVersions": {"keepCount": 3}},
  {"name": "delete-older", "action": {"type": "Delete"}, "condition": {"tagState": "ANY", "olderThan": "1d"}}
]
JSON

gcloud artifacts repositories set-cleanup-policies "$REPO" --location="$REGION" \
  --policy="$POLICY" --no-dry-run
gcloud artifacts repositories list-cleanup-policies "$REPO" --location="$REGION"
echo "完成：清理規則約一天內開始生效。"
