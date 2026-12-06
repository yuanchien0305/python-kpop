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
    top_col1, top_col2 = st.columns([3.5, 1.5])
    with top_col1:
        st.subheader("個人網頁行事曆")
    with top_col2:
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
        for _, row in month_df.iterrows():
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
            st.write(f"- **{row['date_str']}** ｜ {group_prefix}{row['activity_name']}{detail_text}")

    st.write("")
    ics_data = generate_ics_text(cal_df_raw)
    st.download_button(
        label="下載行事曆檔案 (.ics)",
        data=ics_data,
        file_name="kpop_calendar.ics",
        mime="text/calendar",
    )


# -------------------------
# 初始化 Session State 與樣式
# -------------------------
if "current_page" not in st.session_state:
    st.session_state.current_page = "search"
if "selected_events" not in st.session_state:
    st.session_state.selected_events = set()
if "confirmed_events" not in st.session_state:
    st.session_state.confirmed_events = []

st.markdown("""
<style>
.block-container {
    padding-top: 1rem;
}
[data-testid="stMetric"] {
    border: 1px solid #888;
    border-radius: 12px;
    padding: 12px;
}
</style>
""", unsafe_allow_html=True)

df_all = load_events(CSV_PATH)

# 若目前在個人網頁行事曆頁
if st.session_state.current_page == "calendar":
    render_personal_calendar(st.session_state.confirmed_events)
    st.stop()

# -------------------------
# 主畫面：搜尋設定、勾選算預算、加入行事曆
# -------------------------
left, right = st.columns([1, 2.2])

with left:
    st.markdown("## Search Settings")

    budget = st.number_input(
        "請輸入總預算（NT$）",
        min_value=0,
        value=15000,
        step=1000,
    )

    group_input = st.text_input(
        "團體名稱",
        value="IVE",
        placeholder="例如：IVE、TWICE、EXO",
    )

    st.write("活動類型")
    show_concert = st.checkbox("演唱會", value=True)
    show_fanmeeting = st.checkbox("見面會", value=True)
    show_album = st.checkbox("專輯", value=True)

    st.button("搜尋活動", use_container_width=True)

    st.divider()
    if st.button(f"查看個人行事曆（{len(st.session_state.confirmed_events)}）", use_container_width=True):
        st.session_state.current_page = "calendar"
        st.rerun()

# 篩選團體與半年內活動／專輯
matched_groups = find_group(df_all, group_input) if group_input.strip() else []
selected_types = []
if show_concert:
    selected_types.append("演唱會")
if show_fanmeeting:
    selected_types.append("見面會")
if show_album:
    selected_types.append("專輯")

if df_all.empty:
    filtered_events = df_all.copy()
elif not group_input.strip():
    all_groups = sorted(df_all["group"].dropna().unique().tolist())
    filtered_events = search_events(df_all, all_groups, months=6)
    filtered_events = filtered_events[filtered_events["type"].isin(selected_types)].reset_index(drop=True)
elif not matched_groups:
    filtered_events = df_all.iloc[0:0].copy()
else:
    filtered_events = search_events(df_all, matched_groups, months=6)
    filtered_events = filtered_events[filtered_events["type"].isin(selected_types)].reset_index(drop=True)

# 計算目前勾選項目的總花費與數量（依所有曾勾選的 event_id 計算，避免切換搜尋時漏算）
if not df_all.empty and st.session_state.selected_events:
    selected_all_df = df_all[df_all["event_id"].isin(st.session_state.selected_events)]
else:
    selected_all_df = df_all.iloc[0:0]

total = int(selected_all_df["price"].sum()) if not selected_all_df.empty else 0
count = len(selected_all_df)
remaining = int(budget) - total

with right:
    st.title("K-POP Planner")
    st.caption("韓團活動資訊整合與預算規劃系統（未來半年內）")

    # 預算計算結果卡片
    st.subheader("預算計算結果")
    m1, m2, m3 = st.columns(3)
    m1.metric("已勾選項目", f"{count} 項")
    m2.metric("總花費", f"NT$ {total:,}")
    m3.metric("剩餘預算", f"NT$ {remaining:,}")

    if count == 0:
        st.info("請先勾選想參加的活動或專輯。")
    elif total > budget:
        exceeded = total - budget
        st.error(f"總花費已超出預算！超出金額：NT$ {exceeded:,}")
    else:
        st.success(f"計畫可執行！剩餘預算：NT$ {remaining:,}")

    # 顯示搜尋結果與勾選清單
    heading_group = ", ".join(matched_groups) if matched_groups else (group_input.strip() or "全部團體")
    st.subheader(f"{heading_group} 近期活動與專輯")

    if df_all.empty:
        st.warning("目前尚無活動資料，請確認 activities.csv 是否已產生。")
    elif group_input.strip() and not matched_groups:
        st.warning(f'找不到符合「{group_input.strip()}」的團體，請檢查拼字或更換關鍵字。')
    elif filtered_events.empty:
        st.info("在未來半年內找不到符合目前類型篩選的活動或專輯。")
    else:
        if matched_groups and [g.lower() for g in matched_groups] != [group_input.strip().lower()]:
            st.caption("已為您比對並顯示：" + ", ".join(matched_groups))

        h1, h2, h3, h4, h5 = st.columns([2.8, 1.2, 1.3, 1.5, 1.2])
        h1.write("**活動／專輯名稱**")
        h2.write("**類型**")
        h3.write("**日期**")
        h4.write("**場地**")
        h5.write("**價格**")
        st.divider()

        for _, row in filtered_events.iterrows():
            ev_id = str(row["event_id"])
            key = f"event_{ev_id}"
            if key not in st.session_state:
                st.session_state[key] = ev_id in st.session_state.selected_events

            c1, c2, c3, c4, c5 = st.columns([2.8, 1.2, 1.3, 1.5, 1.2])
            with c1:
                label = f"{row['group']}｜{row['activity_name']}"
                checked = st.checkbox(label, key=key)
            with c2:
                st.write(str(row["type"]))
            with c3:
                st.write(row["date"].strftime("%Y/%m/%d"))
            with c4:
                venue_val = row["venue"] if "venue" in row and pd.notna(row["venue"]) and str(row["venue"]).strip() else "-"
                st.write(str(venue_val))
            with c5:
                st.write(format_price_text(row["price"]))

            if checked:
                st.session_state.selected_events.add(ev_id)
            else:
                st.session_state.selected_events.discard(ev_id)

    st.divider()

    # 將勾選項目存入 confirmed_events 並切換至個人網頁行事曆
    if st.button("將選取的活動加入行事曆", use_container_width=True, type="primary"):
        if df_all.empty or not st.session_state.selected_events:
            st.warning("請先勾選想參加的活動或專輯。")
        else:
            picked = df_all[df_all["event_id"].isin(st.session_state.selected_events)].copy()
            picked["date"] = picked["date"].dt.strftime("%Y-%m-%d")
            st.session_state.confirmed_events = picked.to_dict("records")
            st.session_state.current_page = "calendar"
            st.rerun()
