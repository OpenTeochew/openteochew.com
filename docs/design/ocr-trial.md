# OCR 選頁隔離試匯

`scripts/ocr-trial.py` 預設只讀 SQLite，輸入 UTF-8 JSONL v1：每行須含 `schema_version: 1`、正整數 `source_id` 和 `page_num`、`slug`、小寫 64 位 `image_sha256`、非空 `ocr_text`、`run_id`、`engine` 和 `status`（`candidate` 或 `approved`）；同一檔案的來源及頁碼不可重複。試匯只接受 candidate，並不代表核准。其餘欄位可保留。來源 slug 以 `scripts/sources.csv` 為準；掃描目錄使用 `<slug>/<四位頁碼>.webp`。

每次必須明列頁面。命令核對來源、頁碼、原始網址及圖檔雜湊，顯示文字差異；任何錯誤或既有不同文字都會中止。`--apply` 才會建立全新的 SQLite 副本，且只更改所選頁的 OCR 和既有規則的 content hash。執行中斷或失敗不會發布部分完成的輸出。此工具不接受遠端資料庫，也不更動來源庫。不要將副本接入正式同步或將候選稿標記為已校訂；`sync-entries.py` 是全書同步，不能用於選頁。

兩庫交接後，以下命令可用本票的公開元資料及掃描，試匯另一票提供的真實六頁候選稿（目標必須不存在）：

```sh
D=/Volumes/MacData/Shared/DevCache/openteochew-ocr/T-20261230-03
python3 scripts/ocr-trial.py --db "$D/public-fixture.sqlite" --images "$D/images" --candidates /Volumes/MacData/Shared/DevCache/openteochew-ocr/T-20261230-02/candidates.jsonl --pages 27:15,27:60,27:179,6:60,6:120,6:240 --apply "$D/cross-project-trial.sqlite"
```

先省略 `--apply` 預覽；核對差異、掃描和內容後再進行隔離試匯。兩庫各自執行 `scripts/check.sh full`；真實候選稿尚須上述跨庫命令驗證。此工具只讀取所選掃描、以線性時間計算雜湊並對所選頁查詢；複製整個資料庫的成本隨來源庫大小增長，建議使用小型隔離 fixture。
