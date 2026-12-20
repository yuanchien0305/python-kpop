K-POP Planner

韓團活動資訊整合與預算規劃系統（未來半年內）。透過 Python 與 Streamlit 建置，協助使用者查詢 K-POP 團體的近期演唱會、見面會及專輯資訊，即時試算並控管追星預算，並提供個人網頁行事曆與 .ics 行程匯出功能。

Streamlit 應用程式：https://python-kpop-zpaibiyyxwfa9zasprjpvn.streamlit.app/

核心功能：

自動資料蒐集與快取（scraper.py）：
透過 auto_update_if_stale() 於首次載入時檢查資料時效（預設 max_age_hours=6），避免每次操作重複執行爬蟲。資料來源包含 TicketTW（演唱會）與 K-MONSTAR（專輯），整理後儲存為 SQLite 資料庫與 activities.csv。

條件搜尋與智慧比對（app.py）：
可設定總預算（NT$）、輸入團體名稱（留空顯示全部）及勾選活動類型（演唱會、見面會、專輯）。
find_group() 支援大小寫不拘的 完全符合 → 部分符合 → 近似拼字（difflib.get_close_matches） 比對。
search_events() 篩選未來半年內符合條件的活動與專輯，並依日期排序顯示。

即時預算追蹤與超支提醒：
使用 st.session_state.selected_budget_ids 記錄已勾選的 event_id，切換搜尋其他團體時仍會保留累計金額。
上方數據卡片即時顯示「已勾選項目」、「總花費」與「剩餘預算」，並透過橫幅提示計畫可執行或超出預算金額。

個人網頁行事曆與 .ics 匯出：
將選取的活動加入行事曆時會與既有項目合併，不會覆蓋先前加入的行程。
使用 Python 內建 calendar 模組產生月曆檢視，標記有活動的日期，並自動偵測同日行程衝堂發出提醒。
支援移除單筆活動、清空行事曆，並透過 generate_ics_text() 匯出標準 kpop_calendar.ics 檔案，方便匯入手機或電腦內建行事曆。

檔案結構

python-kpop/

├── app.py              # Streamlit 主程式（搜尋、預算計算、個人行事曆與 .ics 匯出）

├── scraper.py          # 網頁爬蟲與 6 小時快取更新模組

├── activities.csv      # 活動與專輯資料表（由 scraper.py 產生與更新）

├── requirements.txt    # 專案相依套件清單

└── README.md           # 專案說明文件


環境與執行方式

1.安裝相依套件
pip install -r requirements.txt
（主要使用套件：streamlit、pandas 等，以及 Python 內建的 calendar、datetime、difflib、pathlib。）

2.啟動應用程式
streamlit run app.py
啟動後程式會自動檢查 activities.csv 與資料庫是否需要更新，並於瀏覽器開啟介面。


操作步驟

1.在左側 Search Settings 輸入總預算（NT$）、團體名稱，並勾選想查詢的活動類型後點擊「搜尋活動」。

2.在右側清單勾選想參加的活動或專輯，即時檢視總花費、剩餘預算與超支警示；可切換其他團體繼續勾選累計。

3.點擊「將選取的活動加入行事曆」，切換至個人網頁行事曆檢視月曆排程與同日衝堂提醒。

4.若需要匯入外部行事曆，點擊「下載行事曆檔案 (.ics)」即可取得 kpop_calendar.ics。

核心函式一覽（app.py）

load_events()：
讀取 activities.csv 並整理日期與價格型別；若檔案不存在則回傳空資料表。

find_group()：
比對團體名稱（完全符合 → 部分符合 → 近似拼字）。

search_events()：
篩選指定團體未來半年內的活動與專輯並依日期排序。

format_price_text()：
格式化票價顯示為 NT$...，0 或空值顯示「票價待公布」。

_parse_event_date()：
解析活動日期欄位格式。

generate_ics_text()：
將已確認的行程轉換為標準 .ics（VCALENDAR / VEVENT）字串。

highlight_event_cells()：
將月曆中有安排活動的日期儲存格標記為淺藍色背景。

render_personal_calendar()：
渲染個人網頁行事曆、衝堂提醒、月份切換、移除／清空與 .ics 下載按鈕。
