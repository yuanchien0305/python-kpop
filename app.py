import calendar
from datetime import date, timedelta
from difflib import get_close_matches
from pathlib import Path
import pandas as pd
import streamlit as st
from scraper import CSV_PATH, DB_PATH, auto_update_if_stale

ALBUM_TYPE = "專輯"

st.set_page_config(page_title="K-POP Planner", layout="wide")

# 只在首次載入時檢查快取；勾選活動、搜尋或切換行事曆都不會重跑爬蟲
if "scraper_checked" not in st.session_state:
    auto_update_if_stale(db_path=DB_PATH, csv_path=CSV_PATH, max_age_hours=6)
    st.session_state["scraper_checked"] = True


# -------------------------
# 搜尋與資料載入函式
# -------------------------
def load_events(path=CSV_PATH) -> pd.DataFrame:
    """讀取 activities.csv；整理日期與價格型別"""
    file_path = Path(path)
    if not file_path.exists():
        return pd.DataFrame(columns=["event_id", "group", "activity_name", "date", "type", "price"])

    df = pd.read_csv(file_path, dtype={"event_id": str})
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["price"] = pd.to_numeric(df["price"], errors="coerce").fillna(0)
    return df.dropna(subset=["date"]).reset_index(drop=True)


def find_group(df: pd.DataFrame, name: str) -> list[str]:
    """比對輸入的團體名稱（大小寫不拘）：完全符合 -> 部分符合 -> 近似拼字"""
    key = name.strip().lower()
    if not key or "group" not in df.columns:
        return []

    groups = {str(g).lower(): str(g) for g in df["group"].dropna().unique()}

    if key in groups:
        return [groups[key]]

    partial = [orig for low, orig in groups.items() if key in low]
    if partial:
        return partial

    close = get_close_matches(key, groups.keys(), n=3, cutoff=0.7)
    return [groups[c] for c in close]


def search_events(
    df: pd.DataFrame,
    group_names: list[str],
    months: int = 6,
    today: date | None = None,
) -> pd.DataFrame:
    """篩選指定團體未來 months 個月內的項目；專輯只要在截止日前上架即可"""
    today_ts = pd.Timestamp(today or date.today())
    end_ts = today_ts + pd.DateOffset(months=months)

    is_album = df["type"] == ALBUM_TYPE
    in_window = (df["date"] >= today_ts) & (df["date"] <= end_ts)
    album_ok = is_album & (df["date"] <= end_ts)

    result = df[df["group"].isin(group_names) & ((~is_album & in_window) | album_ok)]
    return result.sort_values("date").reset_index(drop=True)


def format_price_text(price_val) -> str:
    """票價顯示格式化（0 或空值顯示票價待公布）"""
    if pd.isna(price_val) or int(float(price_val)) <= 0:
        return "票價待公布"
    return f"NT${int(float(price_val)):,}"


# -------------------------
# 個人網頁行事曆函式
# -------------------------
def _parse_event_date(date_val):
    if isinstance(date_val, pd.Timestamp):
        return date_val
    s = str(date_val).strip()
    try:
        if len(s) <= 5 and "/" in s:
            return pd.to_datetime(f"2027/{s}", format="%Y/%m/%d")
        return pd.to_datetime(s)
    except Exception:
        return pd.NaT


def generate_ics_text(cal_df: pd.DataFrame) -> str:
    """將已確認的活動資料轉換為標準 .ics 行事曆檔案格式"""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//KPOP Planner//TW",
    ]
    for _, row in cal_df.iterrows():
        dt = row["date_dt"]
        start_str = dt.strftime("%Y%m%d")
        end_str = (dt + timedelta(days=1)).strftime("%Y%m%d")
        group_prefix = (
            f"【{row['group']}】"
            if "group" in row and pd.notna(row["group"]) and str(row["group"]).strip() != ""
            else ""
        )
        lines.extend([
            "BEGIN:VEVENT",
            f"DTSTART;VALUE=DATE:{start_str}",
            f"DTEND;VALUE=DATE:{end_str}",
            f"SUMMARY:{group_prefix}{row['activity_name']}",
            "END:VEVENT",
        ])
    lines.append("END:VCALENDAR")
    return "\n".join(lines)


def highlight_event_cells(val):
    """將有安排活動的日期儲存格標記為淺藍色背景"""
    if isinstance(val, str) and "[活動]" in val:
        return "background-color: #D6EAF8; color: #1B4F72; font-weight: bold;"
    return ""


def render_personal_calendar(confirmed_events):
    """個人網頁行事曆頁面"""
    top_col1, top_col2, top_col3 = st.columns([3.0, 1.3, 1.2])
    with top_col1:
        st.subheader("個人網頁行事曆")
    with top_col2:
        if confirmed_events and st.button("清空行事曆", use_container_width=True):
            st.session_state.confirmed_events = []
            st.session_state.pop("cal_year", None)
            st.session_state.pop("cal_month", None)
            st.rerun()
    with top_col3:
        if st.button("返回活動列表", use_container_width=True):
            st.session_state.current_page = "search"
            st.rerun()

    st.divider()

    if not confirmed_events:
        st.info("目前尚未加入任何活動，請先回到活動列表勾選並點擊「將選取的活動加入行事曆」。")
        return

    cal_df_raw = pd.DataFrame(confirmed_events).copy()
    cal_df_raw["date_dt"] = cal_df_raw["date"].apply(_parse_event_date)
    cal_df_raw = cal_df_raw.dropna(subset=["date_dt"]).sort_values("date_dt").reset_index(drop=True)

    if cal_df_raw.empty:
        st.warning("活動日期格式無法辨識，請確認日期欄位格式。")
        return

    cal_df_raw["date_str"] = cal_df_raw["date_dt"].dt.strftime("%Y-%m-%d")

    dup_dates = cal_df_raw[cal_df_raw.duplicated("date_str", keep=False)]["date_str"].unique()
    for d in dup_dates:
        st.warning(f"行程衝堂提醒：你在 {d} 同時安排了多場活動，請留意時間安排。")

    if "cal_year" not in st.session_state or "cal_month" not in st.session_state:
        st.session_state.cal_year = int(cal_df_raw.loc[0, "date_dt"].year)
        st.session_state.cal_month = int(cal_df_raw.loc[0, "date_dt"].month)

    nav_col1, nav_col2, nav_col3 = st.columns([1, 3, 1])
    with nav_col1:
        if st.button("< 上個月", use_container_width=True):
            if st.session_state.cal_month == 1:
                st.session_state.cal_month = 12
                st.session_state.cal_year -= 1
            else:
                st.session_state.cal_month -= 1
            st.rerun()

    with nav_col2:
        st.markdown(
            f"<h4 style='text-align: center; margin: 0;'>"
            f"{st.session_state.cal_year} 年 {st.session_state.cal_month:02d} 月"
            f"</h4>",
            unsafe_allow_html=True,
        )

    with nav_col3:
        if st.button("下個月 >", use_container_width=True):
            if st.session_state.cal_month == 12:
                st.session_state.cal_month = 1
                st.session_state.cal_year += 1
            else:
                st.session_state.cal_month += 1
            st.rerun()

    target_year = st.session_state.cal_year
    target_month = st.session_state.cal_month

    month_df = cal_df_raw[
        (cal_df_raw["date_dt"].dt.year == target_year)
        & (cal_df_raw["date_dt"].dt.month == target_month)
    ].copy()
    month_df["day"] = month_df["date_dt"].dt.day

    cal_matrix = calendar.monthcalendar(target_year, target_month)
    table_rows = []
    for week in cal_matrix:
        row_cells = []
        for day_num in week:
            if day_num == 0:
                row_cells.append("")
            else:
                day_events = month_df[month_df["day"] == day_num]
                if day_events.empty:
                    row_cells.append(str(day_num))
                else:
                    titles = []
                    for _, r in day_events.iterrows():
                        g_str = (
                            f"{r['group']} "
                            if "group" in r and pd.notna(r["group"]) and str(r["group"]).strip() != ""
                            else ""
                        )
                        titles.append(f"[活動] {g_str}{r['activity_name']}")
                    row_cells.append(f"{day_num}  " + " / ".join(titles))
        table_rows.append(row_cells)

    month_calendar_df = pd.DataFrame(
        table_rows,
        columns=["週一", "週二", "週三", "週四", "週五", "週六", "週日"],
    )

    st.dataframe(
        month_calendar_df.style.map(highlight_event_cells),
        use_container_width=True,
        hide_index=True,
    )

    st.markdown(f"#### {target_year} 年 {target_month:02d} 月活動資訊")
    if month_df.empty:
        st.caption("本月尚無已安排的追星活動，可使用上方左右箭頭切換其他月份。")
    else:
        for idx, row in month_df.iterrows():
            group_prefix = (
                f"【{row['group']}】"
                if "group" in row and pd.notna(row["group"]) and str(row["group"]).strip() != ""
                else ""
            )
            type_str = str(row["type"]).strip() if "type" in row and pd.notna(row["type"]) else ""
            venue_str = (
                f"地點：{row['venue']}"
                if "venue" in row and pd.notna(row["venue"]) and str(row["venue"]).strip() != ""
                else ""
            )
            price_str = format_price_text(row["price"]) if "price" in row else "票價未定"
            detail_parts = [p for p in [type_str, venue_str, price_str] if p]
            detail_text = f"（{' ｜ '.join(detail_parts)}）" if detail_parts else ""

            info_col, del_col = st.columns([5.5, 1.0])
            with info_col:
                st.write(f"- **{row['date_str']}** ｜ {group_prefix}{row['activity_name']}{detail_text}")
            with del_col:
                ev_id_str = str(row.get("event_id", idx))
                if st.button("移除", key=f"del_cal_{ev_id_str}_{idx}", use_container_width=True):
                    st.session_state.confirmed_events = [
                        item for item in st.session_state.confirmed_events
                        if str(item.get("event_id")) != ev_id_str
                    ]
                    st.rerun()

    st.write("")
    ics_data = generate_ics_text(cal_df_raw)
    st.download_button(
        label="下載行事曆檔案 (.ics)",
        data=ics_data,
        file_name="kpop_calendar.ics",
        mime="text/calendar",
    )


# -------------------------
# 初始化 Session State 與自訂 CSS 排版
# -------------------------
if "current_page" not in st.session_state:
    st.session_state.current_page = "search"
if "confirmed_events" not in st.session_state:
    st.session_state.confirmed_events = []
if "selected_budget_ids" not in st.session_state:
    st.session_state.selected_budget_ids = set()
if "search_group" not in st.session_state:
    st.session_state.search_group = "IVE"
if "search_types" not in st.session_state:
    st.session_state.search_types = ["演唱會", "見面會", "專輯"]

st.markdown("""
<style>
    /* 左側邊欄背景與邊框 */
    [data-testid="stSidebar"] {
        background-color: #E2E2E2;
        border-right: 1px solid #999999;
    }

    /* 數據卡片外框（已選項目、總花費、剩餘預算） */
    .metric-card {
        border: 1.5px solid #333333;
        border-radius: 15px;
        padding: 15px 20px;
        background-color: #FFFFFF;
        margin-bottom: 10px;
    }
    .metric-label {
        font-size: 16px;
        color: #111111;
        margin-bottom: 8px;
    }
    .metric-value {
        font-size: 30px;
        font-weight: 600;
        text-align: center;
        color: #000000;
    }

    /* 預算狀態橫幅 */
    .status-banner-ok {
        background-color: #C8FFFF;
        border: 1.5px solid #333333;
        border-radius: 6px;
        padding: 8px 12px;
        text-align: center;
        font-size: 16px;
        font-weight: 500;
        color: #000000;
        margin: 10px 0 20px 0;
    }
    .status-banner-over {
        background-color: #FFD6D6;
        border: 1.5px solid #CC0000;
        border-radius: 6px;
        padding: 8px 12px;
        text-align: center;
        font-size: 16px;
        font-weight: 500;
        color: #990000;
        margin: 10px 0 20px 0;
    }
    .status-banner-info {
        background-color: #F2F4F4;
        border: 1.5px solid #666666;
        border-radius: 6px;
        padding: 8px 12px;
        text-align: center;
        font-size: 16px;
        font-weight: 500;
        color: #222222;
        margin: 10px 0 20px 0;
    }

    /* 淺藍底黑框按鈕樣式 */
    div.stButton > button, div.stDownloadButton > button {
        background-color: #C8FFFF;
        color: #000000;
        border: 1.5px solid #333333;
        border-radius: 6px;
        font-size: 17px;
        font-weight: 500;
        padding: 0.4rem 1rem;
        width: 100%;
    }
    div.stButton > button:hover, div.stDownloadButton > button:hover {
        background-color: #A6F2F2;
        border-color: #000000;
        color: #000000;
    }
</style>
""", unsafe_allow_html=True)

# 額外樣式修正：增加網頁頂部留白、防止標題與表格文字被切斷
st.markdown("""
<style>
/* 1. 增加頁面頂部安全距離，避免最上方標題被瀏覽器或工具列切到 */
.block-container {
    padding-top: 3rem !important;
}

/* 2. 確保所有標題文字自動換行、不被水平截斷 */
h1, h2, h3, h4 {
    white-space: normal !important;
    overflow: visible !important;
    line-height: 1.4 !important;
}

/* 3. 讓月曆與資料表格儲存格文字完整顯示不被省略號截斷 */
[data-testid="stDataFrame"] td, [data-testid="stDataFrame"] th {
    white-space: normal !important;
    word-break: break-word !important;
}

/* 讓側邊欄的數字輸入框與文字輸入框反白（純白底＋清楚黑框） */
[data-testid="stSidebar"] [data-testid="stNumberInput"] > div > div,
[data-testid="stSidebar"] [data-testid="stTextInput"] > div > div > input {
    background-color: #FFFFFF !important;
    color: #000000 !important;
    border: 1.5px solid #333333 !important;
    border-radius: 8px !important;
}

/* 數字輸入框右側 +/- 按鈕背景與白底融合 */
[data-testid="stSidebar"] [data-testid="stNumberInput"] button {
    background-color: #F5F5F5 !important;
    color: #000000 !important;
    border-color: #CCCCCC !important;
}

/* 點擊輸入時加深邊框，提示目前正在輸入 */
[data-testid="stSidebar"] [data-testid="stNumberInput"] > div > div:focus-within,
[data-testid="stSidebar"] [data-testid="stTextInput"] > div > div > input:focus {
    border-color: #000000 !important;
    box-shadow: 0 0 0 2px rgba(0, 200, 200, 0.35) !important;
}
</style>
""", unsafe_allow_html=True)

df_all = load_events(CSV_PATH)

# 若目前在個人網頁行事曆頁
if st.session_state.current_page == "calendar":
    render_personal_calendar(st.session_state.confirmed_events)
    st.stop()

# -------------------------
# 左側邊欄：Search Settings
# -------------------------
with st.sidebar:
    st.markdown("## Search Settings")

    budget_limit = st.number_input(
        "請輸入總預算（NT$）",
        min_value=0,
        value=15000,
        step=1000,
    )

    group_input = st.text_input(
        "團體名稱（留空顯示全部）",
        value=st.session_state.search_group,
        placeholder="例如：IVE、TWICE、EXO",
    )

    st.markdown("活動類型")
    chk_concert = st.checkbox("演唱會", value="演唱會" in st.session_state.search_types)
    chk_fanmeeting = st.checkbox("見面會", value="見面會" in st.session_state.search_types)
    chk_album = st.checkbox("專輯", value="專輯" in st.session_state.search_types)

    st.write("")
    if st.button("搜尋活動", use_container_width=True):
        st.session_state.search_group = group_input.strip()
        picked_types = []
        if chk_concert:
            picked_types.append("演唱會")
        if chk_fanmeeting:
            picked_types.append("見面會")
        if chk_album:
            picked_types.append("專輯")
        st.session_state.search_types = picked_types

    st.divider()
    if st.button("清除已選預算項目", use_container_width=True):
        st.session_state.selected_budget_ids = set()
        for k in list(st.session_state.keys()):
            if k.startswith("chk_event_"):
                st.session_state[k] = False
        st.rerun()

    if st.button(f"查看個人行事曆（{len(st.session_state.confirmed_events)}）", use_container_width=True):
        st.session_state.current_page = "calendar"
        st.rerun()

# -------------------------
# 篩選未來半年內活動與專輯
# -------------------------
active_group = st.session_state.search_group
active_types = st.session_state.search_types
matched_groups = find_group(df_all, active_group) if active_group else []

if df_all.empty or not active_types:
    filtered_events = df_all.iloc[0:0].copy()
elif not active_group:
    all_groups = sorted(df_all["group"].dropna().unique().tolist())
    filtered_events = search_events(df_all, all_groups, months=6)
    filtered_events = filtered_events[filtered_events["type"].isin(active_types)].reset_index(drop=True)
elif not matched_groups:
    filtered_events = df_all.iloc[0:0].copy()
else:
    filtered_events = search_events(df_all, matched_groups, months=6)
    filtered_events = filtered_events[filtered_events["type"].isin(active_types)].reset_index(drop=True)

# -------------------------
# 右側主畫面：K-POP Planner
# -------------------------
st.markdown("# K-POP Planner")
st.markdown("##### 韓團活動資訊整合與預算規劃系統（未來半年內）")
st.write("")

selected_df = (
    df_all[df_all["event_id"].isin(st.session_state.selected_budget_ids)]
    if (not df_all.empty and st.session_state.selected_budget_ids)
    else df_all.iloc[0:0]
)
total_count = len(selected_df)
total_cost = int(selected_df["price"].sum()) if not selected_df.empty else 0
remaining_budget = int(budget_limit) - total_cost

# 1. 上方三張數據卡片
c1, c2, c3 = st.columns(3)
with c1:
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-label">已勾選項目</div>
        <div class="metric-value">{total_count} 項</div>
    </div>
    """, unsafe_allow_html=True)

with c2:
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-label">總花費</div>
        <div class="metric-value">NT$ {total_cost:,}</div>
    </div>
    """, unsafe_allow_html=True)

with c3:
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-label">剩餘預算</div>
        <div class="metric-value">NT$ {remaining_budget:,}</div>
    </div>
    """, unsafe_allow_html=True)

# 2. 預算比較狀態橫幅
if total_count == 0:
    st.markdown('<div class="status-banner-info">請先勾選想參加的活動或專輯。</div>', unsafe_allow_html=True)
elif total_cost > budget_limit:
    exceeded = total_cost - int(budget_limit)
    st.markdown(
        f'<div class="status-banner-over">總花費已超出預算！超出金額：NT$ {exceeded:,}</div>',
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        f'<div class="status-banner-ok">計畫可執行！剩餘預算：NT$ {remaining_budget:,}</div>',
        unsafe_allow_html=True,
    )

# 3. 近期活動與專輯勾選清單
display_group = ", ".join(matched_groups) if matched_groups else (active_group or "所有團體")
st.markdown(f"### {display_group} 近期活動與專輯")

if df_all.empty:
    st.info("目前尚無活動資料，請確認 activities.csv 是否已產生。")
elif active_group and not matched_groups:
    st.warning(f'找不到符合「{active_group}」的團體，請檢查拼字或更換關鍵字。')
elif filtered_events.empty:
    st.info("未來半年內找不到符合目前條件的活動或專輯，請調整左側搜尋設定。")
else:
    if matched_groups and [g.lower() for g in matched_groups] != [active_group.lower()]:
        st.caption("已為您比對並顯示：" + ", ".join(matched_groups))

    with st.container(border=True):
        h1, h2, h3, h4, h5 = st.columns([0.65, 3.0, 1.1, 1.3, 1.25])
        h2.markdown("**團體與活動／專輯名稱**")
        h3.markdown("**類型**")
        h4.markdown("**日期**")
        h5.markdown("**價格**")
        st.divider()

        selection_changed = False
        rows_list = list(filtered_events.iterrows())
        for idx, (_, row) in enumerate(rows_list):
            ev_id = str(row["event_id"])
            chk_key = f"chk_event_{ev_id}"
            is_selected = ev_id in st.session_state.selected_budget_ids

            r1, r2, r3, r4, r5 = st.columns([0.65, 3.0, 1.1, 1.3, 1.25])
            with r1:
                checked = st.checkbox("", value=is_selected, key=chk_key, label_visibility="collapsed")
            with r2:
                st.write(f"**{row['group']}**｜{row['activity_name']}")
            with r3:
                st.write(str(row["type"]))
            with r4:
                st.write(row["date"].strftime("%Y/%m/%d"))
            with r5:
                st.write(format_price_text(row["price"]))

            if checked and not is_selected:
                st.session_state.selected_budget_ids.add(ev_id)
                selection_changed = True
            elif not checked and is_selected:
                st.session_state.selected_budget_ids.discard(ev_id)
                selection_changed = True

            if idx < len(rows_list) - 1:
                st.markdown("<hr style='margin: 6px 0; border-top: 1px solid #DDD;'>", unsafe_allow_html=True)

        if selection_changed:
            st.rerun()

st.write("")

# 4. 加入行事曆按鈕（合併既有項目，不覆蓋先前加入的活動）
if st.button("將選取的活動加入行事曆", use_container_width=True):
    if not st.session_state.selected_budget_ids:
        st.warning("請先勾選想參加的活動或專輯。")
    else:
        picked = df_all[df_all["event_id"].isin(st.session_state.selected_budget_ids)].copy()
        picked["date"] = picked["date"].dt.strftime("%Y-%m-%d")
        new_records = picked.to_dict("records")

        merged_by_id = {}
        for item in st.session_state.confirmed_events:
            merged_by_id[str(item.get("event_id"))] = item
        for item in new_records:
            merged_by_id[str(item.get("event_id"))] = item

        st.session_state.confirmed_events = list(merged_by_id.values())
        st.session_state.current_page = "calendar"
        st.rerun()
