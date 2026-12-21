# CS2 飾品比價（Android / Flutter）

桌面版 `cs-arb`（Python）的 Android 版。只讀公開價格：CS.MONEY / Buff 買入價（美元，換算新台幣並加儲值成本）對比 Steam 台幣市集「賣家實拿」，算出折數，再和「比較基準（直充 Steam 餘額 = 100 折）」比較。

- 應用程式名稱：**CS2 飾品比價**，applicationId：`io.github.yangmolang.cs2skinarb`
- UI 全繁體中文，Material 3 深色（背景 `#15171c`、卡片 `#1e2128`、主色 `#2dd4bf`）
- 三個分頁：**比價**（開始／取消、進度、摘要、結果卡片、篩選排序、詳情）、**清單**（可編輯，含「載入範例」）、**設定**（分組卡片）

## 結構

```
lib/core/      與 UI 無關的核心（Dart 版 cs_arb_core.py / cs_names.py）
  config.dart    設定（預設值同桌面版）
  fees.dart      金額解析、Steam 手續費（買家價→實拿）、儲值成本倍率
  names.dart     中英文名稱表、輸入解析（完全符合 → 唯一部分字串）
  sources.dart   Steam / CS.MONEY / Buff / 匯率的請求與解析、CancelToken
  scanner.dart   折數計算、整個比價流程 runScan()
lib/app/       UI（比價 / 清單 / 設定、詳情面板、狀態）
assets/names_zh-TW.json.gz   預先轉成繁體的名稱＋圖片表（35,259 筆，約 1.4 MB）
tool/gen_names.py            重新產生上面的名稱表
tool/gen_presets.py          重新產生預設分類資料（assets/presets.json.gz 與桌面版 presets.json）
tool/live_check.dart         對真實網路的整合檢查（`dart run tool/live_check.dart 32 --curl`）
test/                        單元測試（含儲存下來的 CS.MONEY / Steam 範例回應）
```

## 清單更方便

- **從比價結果加入**：結果卡片長按 → 加入清單；詳情面板有「加入清單」按鈕（已在清單會顯示「已在清單中」）；比價頁右上 ⋮ →「把目前顯示的划算項目全加入清單」（套用篩選後）。重複的會略過並以 SnackBar 提示。
- **匯入分類**：清單頁右上「匯入分類」選單 —— 全部武器箱、印花膠囊、簽名膠囊、紀念包、刀 – 原版；以及「刀／手套／收藏系列」選擇面板（複選、磨損 FN~BS、StatTrak™、含原版）。匯入前會確認新增件數，>100 件加警告。
- 資料：`assets/presets.json.gz`（約 20 KB，由 `tool/gen_presets.py` 產生，同時輸出桌面版的 `presets.json`；`python tool/gen_presets.py` 會從 ByMykel/CSGO-API 下載重建）。邏輯在 `lib/core/presets.dart`（與 `cs_presets.py` 對應），測試在 `test/presets_test.dart`。

## 注意事項

- **CS.MONEY 在 Cloudflare 後面**：Dart 內建 HTTP 的 TLS 指紋會被擋（HTTP 403 challenge）。App 在 Android 上改用 Chromium 網路堆疊（`cronet_http_embedded`），所以請在 Android 上使用；桌面端的 `live_check.dart` 要加 `--curl` 才能查 CS.MONEY。
- **名稱表沒有 OpenCC**：輸入簡體中文不會被轉成繁體（桌面版會）；請輸入繁體或英文。
- **Buff 登入模式**：與桌面版一樣，**沒有用真實帳號測試過**。Cookie 等同登入狀態，只存在本機（`flutter_secure_storage` 加密儲存），不要分享。
- **App 內登入 Buff**：設定 →「Buff 登入模式」→「登入 Buff」開內建網頁（`webview_flutter`），自己登入（含 Steam 登入）。App 以原生 `CookieManager`（`MainActivity.kt` 的 MethodChannel `cs2arb/cookies`，可讀 HttpOnly）每 3 秒讀 cookie，並用 `api.buff.market/account/api/user/info` 判斷是否已登入；按右上「完成」存入加密儲存並切到登入模式。「登出 / 清除」會清掉儲存的 cookie 與 WebView cookie。手動貼 Cookie 欄位仍保留。`android/build.gradle.kts` 關掉 `lintVital*`（本機 AGP lint 分析 webview 外掛時崩潰）。
- Steam 查詢預設間隔 3 秒；429 會退避；連續 5 件失敗就停止查 Steam。執行中會保持螢幕喚醒（wakelock），請讓 App 留在前景。

## 開發環境

工具安裝在 `D:\devtools`：Flutter（`D:\devtools\flutter`）、Android SDK（`D:\devtools\android-sdk`）。環境變數 `ANDROID_HOME`、`JAVA_HOME`（JDK 17）與 PATH 已設在使用者環境。

## 建置

Gradle 對含中文的路徑（`桌面`）常出問題，所以**透過 ASCII 連結（junction）建置**：

```powershell
New-Item -ItemType Directory -Force D:\build | Out-Null
New-Item -ItemType Junction D:\build\cs-arb-mobile -Target "$HOME\桌面\cs-arb\mobile"   # 只需一次
cd D:\build\cs-arb-mobile
$env:JAVA_TOOL_OPTIONS = '-Djava.net.preferIPv4Stack=true'   # 本機環境下 Gradle 的 IPv6 連線會逾時
flutter pub get
flutter test
flutter build apk --release --split-per-abi --dart-define=cronetHttpNoPlay=true     # build\app\outputs\flutter-apk\app-<abi>-release.apk
flutter build apk --release --dart-define=cronetHttpNoPlay=true                     # 通用 APK：app-release.apk
```

`--dart-define=cronetHttpNoPlay=true` 讓 Cronet 內嵌在 APK（不依賴 Google Play 服務；通用 APK 約 69 MB，各 ABI 約 21–28 MB）。`android/gradle.properties` 設了 `kotlin.incremental=false`：pub 快取（C:）與專案連結（D:）不同磁碟時，Kotlin 增量快取會建置失敗。

### 簽章

Release 用 `android/key.properties`（已被 `.gitignore`，**不要提交**）指向 keystore：

```properties
storePassword=...
keyPassword=...
keyAlias=cs2skinarb
storeFile=D:/devtools/keys/cs2-skin-arb.jks
```

沒有 `key.properties` 時 release 會退回 debug 金鑰簽章。keystore 與密碼請自行備份；遺失後無法用同一簽章更新已安裝的 App。

### 重新產生資源

```powershell
python tool/gen_names.py            # 從桌面版 data\names_zh-TW.json 重新壓縮名稱表（先在桌面版更新快取）
dart run flutter_launcher_icons     # 由 assets/icon/icon.png（取自 app.ico）重新產生圖示
```

### 畫面截圖（不需模擬器）

`test/screenshot_test.dart` 以真實 widget 加 Windows 的 Noto Sans TC 字型輸出 PNG：

```powershell
$env:SHOTS = "C:\path\to\docs"; flutter test test/screenshot_test.dart
```
