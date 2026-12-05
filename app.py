import streamlit as st
import pandas as pd

# 頁面基本設定
st.set_page_config(page_title="K-POP Planner", layout="wide")

# 自訂 CSS 以貼近設計稿的視覺風格
st.markdown("""
<style>
    /* 側邊欄背景與字體 */
    [data-testid="stSidebar"] {
        background-color: #E2E2E2;
        border-right: 1px solid #999999;
    }
    
    /* 數據卡片外框 (已選活動、總花費、剩餘預算) */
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

    /* 預算狀態提示條 */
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

    /* 按鈕樣式 (淺藍底黑框) */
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

# 模擬資料庫
MOCK_EVENTS = [
    {"團體": "Twice", "類型": "演唱會", "活動名稱": "台北演唱會", "日期": "01/16", "票價": 5800},
    {"團體": "Twice", "類型": "演唱會", "活動名稱": "高雄演唱會", "日期": "02/20", "票價": 4200},
    {"團體": "Twice", "類型": "見面會", "活動名稱": "台北見面會", "日期": "03/13", "票價": 6500},
    {"團體": "aespa", "類型": "演唱會", "活動名稱": "台北演唱會", "日期": "04/10", "票價": 6200},
    {"團體": "SEVENTEEN", "類型": "見面會", "活動名稱": "高雄見面會", "日期": "05/02", "票價": 5500},
]

# 初始化 Session State
if "search_group" not in st.session_state:
    st.session_state.search_group = "Twice"
if "search_types" not in st.session_state:
    st.session_state.search_types = ["演唱會", "見面會"]

# --- 左側邊欄：Search Settings ---
with st.sidebar:
    st.markdown("## Search Settings")
    
    budget_limit = st.number_input(
        "預算上限", 
        min_value=0, 
        value=15000, 
        step=500
    )
    
    group_input = st.text_input("團體名稱", value=st.session_state.search_group)
    
    st.markdown("活動類型")
    type_concert = st.checkbox("演唱會", value=True)
    type_fanmeeting = st.checkbox("見面會", value=True)
    
    st.write("")  # 間距
    if st.button("搜尋活動"):
        st.session_state.search_group = group_input
        selected_types = []
        if type_concert:
            selected_types.append("演唱會")
        if type_fanmeeting:
            selected_types.append("見面會")
        st.session_state.search_types = selected_types

# --- 右側主畫面：K-POP Planner ---
st.markdown("# K-POP Planner")
st.markdown("##### 韓團活動資訊整合與預算規劃系統")
st.write("")

# 篩選符合條件的活動
filtered_events = [
    ev for ev in MOCK_EVENTS
    if st.session_state.search_group.lower() in ev["團體"].lower()
    and ev["類型"] in st.session_state.search_types
]

# 先計算目前勾選狀態，以便上方卡片即時更新
selected_events = []
for i, ev in enumerate(filtered_events):
    key = f"chk_{ev['團體']}_{ev['活動名稱']}_{ev['日期']}"
    # 預設勾選前兩場以符合示意圖初始畫面
    default_val = True if i < 2 else False
    if key not in st.session_state:
        st.session_state[key] = default_val
    if st.session_state[key]:
        selected_events.append(ev)

total_count = len(selected_events)
total_cost = sum(ev["票價"] for ev in selected_events)
remaining_budget = budget_limit - total_cost

# 1. 上方三張統計卡片
col1, col2, col3 = st.columns(3)
with col1:
    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-label">已選活動</div>
        <div class="metric-value">{total_count}場</div>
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
    st.markdown(f'<div class="status-banner-over">已超出預算 {abs(remaining_budget):,} 元，請調整活動選擇</div>', unsafe_allow_html=True)

# 3. 近期活動列表
display_group = st.session_state.search_group if st.session_state.search_group else "所有團體"
st.markdown(f"### {display_group}近期活動")

if not filtered_events:
    st.info("找不到符合條件的活動，請調整左側搜尋設定。")
else:
    # 使用有邊框的容器模擬表格外框
    with st.container(border=True):
        # 表頭
        h_col1, h_col2, h_col3, h_col4 = st.columns([0.8, 3, 2, 2])
        h_col2.markdown("**活動名稱**")
        h_col3.markdown("**日期**")
        h_col4.markdown("**票價**")
        st.divider()

        # 活動列
        for idx, ev in enumerate(filtered_events):
            key = f"chk_{ev['團體']}_{ev['活動名稱']}_{ev['日期']}"
            r_col1, r_col2, r_col3, r_col4 = st.columns([0.8, 3, 2, 2])
            
            with r_col1:
                st.checkbox("", key=key, label_visibility="collapsed")
            with r_col2:
                st.write(ev["活動名稱"])
            with r_col3:
                st.write(ev["日期"])
            with r_col4:
                st.write(f"{ev['票價']:,}")
            
            if idx < len(filtered_events) - 1:
                st.markdown("<hr style='margin: 6px 0; border-top: 1px solid #DDD;'>", unsafe_allow_html=True)

st.write("")

# 4. 底部行事曆按鈕 (產生簡易 .ics 檔案供下載匯入)
def generate_ics(events):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//KPOP Planner//TW"]
    for ev in events:
        mm, dd = ev["日期"].split("/")
        date_str = f"2026{mm}{dd}"
        lines.extend([
            "BEGIN:VEVENT",
            f"SUMMARY:{ev['團體']} - {ev['活動名稱']}",
            f"DTSTART;VALUE=DATE:{date_str}",
            f"DESCRIPTION:票價 {ev['票價']} 元",
            "END:VEVENT"
        ])
    lines.append("END:VCALENDAR")
    return "\n".join(lines)

if selected_events:
    ics_data = generate_ics(selected_events)
    st.download_button(
        label="將選取的活動加入行事曆",
        data=ics_data,
        file_name="kpop_events.ics",
        mime="text/calendar"
    )
else:
    st.button("將選取的活動加入行事曆", disabled=True)