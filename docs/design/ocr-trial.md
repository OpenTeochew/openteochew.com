# OCR 選頁隔離試匯

`scripts/ocr-trial.py` 預設只讀 SQLite，輸入 UTF-8 JSONL v1：每行須含 `schema_version: 1`、正整數 `source_id` 和 `page_num`、`slug`、小寫 64 位 `image_sha256`、非空 `ocr_text`、`run_id`、`engine` 和 `status`（`candidate` 或 `approved`）；同一檔案的來源及頁碼不可重複。試匯只接受 candidate，並不代表核准。其餘欄位可保留。來源 slug 以 `scripts/sources.csv` 為準；掃描目錄使用 `<slug>/<四位頁碼>.webp`。

每次必須明列頁面。命令核對來源、頁碼、原始網址及圖檔雜湊，顯示文字差異；任何錯誤或既有不同文字都會中止。`--apply` 才會建立全新的 SQLite 副本，且只更改所選頁的 OCR 和既有規則的 content hash。執行中斷或失敗不會發布部分完成的輸出。此工具不接受遠端資料庫，也不更動來源庫。不要將副本接入正式同步或將候選稿標記為已校訂；`sync-entries.py` 是全書同步，不能用於選頁。

## 準備六頁公開資料 fixture

先取得已下載的公開 API JSON 和 WebP，分別放入三個目錄：書 27 的 JSON 命名 `27-{頁碼}.json`，WebP 命名 `{四位頁碼}.webp`；書 6 的 JSON 和 WebP 均命名 `6-{頁碼}.{json,webp}`。設定以下環境變數為各自路徑，`OUT` 必須是尚不存在的目錄，父目錄必須存在：

```sh
python3 scripts/prepare-ocr-fixture.py --metadata-27 "$META27" --images-27 "$IMAGES27" --preflight-6 "$PREFLIGHT6" --output "$OUT"
```

工具檢查各 API 回應僅含一頁、來源 ID、頁號、來源 slug 和掃描網址一致，確認 WebP 標頭並記錄圖片 SHA-256。它不下載圖片；API 未提供圖片雜湊，因此除另有可信雜湊外，檔名及網址不能獨立證明圖檔內容來自該網址。輸出 `source.sqlite`、`images/` 及明標 `SYNTHETIC TEST ONLY` 的 `synthetic.jsonl`，只供驗證，不可作正式 OCR。缺頁或錯配不會產生輸出目錄，也不覆寫既有輸出。此 fixture 只有選定的六頁，並非正式資料庫。

本次快取可用以下設定重做，目標目錄須換成不存在的路徑：

```sh
BASE=/Volumes/MacData/Shared/DevCache/openteochew-ocr
META27="$BASE/T-20261230-03/metadata"
IMAGES27="$BASE/T-20261230-03/images/Tie_Siann_Tsap_Ngou_Im"
PREFLIGHT6="$BASE/T-20261230-02/preflight"
OUT="$BASE/T-20261230-03/another-new-fixture"
python3 scripts/prepare-ocr-fixture.py --metadata-27 "$META27" --images-27 "$IMAGES27" --preflight-6 "$PREFLIGHT6" --output "$OUT"
```

## 預覽及試匯

以另一專案交付的真稿設定 `CANDIDATES`，或以 `"$OUT/synthetic.jsonl"` 驗證工具。`TRIAL` 必須不存在。書 6 的 60、120、240 是空頁，不在選單中。

```sh
PAGES=27:15,27:60,27:179,6:61,6:121,6:241
CANDIDATES="$BASE/T-20261230-02/candidates.jsonl"
TRIAL="$OUT/cross-project-trial.sqlite"
python3 scripts/ocr-trial.py --db "$OUT/source.sqlite" --images "$OUT/images" --candidates "$CANDIDATES" --pages "$PAGES"
python3 scripts/ocr-trial.py --db "$OUT/source.sqlite" --images "$OUT/images" --candidates "$CANDIDATES" --pages "$PAGES" --apply "$TRIAL"
```

核對預覽差異、掃描和內容後才執行第二行；真稿和具體頁面須經使用者確認才可標為 approved。兩庫各自執行 `scripts/check.sh full`，並用上述命令驗證跨庫真稿。此工具只讀取所選掃描、以線性時間計算雜湊並對所選頁查詢；複製整個資料庫的成本隨來源庫大小增長，建議使用小型隔離 fixture。
