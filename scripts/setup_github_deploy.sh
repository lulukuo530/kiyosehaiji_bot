#!/usr/bin/env bash
# 一次性：讓 GitHub Actions 用 Workload Identity 部署（不產生金鑰檔）。
# 在 Cloud Shell 執行：bash scripts/setup_github_deploy.sh
# 可重複執行；已存在的資源會略過。最後印出的兩行設定成 GitHub repo 的 Variables。
set -euo pipefail

PROJECT=bakugo-katsuki-666
export CLOUDSDK_CORE_PROJECT=$PROJECT
REPO=lulukuo530/kiyosehaiji_bot
POOL=kiyosehaiji-github
PROVIDER=github
DEPLOYER=kiyosehaiji-deployer
DEPLOY_SA=$DEPLOYER@$PROJECT.iam.gserviceaccount.com
RUNTIME_SA=kiyose-haiji@$PROJECT.iam.gserviceaccount.com
NUMBER=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
BUILD_SA=$NUMBER-compute@developer.gserviceaccount.com  # Cloud Build 預設用的 SA

gcloud services enable iamcredentials.googleapis.com sts.googleapis.com

gcloud iam service-accounts describe "$DEPLOY_SA" >/dev/null 2>&1 ||
  gcloud iam service-accounts create "$DEPLOYER" --display-name="kiyosehaiji GitHub deploy"

# 部署 --source 需要的最小權限
for role in roles/run.sourceDeveloper roles/serviceusage.serviceUsageConsumer; do
  gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$DEPLOY_SA" \
    --role="$role" --condition=None >/dev/null
done
for sa in "$RUNTIME_SA" "$BUILD_SA"; do # 允許以這兩個 SA 執行 job 與建置
  gcloud iam service-accounts add-iam-policy-binding "$sa" --member="serviceAccount:$DEPLOY_SA" \
    --role=roles/iam.serviceAccountUser >/dev/null
done

gcloud iam workload-identity-pools describe "$POOL" --location=global >/dev/null 2>&1 ||
  gcloud iam workload-identity-pools create "$POOL" --location=global \
    --display-name="kiyosehaiji GitHub"

# 只信任這個 repo 的 main 分支
gcloud iam workload-identity-pools providers describe "$PROVIDER" --location=global \
  --workload-identity-pool="$POOL" >/dev/null 2>&1 ||
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --location=global \
    --workload-identity-pool="$POOL" --issuer-uri=https://token.actions.githubusercontent.com \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
    --attribute-condition="assertion.repository=='$REPO' && assertion.ref=='refs/heads/main'"

# 剛建立的 service account 要一點時間才能設定權限，失敗就等 15 秒重試
for i in 1 2 3 4 5 6 7 8; do
  gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" \
    --role=roles/iam.workloadIdentityUser \
    --member="principalSet://iam.googleapis.com/projects/$NUMBER/locations/global/workloadIdentityPools/$POOL/attribute.repository/$REPO" \
    >/dev/null && break
  [ "$i" = 8 ] && exit 1
  echo "service account 還在建立中，15 秒後重試（$i/8）"
  sleep 15
done

echo
echo "完成。把下面兩行貼給 Claude，或設定成 GitHub repo 的 Variables："
echo "WIF_PROVIDER=projects/$NUMBER/locations/global/workloadIdentityPools/$POOL/providers/$PROVIDER"
echo "DEPLOY_SA=$DEPLOY_SA"
