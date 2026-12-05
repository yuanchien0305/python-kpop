from datetime import date, timedelta
import pandas as pd
import streamlit as st
from scraper import CSV_PATH, DB_PATH, auto_update_if_stale

# 1. 頁面設定只能呼叫一次且放在最前面
st.set_page_config(page_title="K-POP Planner", layout="wide")

# 2. 只在初次載入頁面時檢查快取；勾選活動或搜尋時不會重跑爬蟲
if "scraper_checked" not in st.session_state:
    auto_update_if_stale(db_path=DB_PATH, csv_path=CSV_PATH, max_age_hours=6)
    st.session_state["scraper_checked"] = True

# 3. 讀取爬蟲產出的 activities.csv
try:
    df = pd.read_csv(CSV_PATH)
except FileNotFoundError:
    df = pd.DataFrame(columns=["event_id", "group", "activity_name", "date", "type", "price"])

if not df.empty:
    df["price"] = pd.to_numeric(df["price"], errors="coerce").fillna(0).astype(int)
    df["date"] = df["date"].astype(str)

# 自訂 CSS 外觀
st.markdown("""
<style>
    [data-testid="stSidebar"] {
        background-color: #E2E2E2;
        border-right: 1px solid #999999;
    }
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
        font-size: 32px;
        font-weight: 600;
        text-align: center;
        color: #000000;
    }
    .status-banner-ok {
        background-color: #C8FFFF;
        border: 1.5px solid #333333;
        border-radius: 6px;
        padding: 8px;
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
        padding: 8px;
        text-align: center;
        font-size: 16px;
        font-weight: 500;
        color: #990000;
        margin: 10px 0 20px 0;
    }
    div.stButton > button, div.stDownloadButton > button {
        background-color: #C8FFFF;
        color: #000000;
        border: 1.5px solid #333333;
        border-radius: 6px;
        font-size: 18px;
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

# 初始化搜尋條件狀態
if "search_group" not in st.session_state:
    st.session_state.search_group = ""
if "search_types" not in st.session_state:
    st.session_state.search_types = ["演唱會", "見面會", "專輯"]
if "only_six_months" not in st.session_state:
    st.session_state.only_six_months = True

# --- 左側邊欄：Search Settings ---
with st.sidebar:
    st.markdown("## Search Settings")

    budget_limit = st.number_input(
        "預算上限",
        min_value=0,
        value=15000,
        step=500,
    )

    group_input = st.text_input(
        "團體名稱（留空顯示全部）",
        value=st.session_state.search_group,
        placeholder="例如：EXO、STRAY KIDS、TWICE",
    )

    st.markdown("活動類型")
    type_concert = st.checkbox("演唱會", value="演唱會" in st.session_state.search_types)
    type_fanmeeting = st.checkbox("見面會", value="見面會" in st.session_state.search_types)
    type_album = st.checkbox("專輯", value="專輯" in st.session_state.search_types)

    six_months_chk = st.checkbox("僅顯示未來半年內（約 183 天）", value=st.session_state.only_six_months)

    st.write("")
    if st.button("搜尋活動"):
        st.session_state.search_group = group_input.strip()
        selected_types = []
        if type_concert:
            selected_types.append("演唱會")
        if type_fanmeeting:
            selected_types.append("見面會")
        if type_album:
            selected_types.append("專輯")
        st.session_state.search_types = selected_types
        st.session_state.only_six_months = six_months_chk

# --- 篩選資料 ---
filtered_df = df.copy()
if not filtered_df.empty:
    if st.session_state.search_group:
        filtered_df = filtered_df[
            filtered_df["group"].astype(str).str.contains(
                st.session_state.search_group, case=False, na=False
            )
        ]

    if st.session_state.search_types:
        filtered_df = filtered_df[filtered_df["type"].isin(st.session_state.search_types)]
    else:
        filtered_df = filtered_df.iloc[0:0]

    if st.session_state.only_six_months:
        today_str = date.today().strftime("%Y-%m-%d")
        six_month_str = (date.today() + timedelta(days=183)).strftime("%Y-%m-%d")
        filtered_df = filtered_df[
            (filtered_df["date"] >= today_str) & (filtered_df["date"] <= six_month_str)
        ]

# --- 右側主畫面 ---
st.markdown("# K-POP Planner")
st.markdown("##### 韓團活動資訊整合與預算規劃系統")
st.write("")

# 先計算勾選項目，讓上方統計卡片即時更新
selected_rows = []
for _, row in filtered_df.iterrows():
    chk_key = f"chk_event_{int(row['event_id'])}"
    if chk_key not in st.session_state:
        st.session_state[chk_key] = False
    if st.session_state[chk_key]:
        selected_rows.append(row.to_dict())

selected_df = pd.DataFrame(selected_rows)
total_count = len(selected_rows)
total_cost = int(selected_df["price"].sum()) if not selected_df.empty else 0
remaining_budget = int(budget_limit) - total_cost

# 1. 上方三張統計卡片
col1, col2, col3 = st.columns(3)
with col1:
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-label">已選項目</div>
        <div class="metric-value">{total_count}項</div>
    </div>
    """, unsafe_allow_html=True)

with col2:
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-label">總花費</div>
        <div class="metric-value">{total_cost:,}</div>
    </div>
    """, unsafe_allow_html=True)

with col3:
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-label">剩餘預算</div>
        <div class="metric-value">{remaining_budget:,}</div>
    </div>
    """, unsafe_allow_html=True)

# 2. 預算狀態橫幅
if remaining_budget >= 0:
    st.markdown('<div class="status-banner-ok">未超出預算，計劃可行</div>', unsafe_allow_html=True)
else:
    st.markdown(
        f'<div class="status-banner-over">已超出預算 {abs(remaining_budget):,} 元，請調整活動或專輯選擇</div>',
        unsafe_allow_html=True,
    )

# 3. 近期活動與專輯列表
display_group = st.session_state.search_group if st.session_state.search_group else "所有團體"
st.markdown(f"### {display_group} 近期項目")

if filtered_df.empty:
    st.info("找不到符合條件的活動或專輯，請調整左側搜尋設定。")
else:
    with st.container(border=True):
        h_col1, h_col2, h_col3, h_col4, h_col5 = st.columns([0.7, 1.3, 3.2, 1.6, 1.4])
        h_col2.markdown("**團體**")
        h_col3.markdown("**項目名稱**")
        h_col4.markdown("**日期**")
        h_col5.markdown("**價格**")
        st.divider()

        rows_list = list(filtered_df.iterrows())
        for idx, (_, row) in enumerate(rows_list):
            ev_id = int(row["event_id"])
            chk_key = f"chk_event_{ev_id}"
            r_col1, r_col2, r_col3, r_col4, r_col5 = st.columns([0.7, 1.3, 3.2, 1.6, 1.4])

            with r_col1:
                st.checkbox("", key=chk_key, label_visibility="collapsed")
            with r_col2:
                st.write(f"{row['group']} ({row['type']})")
            with r_col3:
                st.write(row["activity_name"])
            with r_col4:
                st.write(row["date"])
            with r_col5:
                price_val = int(row["price"])
                price_text = "票價待公布" if (row["type"] != "專輯" and price_val == 0) else f"NT${price_val:,}"
                st.write(price_text)

            if idx < len(rows_list) - 1:
                st.markdown("<hr style='margin: 6px 0; border-top: 1px solid #DDD;'>", unsafe_allow_html=True)

st.write("")


# 4. 產生 .ics 行事曆檔案（相容 YYYY-MM-DD 格式）
def generate_ics(events_list: list[dict]) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//KPOP Planner//TW"]
    for ev in events_list:
        clean_date = str(ev["date"]).replace("-", "")[:8]
        if len(clean_date) == 8 and clean_date.isdigit():
            lines.extend([
                "BEGIN:VEVENT",
                f"SUMMARY:[{ev['type']}] {ev['group']} - {ev['activity_name']}",
                f"DTSTART;VALUE=DATE:{clean_date}",
                f"DESCRIPTION:價格 NT${int(ev['price']):,}",
                "END:VEVENT",
            ])
    lines.append("END:VCALENDAR")
    return "\n".join(lines)


if selected_rows:
    ics_data = generate_ics(selected_rows)
    st.download_button(
        label="將選取的項目加入行事曆（下載 .ics）",
        data=ics_data,
        file_name="kpop_events.ics",
        mime="text/calendar",
    )
else:
    st.button("將選取的項目加入行事曆（下載 .ics）", disabled=True)
