# kiyosehaiji_bot

讀取 Garmin Connect 與 Strava 的跑步資料，用 Telegram 傳送訓練分析。目標：2027/05/22 星光馬拉松半馬（21k，週六晚上），2027/01/03 新年 10.5k、2027/04/10 10k 兩場比賽都輕鬆跑完、當長跑。

## 訊息

| 訊息 | 時間（Asia/Taipei） | 指令 |
|---|---|---|
| 單次跑步分析（過去 12 小時內結束的跑步） | 每天 09:56、21:56（避開整點，Garmin 整點常回 504） | `python -m kiyosehaiji run` |
| 本週總結與下週建議 | 每週日 21:56（接在單次分析之後） | `python -m kiyosehaiji weekly` |

排程只有一個（`kiyosehaiji-run`，args 為 `auto`），由程式判斷週日 21:00 之後才加發週總結，以節省 Cloud Scheduler 免費的 3 個額度。

- Garmin 為主要資料來源，Strava 補漏並提供跑鞋累積里程（達 700 km 的 80% 才提醒）。
- 週目標依下方「訓練計畫」，每週 3 次：長跑 = 近 2 週最長 + 1 km（8～21 km；更早的長跑不算，避免久沒跑長還直接加）；平日 2 次隨長跑加長（長跑 <12 km 時 4 km、<15 km 時 5 km，之後 6 km）；週量 = 兩者相加，高峰約 33 km。從 2026-12-07 起每 4 週一次降量週（長跑退回約七成），之後從降量前的距離接著加；比賽週（2027/01/03 新年 10.5k、04/10 10k）以比賽當長跑，輕鬆跑完；比賽是近期最長的話，比賽後一週長跑維持比賽距離，再下週接著加；賽前 3 週（5 月初）長跑 21 km，賽前 2 週維持跑量（長跑約 17 km），賽前 1 週減量（長跑約 13 km），比賽週平日 2 × 3 km。週總結在實際週量超過目標 15% 以上時警告。
- 單次分析：輕鬆跑心率超過 135 提醒「超過就走」；前 8 週跑出較高強度會提醒不練速度；8 km 以上提醒跑走；結尾附上半馬目標與剩餘週數。
- 週總結：比較輕鬆跑配速（同樣心率下變快 = 越跑越快）；下週建議列出 2 次平日 4～6 km + 1 次長跑、重訓，第 9 週起加入加速跑。
- 門檻（輕鬆跑心率、Zone 4 以上占比、長跑目標等）都在 `kiyosehaiji/report.py` 最上方。
- 簡單版：排程執行時若手錶尚未同步，該次跑步不會補發。

## 訓練計畫

目標：**完整、舒服、輕鬆地跑完半馬**，並且越跑越快。

### 起點（2026-12）

- 每週約 10 km，最長一次 10.16 km（2026-11-01）。離 21 km 還差一倍，但已跑過 10 km，不用從零開始。
- 今年最快 5K 為 34:58（2026-12-01，Strava）。以此粗估，舒服跑完半馬約 2:40～2:55，僅供參考。報名前確認關門時間（很多半馬是 3 小時）。
- VO2max（Garmin）45。

### 做法：到 2027/05/22，約 22 週

| 項目 | 做法 |
|---|---|
| 頻率 | 每週 3 次，間隔至少一天 |
| 兩次平日跑 | 4～6 km，全部輕鬆跑 |
| 一次長跑 | 從 8～10 km 開始，每週加 1～2 km；每 3～4 週退一週（退回約前一週的七成） |
| 長跑目標 | 3 月中到 18 km；5 月初（賽前 3 週）跑一次 21 km，確認自己跑得完 |
| 每週總量 | 從約 16 km 慢慢到 30～33 km |
| 心率 | 輕鬆跑平均心率壓在 135 以下（Garmin Zone 2 為 111～129），超過就走 |
| 跑走 | 長跑可以每 8～10 分鐘走 1 分鐘，比較舒服，也不影響完賽 |
| 重訓 | 維持每週 1～2 次，對跑步穩定與受傷預防很有幫助 |
| 比賽前 | 5 月第 1 週維持跑量（長跑約 17 km），第 2 週減量（長跑約 13 km），比賽週只跑 2 次 3 km |

### 怎麼越跑越快

- 前 8 週不練速度，只把量和頻率穩住。進步會出現在「同樣心率下配速變快」，這是主要追蹤的指標。
- 量穩了之後，每週加 1 次短加速跑：輕鬆跑尾段做 4～6 次、每次 20 秒的加速，中間慢走或慢跑休息。
- 不要把平日輕鬆跑變成中等強度，這是加量時最常受傷或撐不住的原因。

### 錶面集印（IRODORI 驛傳錶面，2027 年）

目標：47 縣印與 5 枚季節特別印全部拿到。

- 每週（週一 00:00 歸零）手錶存檔的跑步滿 21.7 km 就蓋一縣；走路不算。
- 季節特別週：櫻 3/29–4/4、富士 6/28–7/4、月見 9/13–9/19、紅葉 11/8–11/14、聖夜 12/20–12/26。跑滿 21.7 km 拿特別印，並補回最早漏掉的一縣，所以一年最多可以漏 5 週。
- bot 的做法：
  - 特別週的前一個週日，週建議會先提醒；特別週當週每次跑完都會顯示「還差多少 km」。
  - 2027 年起，每週總結都會顯示這週有沒有蓋到縣印。
  - 特別週、上週已跑到 24 km 以上的降量週或賽前減量週、目標只差 3 km 內就到 22 km 的週：平日輕鬆跑加長（以 0.5 km 為單位），讓週量補到 22 km，長跑距離不變。
- 比賽後一週不套用「只差 3 km 補到 22 km」。
- 1 月跑量還在往上加，照計畫大約會漏 3 週（12/28 比賽週、1/4 比賽後一週、1/25 降量週）。不為了蓋章硬拉跑量，靠之後的特別週補回；所以 2 月以後的週要盡量都跑滿。

### 解讀數據時的注意事項

- **天氣**：台灣濕熱天（例：2026-12-07，24°C、濕度 87%）同樣心率的配速會比東京冬天（7～14°C）慢 1 分鐘以上，屬正常；看心率，不看配速。
- **心率漂移**：配速不變、心率一路上升（例：12-07 第 1 公里 128 → 最後 149）。前 2 公里刻意最慢、上坡用走的。
- **其他運動也算負荷**：羽球（一次約 2.5 小時）、重訓會出現在 Strava。羽球隔天安排短的輕鬆跑或休息，不要排長跑。

## 本機執行

```
cp .envrc.example .envrc   # 填入變數後 direnv allow
uv sync
uv run python -m kiyosehaiji --dry-run                          # 只印出，不發送
uv run python -m kiyosehaiji run --dry-run --now=2026-12-01T20:00
uv run pytest
```

`--now=YYYY-MM-DD[THH:MM]` 可假設現在時間，`--source=garmin|strava` 只用單一來源比對。

## 環境變數

| 變數 | 說明 |
|---|---|
| `TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID` | BotFather 取得的 token；chat id 用 `getUpdates` 查 |
| `GARMIN_API_KEY` | Garmin Connect Personal API key |
| `STRAVA_CLIENT_ID`、`STRAVA_CLIENT_SECRET` | strava.com/settings/api（Callback Domain 填 `localhost`） |
| `STRAVA_REFRESH_TOKEN` | 執行 `uv run python scripts/strava_auth.py` 授權取得（scope 需 `activity:read_all`） |

## 部署（Cloud Run Job + Cloud Scheduler）

平常不用手動部署：push 到 `main` 就會自動部署（見下方）。

```
direnv exec . scripts/setup.sh    # 一次性：建立 Secret Manager 與排程
direnv exec . scripts/deploy.sh   # 備用：在本機或 Cloud Shell 手動部署
```

### 自動部署（GitHub Actions）

push 到 `main` 時，`.github/workflows/deploy.yml` 會先跑測試，通過後執行 `scripts/deploy.sh`；只改 `*.md` 或 `.claude/` 不會部署。也可以在 GitHub 的 Actions 頁面手動執行（workflow_dispatch）。

- 用 Workload Identity 登入 Google Cloud，不存金鑰；只信任本 repo 的 `main` 分支，部署用 service account 為 `kiyosehaiji-deployer`。
- 一次性設定：在 Cloud Shell 執行 `bash scripts/setup_github_deploy.sh`，把最後印出的 `WIF_PROVIDER`、`DEPLOY_SA` 設成 repo 的 Variables。
- repo 的 Secrets 需要 `TELEGRAM_CHAT_ID`、`STRAVA_CLIENT_ID`（部署時帶入的環境變數）。
- 沒設定 `WIF_PROVIDER` 時只跑測試、不部署。
- 舊映像清理：`bash scripts/setup_registry_cleanup.sh`（一次性，Cloud Shell），每個映像只保留最近 3 個版本；倉庫跟 kacchan_umibot 共用，兩邊都會套用。

Job 名稱 `kiyosehaiji`，GCP project 與 service account 跟 kacchan_umibot 共用，`garmin-api-key` 沿用其 secret。手動觸發：

```
gcloud run jobs execute kiyosehaiji --region asia-east1 --project bakugo-katsuki-666 --args=run --wait
gcloud run jobs execute kiyosehaiji --region asia-east1 --project bakugo-katsuki-666 --args=run,--hours=48 --wait
gcloud run jobs execute kiyosehaiji --region asia-east1 --project bakugo-katsuki-666 --args=weekly,--now=2026-12-13T22:30 --wait
```

第二行把單次分析的範圍拉到 48 小時；第三行用 `--now` 假設時間，重發指定那週（週日晚上）的總結與下週建議。

## 已知限制

- Strava 若換發新的 refresh token，不會自動寫回 Secret Manager。症狀是訊息出現「⚠️ 讀取失敗：Strava」，處理：重跑 `scripts/strava_auth.py`，再更新 secret `kiyosehaiji-strava-refresh-token`。
- Garmin Personal API 單次最多取 100 筆活動；實測 2026-12 時只查得到 2026-10-22 之後的跑步（原因未確認），更長的歷史以 Strava 為準。
- 心率區間以手錶設定的最大心率（目前 185）為準；實測最大心率後請同步更新手錶設定。
- 同一次跑步，Garmin 與 Strava 的數字會不同（2026-12 實測）。bot 以 Garmin 為主、Strava 為輔：
  - 心率：兩邊相同（Strava 的心率從 Garmin 同步）。
  - 配速：Garmin 用總時間算；Strava 用移動時間算，且停頓判定較嚴，配速看起來較快（例：12-01 Garmin 7:43、Strava 6:59）。
  - 步頻：Garmin 的平均包含慢走、停頓段，可能被拉低（例：12-01 Garmin 143、Strava 155），步幅也因此偏差。單次步頻或步幅異常時，先用 Strava 的步頻與分段對照。
  - 功率：Strava 略高（約 +10～15 W），不同來源的功率不要混著比。
  - Strava 另外有天氣、每公里分段與非跑步活動（羽球、重訓、步行），可補充判讀。
