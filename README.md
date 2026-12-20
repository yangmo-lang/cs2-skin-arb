# CS2 飾品比價工具

所有價格皆以**新台幣（NT$）**顯示。比較 **CS.MONEY / Buff（國際版）** 的買入價，對上 **Steam 市集賣出後「實拿餘額」**，並與「直接購買 Steam 餘額的折扣」比較，看哪個管道換餘額最划算。

只讀公開價格：**不會自動購買、交易，也不會自己登入**。有圖形介面（`CS比價工具.exe`），也保留命令列。

## 功能

- **清單模式**（不需登入）：貼上或匯入 market_hash_name 清單 → 逐件查 CS.MONEY 與 Steam；清單中若在 Buff 匿名熱門前 100 內，也會帶出 Buff 價格。
- **Buff 登入模式**：貼上你自己的 buff.market Cookie，依在售數排序掃描多頁並套用價格區間（見下方說明；**此模式未經實際登入測試**）。
- **直購折扣比較**：輸入「直購 Steam 餘額折扣 (%)」（85 = 85 折）。
  - 折數 = 買入價 ÷ Steam 實拿 × 100（越低越好）
  - 比直購省 % = (直購折扣 − 最佳折數) ÷ 直購折扣 × 100
  - 最佳折數低於直購折扣 → 綠底；高於 → 紅底。
- **台幣計價**：Steam 價格直接取自 Steam 台幣市集（`currency=30`，不是 USD×匯率）；Buff / CS.MONEY 是美元，用**即時匯率**（自動從 open.er-api.com 取得，失敗時依序改用其他免金鑰來源，再失敗就用上次儲存的值）換算，並加計**平台儲值手續費**與（刷卡時的）**銀行海外刷卡費**。
  - 介面可勾選「自動取得」或手動輸入匯率（手動改數字會自動取消「自動」），按「更新」可立即重抓；右上角與 HTML / CSV 報告都會標示本次匯率與來源。
- **儲值手續費**（依各平台儲值頁面；左側「儲值手續費」卡片可改，存在 `config.json`）：

  | 平台 | 刷卡 | 加密貨幣 |
  |---|---|---|
  | CS.MONEY | 3% + US$0.30／次 | 0% |
  | Buff.market | 3.5% + US$0.15／次 | 0%（截圖未顯示手續費，預設 0%，可自行修改） |

  - 「每次儲值金額 (USD)」（預設 100）：固定費攤在這個金額上，有效費率 = 平台% ÷ 100 + 固定費 ÷ 儲值金額。
  - 「銀行海外刷卡費 %」（預設 3，即信用卡發卡行的海外交易手續費）**只在儲值方式為「刷卡」時計入**，複利加在實際刷卡金額上。
  - 刷卡：買入價(NT$) = USD × 匯率 × (1 + 平台% ÷ 100 + 固定費 ÷ 儲值金額) × (1 + 銀行刷卡費 ÷ 100)
  - 加密貨幣：買入價(NT$) = USD × 匯率 × (1 + 加密貨幣費 ÷ 100)
  - 例：CS.MONEY 刷卡、儲值 US$100 → 1.033 × 1.03 ≈ 1.06399。`python cs_arb.py --selfcheck` 會驗算這個數字。
  - 本次使用的費用假設會寫在 HTML 報告說明與 CSV 第一列。
- **中文名稱**：飾品以中文名顯示（例：`AK-47 | 紅線 (久經沙場)`、`稜彩2號武器箱`），英文 `market_hash_name` 顯示在「英文名稱」詳細欄位、CSV、HTML 與選取列的狀態列。清單模式可輸入英文名或中文名（見下）。
- **篩選**：表格上方有「只顯示比直購划算」、搜尋框（中英文皆可，即時篩選）、最佳平台（全部／CS.MONEY／Buff）；摘要顯示「顯示 x / 共 y 件」。篩選不會改變排序或原始資料，「清除篩選」一鍵還原。HTML 報告也有同樣的開關與搜尋框。
- **圖片**：每列顯示縮圖（約 40px），點選一列在下方詳細面板顯示 200px 預覽、中英文名稱與各平台價格／連結。圖片在背景執行緒下載並快取在 `data\img\`，載入前顯示佔位圖，不會卡住介面。HTML 報告每列也有縮圖。
- 可設定價格區間（買入價，台幣；預設 15～15000）、最少在售數、Steam 請求間隔、是否包含 CS.MONEY / Buff、輸出資料夾。設定自動存在 `config.json`。
- 結果表可點表頭排序，雙擊一列開啟該飾品的 Steam 市集頁；主畫面只顯示 7 個主要欄位（飾品、最佳折數、比直購省 %、最佳平台、最低買入、Steam 實拿、24h 量），按「顯示詳細欄位」可看英文名稱、各平台價格與折數；選取一列時狀態列會顯示中英文名稱。左側設定區可用滑鼠滾輪捲動。同時輸出 HTML 報告與 CSV（CSV 另附美元原價欄位）（UTF-8 BOM，Excel 可直接開）。

## 畫面

深色主題介面：左側為設定卡片（模式／篩選／比較基準／儲值手續費／進階），右上為摘要（顯示 x / 共 y 件、比直購划算件數、最佳折數、耗時），其下為篩選列與結果表（綠＝比直購划算、紅＝不如直購，點表頭排序，雙擊開啟 Steam 頁面），下方左側為選取飾品的詳細面板（大圖、中英文名稱、各平台價格與連結），右側為記錄。

以下截圖皆為實際執行的真實資料（清單模式，Steam 台幣價 + CS.MONEY 即時價；為了在這次的真實價格中也能看到綠色列，截圖時把「直購折扣」設為 95）：

![閒置畫面](docs/screenshot_idle.png)

![比價結果](docs/screenshot_results.png)

![只顯示比直購划算](docs/screenshot_filtered.png)

## 使用（exe）

1. 執行 `CS比價工具.exe`（不需安裝 Python）。
2. 清單模式：在文字框貼上名稱（一行一個），可以是英文 market_hash_name（例如 `AK-47 | Redline (Field-Tested)`），也可以是中文名（例如 `稜彩2號武器箱`、`AK-47 | 紅線 (久經沙場)`），可混用；或按「匯入 .txt」／「載入範例」（`清單範例.txt`，約 30 件熱門品）。比對規則：先完全比對（忽略空白、大小寫，簡體字會自動轉繁體），找不到再用「唯一的部分符合」；符合多個或找不到的名稱會寫在記錄裡並略過（英文名若不在資料集，仍會原樣去查 Steam / CS.MONEY）。查詢 Steam / CS.MONEY 一律使用英文名稱。
3. 設定直購折扣與價格區間，按「開始」。Steam 查詢有限速，預設每件間隔 3 秒，30 件約 2～3 分鐘；可隨時「取消」。
4. 完成後表格顯示結果，按「開啟 HTML 報告」查看完整報告。

## 如何取得自己的 Buff Cookie（登入模式）

> Cookie 等同登入憑證。**只貼在自己電腦上的這個工具，不要分享給任何人、不要上傳。** 工具只把它存在 exe 旁的 `config.json`（已被 `.gitignore` 排除）。

一般步驟（請自行操作）：

1. 用瀏覽器登入 https://buff.market 。
2. 按 F12 開啟開發者工具 → 「Network（網路）」分頁，重新整理頁面。
3. 點選任一個送往 `buff.market` 的請求，在「Request Headers」找到 `Cookie:` 這一行，複製整串值。
4. 貼到工具的「Buff Cookie」欄位。填入後即可選擇「Buff 登入模式」；欄位留空會自動使用清單模式。
5. 若顯示「Cookie 無效或過期」，請重新登入並重新複製。

登入模式的參數：`sort_by=sell_num.desc`（依在售數）、`min_price` / `max_price`（取自價格區間）、頁數與「最多查幾件」（Steam 查詢很慢，建議 ≤ 100 件）。

## 命令列

```
python cs_arb.py --list 清單範例.txt --discount 85
python cs_arb.py --name "Chroma 2 Case" --name "AK-47 | Redline (Field-Tested)"
python cs_arb.py --name "稜彩2號武器箱" --name "AK-47 | 紅線 (久經沙場)"     # 中文名也可以
python cs_arb.py --list 清單範例.txt --cm-method crypto --deposit 200        # CS.MONEY 用加密貨幣儲值、每次儲值 US$200
python cs_arb.py --selfcheck           # 驗算儲值費用公式
python cs_arb.py --list 清單範例.txt --fx 32.5 --card-fee 3   # 手動匯率；價格區間 --min-price/--max-price 為台幣；--card-fee 為銀行海外刷卡費
python cs_arb.py --buff-login          # 使用 config.json 內的 cookie
python gui.py                          # 從原始碼啟動圖形介面
```

程式結構：`cs_arb_core.py`（核心與費用公式，無 UI）、`cs_names.py`（中文名稱／圖片資料庫與快取）、`gui.py`（tkinter 介面）、`cs_arb.py`（CLI 入口）。

## 自行打包 exe

需要 Python 3.10+（腳本會自動安裝 PyInstaller、Pillow、opencc-python-reimplemented）。雙擊 `build.bat`，或在命令提示字元（cmd）執行：

```
cd /d 專案資料夾
.\build.bat
```

（請用 `.\build.bat`：若系統設定了 `NoDefaultCurrentDirectoryInExePath`，只打 `build.bat` 會出現「不是內部或外部命令」。）腳本會自動安裝 PyInstaller、打包並清掉 `build/` 與 `.spec`。

輸出：`dist\CS比價工具.exe`（含 `app.ico` 圖示）。

## 中文名稱與圖片資料

- 來源：[ByMykel/CSGO-API](https://github.com/ByMykel/CSGO-API) 的 `public/api/{語系}/*.json`（`skins_not_grouped`、`crates`、`keys`、`agents`、`patches`、`graffiti`、`keychains`、`stickers`）。**該 repo 目前沒有 zh-TW，只有 `en` 與 `zh-CN`**：程式先嘗試 `zh-TW`，找不到就改用 `zh-CN`，並以 OpenCC（`s2twp`，簡轉繁＋台灣用語）轉成繁體。因此部分名稱可能與 Steam 台灣版實際用字略有出入（例如 Steam 台灣版的武器箱譯名）。`market_hash_name` 取自資料集本身（貼紙類記錄沒有，改用 `en` 檔同 id 的名稱）。
- 圖片網址取自資料集的 `image` 欄位（Steam 的 economy image，縮圖／預覽用 `/360fx360f`）；資料集沒有圖片時，改向 Steam 市集搜尋取 `icon_url`。
- 快取：`data\names_zh-TW.json`（約 10 MB，超過 7 天才重新下載）與 `data\img\`（圖片）。啟動時在背景載入／更新，狀態列顯示進度；離線時用快取，完全沒有資料就退回英文名稱。首次下載約 1～2 分鐘。`data/` 已列入 `.gitignore`。

## 價格怎麼算

- **Steam 買家價**：`market/priceoverview?currency=30` 的最低掛單價（台幣，Steam 台幣價為整數元；精確到每個磨損）。
- **Steam 實拿**：賣家實際收到的餘額。買家價 = 實拿 + Steam 手續費 + CS2 手續費（各至少 0.01 元、無條件捨去，以 0.01 元為單位計算）。手續費率可在「比較基準」卡片的「Steam 手續費 %」「CS2 手續費 %」調整（CLI：`--steam-fee`、`--cs2-fee`），預設 Steam 5% + CS2 10%。此公式在 USD 以 Steam 搜尋資料的實際手續費欄位核對過（8/8 吻合）；**台幣沒有公開的手續費欄位可核對，是沿用同一公式（未能對照 Steam 賣出頁面驗證）**，實拿可能與實際賣出頁面差 1 元內。
- Steam 搜尋端點（`market/actions` Search）只回傳美元（實測 `eCurrency` 參數無效），且會把同款不同磨損合併成一組，所以**只在 priceoverview 失敗、且物品沒有磨損後綴（如箱子）時**才當作後備，並以匯率換算（來源欄標示「搜尋≈」，為估算）。Buff 的 `steam_price` 欄位已知不準，**完全不使用**。

## 限制與注意

- **Steam 限流**：請求太密會被 429。程式會限速並指數退避；連續 5 件失敗即停止查 Steam。建議間隔 ≥ 3 秒。
- **Buff 匿名只能看前 100 件**（`page_num × page_size ≤ 100`，且不能排序／搜尋／篩選）。要掃更多需登入模式。
- **價格隨時變動**，CS.MONEY 與 Steam 的價格不是同一時間點；下單前請自行確認。
- 買入的飾品有**交易保護／冷卻期**，無法立刻上架。
- **Steam 餘額無法提領。**
- CS.MONEY 在售數最多顯示 60（60+）。
- 設定檔舊版（USD）會自動轉換：若沒有幣別標記且價格上限 ≤ 500，區間重設為 15～15000。
- 本工具僅供參考，**不構成投資建議**。

## 上傳 GitHub 前

`.gitignore` 已排除 `config.json`（含 Cookie）、`output/`、`data/`（名稱／圖片快取）、`build/`、`dist/`、`*.spec`、`__pycache__/`。上傳前請再確認沒有任何 Cookie 殘留在程式碼或截圖中。
