# KCouper

KCouper 是一個自動更新的台灣肯德基（KFC）官網優惠券整理網站，每天自動從官網 API 抓取當前可用的優惠券，並提供搜尋、篩選、排序與比較介面。

- **線上網站**：https://winedays.github.io/KCouper/
- **更新日誌**：[CHANGELOG.md](./CHANGELOG.md)

## 主要功能

- **搜尋與品項篩選**：支援以優惠碼、優惠券名稱或品項關鍵字搜尋；品項篩選支援「未選取 → 包含 → 排除」三段式切換、設定最低需求數量（自動解析餐點名稱中的數量，如「2塊咔啦脆雞」、「2入原味蛋撻」、「上校雞塊4塊」），並可開啟「搜尋口味」擴展搜尋至餐點替換選項。
- **使用時段與取餐方式篩選**：支援依供應時段（早餐 08:00–10:30、午餐 10:30–17:00、晚餐 17:00–23:00，開啟頁面時會依當前時間自動套用預設時段）及取餐方式（外送／自取）進行篩選與標示。
- **價格區間與原價折扣資訊**：對照官網單點價格計算各優惠券原價與折扣比例，並支援透過滑桿或手動輸入數值自訂價格區間。
- **過濾重複優惠券**：預設開啟；當多張優惠券的餐點內容、供應時段與取餐方式完全相同時，自動依「價格最低 → 到期日最晚 → 優惠碼最小」保留最優的一張（切換至收藏檢視或直接輸入特定優惠碼搜尋時不受影響）。
- **多條件排序**：支援同時設定「主排序」與「次要排序」（價格、折扣、到期日、優惠碼），當主排序條件相同時自動依據次要排序排列。
- **收藏、比較與分享**：支援於瀏覽器（`localStorage`）收藏優惠券、多張優惠券並排比較、單券連結分享、官網線上點餐連結、深色／淺色主題切換，以及切換回舊版介面（v1）。
- **Threads 新優惠券自動通知（Alpha Test）**：爬蟲發現新優惠券後自動排入待發佇列，並於每日排程透過 Meta Threads Graph API 自動發文通知。

## 技術棧與專案架構

- **前端**：React 18、TypeScript、Vite、Tailwind CSS、shadcn/ui（Radix UI）、Vitest、Testing Library
- **後端爬蟲與通知**：Python 3.12、Pipenv、Requests、BeautifulSoup4、python-dotenv、unittest

```text
kfc_coupon/
├── src/                  # React + TypeScript 前端介面
│   ├── components/       # UI 元件（搜尋篩選、排序、優惠券卡片、比較、FAQ 等）
│   ├── hooks/            # 狀態與篩選／排序／收藏邏輯
│   ├── data/             # 型別定義與靜態資料（FAQ 等）
│   └── test/             # 前端 Vitest 單元測試
├── script/               # Python 資料收集與通知工具
│   ├── kfc.py            # CLI 進入點
│   ├── gatherer/         # 優惠券與單點品項爬蟲
│   ├── checker/          # 新優惠碼區間檢查
│   ├── notifier/         # Threads 自動發文與佇列管理
│   └── tests/            # Python unittest 單元測試
├── public/               # 靜態資源、產出的 coupon.js / single.js 與舊版 v1 頁面
├── data/                 # Threads 通知狀態與待發佇列資料
└── .github/workflows/    # GitHub Actions 自動化排程與 CI/CD
```

## 本機開發與測試

### 環境需求

- Node.js `>= 24.15.0`（可參考 `.nvmrc`）
- Python `3.12` 與 `pipenv`（見 `Pipfile`）

### 前端開發與測試

```bash
# 安裝相依套件
npm install

# 啟動本機開發伺服器
npm run dev

# 建置正式版本
npm run build

# 程式碼檢查（ESLint）
npm run lint

# 執行前端單元測試（Vitest）
npm test
```

### 後端資料抓取與測試

```bash
# 安裝 Python 相依套件
pipenv install

# 完整更新所有範圍內的優惠券
pipenv run python script/kfc.py --mode main

# 快速增量更新（重用仍有效的既有資料）
pipenv run python script/kfc.py --mode quick

# 更新單點品項價格資料
pipenv run python script/kfc.py --mode single

# 檢查新區間是否有新優惠碼
pipenv run python script/kfc.py --mode check

# 發送待發佇列中的新優惠券至 Threads（可加 --dry-run 模擬不實際發文）
pipenv run python script/kfc.py --mode notify --dry-run

# 執行 Python 單元測試
pipenv run python -m unittest discover -s script/tests -t script -v

# Python 程式碼檢查
pylint script/
```

#### 環境變數

爬蟲設定位於 `.env`，包含：
- `SHOP_CODE`：查詢使用的門市代碼
- `COUPON_RANGES`：優惠券代碼抓取範圍
- `CHECK_RANGES`：新優惠券代碼探測範圍
- `EXCLUDE_NAMES`：抓取時排除的品項名稱（如餐具、沾醬）

執行 `--mode notify` 實際發文至 Threads 時，需額外設定：
- `THREADS_USER_ID`
- `THREADS_ACCESS_TOKEN`

## 自動化排程與 CI（GitHub Actions）

| Workflow | 觸發條件 / 排程 | 說明 |
| --- | --- | --- |
| [main.yml](.github/workflows/main.yml) | 每日台灣時間 00:30（UTC 16:30）及手動觸發 | 週六執行 `--mode main` 完整更新，其餘每日執行 `--mode quick` 快速更新，更新 `public/coupon.js` 與待發佇列 |
| [single.yml](.github/workflows/single.yml) | 每週六台灣時間 08:00（UTC 00:00）及手動觸發 | 執行 `--mode single` 更新單點價格至 `public/single.js` |
| [check.yml](.github/workflows/check.yml) | 每月 2、16 日台灣時間 04:30（UTC 1、15 日 20:30）及手動觸發 | 執行 `--mode check` 探測新優惠碼區間 |
| [threads-notifier.yml](.github/workflows/threads-notifier.yml) | 每日台灣時間 12:00（UTC 04:00）及手動觸發（支援 `dry_run`） | 執行 `--mode notify` 發布新優惠券至 Threads 並更新通知狀態 |
| [deploy-pages.yml](.github/workflows/deploy-pages.yml) | `master` push、爬蟲 workflow 完成或手動觸發 | 建置前端並部署至 GitHub Pages |
| [test-frontend.yml](.github/workflows/test-frontend.yml) | 前端相關檔案 push / PR 及手動觸發 | 執行前端單元測試（`npm test`） |
| [test-python.yml](.github/workflows/test-python.yml) | `script/**`、`Pipfile*` push / PR 及手動觸發 | 執行 Python 單元測試（`unittest`） |

## 相關連結

- **網站**：https://winedays.github.io/KCouper/
- **更新日誌**：[CHANGELOG.md](./CHANGELOG.md)
- **聯絡方式**：adlerau.work@gmail.com
