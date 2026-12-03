# kiyosehaiji_bot

讀取 Garmin Connect 與 Strava 的跑步資料，用 Telegram 傳送訓練分析。目標：2027/05 完成半馬（2027/04/10 有一場 10k）。

## 訊息

| 訊息 | 時間（Asia/Taipei） | 指令 |
|---|---|---|
| 單次跑步分析（過去 12 小時內結束的跑步） | 每天 10:00、22:00 | `python -m kiyosehaiji run` |
| 本週總結與下週建議 | 每週日 22:00（接在單次分析之後） | `python -m kiyosehaiji weekly` |

排程只有一個（`kiyosehaiji-run`，args 為 `auto`），由程式判斷週日 22:00 之後才加發週總結，以節省 Cloud Scheduler 免費的 3 個額度。

- Garmin 為主要資料來源，Strava 補漏並提供跑鞋累積里程（達 700 km 的 80% 才提醒）。
- 週目標：上週跑量 +10%、至少 3 次；從 2026-12-07 起每 4 週一次降量週。
- 門檻（輕鬆跑心率、Zone 3 以上占比、長跑目標等）都在 `kiyosehaiji/report.py` 最上方。
- 簡單版：排程執行時若手錶尚未同步，該次跑步不會補發。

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

```
direnv exec . scripts/setup.sh    # 一次性：建立 Secret Manager 與排程
direnv exec . scripts/deploy.sh   # 部署；之後改程式只需重跑這個
```

Job 名稱 `kiyosehaiji`，GCP project 與 service account 跟 kacchan_umibot 共用，`garmin-api-key` 沿用其 secret。手動觸發：

```
gcloud run jobs execute kiyosehaiji --region asia-east1 --args=run --wait
```

## 已知限制

- Strava 若換發新的 refresh token，不會自動寫回 Secret Manager。症狀是訊息出現「⚠️ 讀取失敗：Strava」，處理：重跑 `scripts/strava_auth.py`，再更新 secret `kiyosehaiji-strava-refresh-token`。
- Garmin Personal API 單次最多取 100 筆活動；實測 2026-12 時只查得到 2026-10-22 之後的跑步（原因未確認），更長的歷史以 Strava 為準。
- 心率區間以手錶設定的最大心率（目前 185）為準；實測最大心率後請同步更新手錶設定。
