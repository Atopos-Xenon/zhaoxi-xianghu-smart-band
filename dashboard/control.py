import streamlit as st
import pandas as pd
import numpy as np
import pydeck as pdk
import streamlit.components.v1 as components
import datetime
import plotly.graph_objects as go
import requests
from zoneinfo import ZoneInfo

API_BASE_URL = "http://127.0.0.1:5000/api/v1"
REFRESH_SECONDS = 5
LOCAL_TIMEZONE = ZoneInfo("Asia/Shanghai")

# ================= 1. 页面全局配置 =================
st.set_page_config(
    page_title="朝夕相护 - 智能调度指挥中心", 
    page_icon="🚨", 
    layout="wide", 
    initial_sidebar_state="expanded"
)

# ================= 2. 状态机与持久化数据初始化 =================
if 'map_center' not in st.session_state:
    st.session_state.map_center = [116.4074, 39.9042]
if 'map_zoom' not in st.session_state:
    st.session_state.map_zoom = 13.0
if 'processing_events' not in st.session_state:
    st.session_state.processing_events = []

STATUS_COLORS = {
    '正常': [0, 229, 255, 180],
    '静止预警': [255, 165, 0, 240],
    'SOS呼救': [255, 50, 50, 240],
    '离线': [100, 116, 139, 180],
}


def request_json(path, method="GET"):
    response = requests.request(method, f"{API_BASE_URL}{path}", timeout=2)
    response.raise_for_status()
    if response.content:
        return response.json()
    return None


def parse_local_time(value):
    timestamp = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(timestamp):
        return pd.Timestamp.now(tz=LOCAL_TIMEZONE)
    return timestamp.tz_convert(LOCAL_TIMEZONE)


def alert_status(alert_type):
    if alert_type == "sos":
        return "SOS呼救"
    return "静止预警"


def load_live_data():
    devices = request_json("/devices/latest") or []
    alerts = request_json("/alerts") or []
    unresolved = [item for item in alerts if not item.get("resolved")]
    active_by_device = {}
    for item in unresolved:
        device_id = item["device_id"]
        if device_id not in active_by_device or item["alert_type"] == "sos":
            active_by_device[device_id] = item

    now = pd.Timestamp.now(tz=LOCAL_TIMEZONE)
    rows = []
    for device in devices:
        timestamp = parse_local_time(device["last_update"])
        age_seconds = max(0, (now - timestamp).total_seconds())
        active_alert = active_by_device.get(device["device_id"])
        if active_alert:
            status = alert_status(active_alert["alert_type"])
        elif age_seconds > 60:
            status = "离线"
        else:
            status = "正常"

        heart_rate = int(device.get("heart_rate") or 0)
        rows.append({
            "id": device["device_id"],
            "lat": float(device["latitude"]),
            "lon": float(device["longitude"]),
            "status": status,
            "heart_rate": heart_rate,
            "acceleration": float(device.get("acceleration") or 0),
            "timestamp": timestamp,
            "age_seconds": age_seconds,
            "color": STATUS_COLORS[status],
            "hr_label": f"{heart_rate} bpm" if heart_rate else "-- bpm",
        })

    device_locations = {
        row["id"]: (row["lat"], row["lon"]) for row in rows
    }
    alert_rows = []
    for item in alerts:
        lat, lon = device_locations.get(item["device_id"], (39.9042, 116.4074))
        alert_rows.append({
            "alert_id": int(item["id"]),
            "id": item["device_id"],
            "lat": lat,
            "lon": lon,
            "status": alert_status(item["alert_type"]),
            "alert_type": item["alert_type"],
            "heart_rate": int(item.get("heart_rate") or 0),
            "acceleration": float(item.get("acceleration") or 0),
            "timestamp": parse_local_time(item["received_at"]),
            "resolved": bool(item.get("resolved")),
        })

    columns = ["id", "lat", "lon", "status", "heart_rate", "acceleration",
               "timestamp", "age_seconds", "color", "hr_label"]
    return pd.DataFrame(rows, columns=columns), pd.DataFrame(alert_rows)


def resolve_alert(alert_id):
    request_json(f"/alerts/{alert_id}/resolve", method="POST")


try:
    df, alert_df = load_live_data()
    api_error = None
except (requests.RequestException, ValueError, KeyError) as exc:
    df = pd.DataFrame(columns=["id", "lat", "lon", "status", "heart_rate",
                               "acceleration", "timestamp", "age_seconds",
                               "color", "hr_label"])
    alert_df = pd.DataFrame()
    api_error = str(exc)

# Reload the Streamlit page so fresh bracelet data appears without user action.
components.html(
    f"<script>setTimeout(() => window.parent.location.reload(), {REFRESH_SECONDS * 1000});</script>",
    height=0,
)

# ================= 3. 高级 CSS 与 JavaScript 视觉引擎 =================
# 注入 JavaScript 动态时间与粒子效果，增强前端科技感
components.html("""
    <div id="cyber-bg"></div>
    <script>
        // 动态创建漂浮的赛博朋克数据点 (JavaScript)
        const bg = document.getElementById('cyber-bg');
        bg.style.position = 'fixed';
        bg.style.top = '0'; bg.style.left = '0'; bg.style.width = '100vw'; bg.style.height = '100vh';
        bg.style.pointerEvents = 'none'; bg.style.zIndex = '-1';
        
        for(let i=0; i<30; i++) {
            let dot = document.createElement('div');
            dot.style.position = 'absolute';
            dot.style.width = Math.random() * 3 + 'px';
            dot.style.height = dot.style.width;
            dot.style.background = '#00E5FF';
            dot.style.left = Math.random() * 100 + 'vw';
            dot.style.top = Math.random() * 100 + 'vh';
            dot.style.opacity = Math.random() * 0.5;
            dot.style.boxShadow = '0 0 10px #00E5FF';
            dot.style.transition = 'all ' + (Math.random() * 5 + 3) + 's linear';
            bg.appendChild(dot);
            
            // 简单的 JS 动画循环
            setInterval(() => {
                dot.style.transform = `translate(${Math.random()*100 - 50}px, ${Math.random()*100 - 50}px)`;
                dot.style.opacity = Math.random() * 0.5;
            }, 3000);
        }
    </script>
""", height=0)

# 注入深度定制的 CSS 样式
st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@300;400;700&display=swap');
    
    html, body, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
        background: radial-gradient(circle at center, #071126 0%, #02050c 100%) !important;
        font-family: 'JetBrains Mono', 'Consolas', monospace !important;
        color: #C3D4E6 !important;
    }

    /* 劫持 Streamlit 原生 container，实现完美的玻璃态卡片 */
    [data-testid="stVerticalBlockBorderWrapper"] {
        background: rgba(6, 14, 30, 0.75) !important;
        backdrop-filter: blur(10px);
        border: 1px solid rgba(0, 229, 255, 0.2) !important;
        box-shadow: inset 0 0 15px rgba(0, 229, 255, 0.05);
        border-radius: 8px !important;
        transition: all 0.3s ease-in-out;
    }
    
    [data-testid="stVerticalBlockBorderWrapper"]:hover {
        border-color: rgba(0, 229, 255, 0.6) !important;
        box-shadow: inset 0 0 20px rgba(0, 229, 255, 0.1), 0 0 10px rgba(0, 229, 255, 0.2);
    }

    /* 异常报警卡片样式（呼吸灯动画） */
    @keyframes redFlash { 0%,100%{border-color:rgba(255,50,50,0.3);} 50%{border-color:rgba(255,50,50,1); box-shadow:0 0 15px rgba(255,50,50,0.4);} }
    .sos-card-cyber { border-left: 6px solid #FF3232; background: rgba(28, 10, 14, 0.85); padding: 16px; border-radius: 4px; margin-bottom: 12px; animation: redFlash 1.5s infinite; }
    
    @keyframes orangeBreathe { 0%,100%{border-color:rgba(255,165,0,0.3);} 50%{border-color:rgba(255,165,0,0.8); box-shadow:0 0 10px rgba(255,165,0,0.2);} }
    .warn-card-cyber { border-left: 6px solid #FFA500; background: rgba(24, 16, 8, 0.85); padding: 16px; border-radius: 4px; margin-bottom: 12px; animation: orangeBreathe 2.5s infinite; }
    
    .resolved-card-cyber { border-left: 6px solid #4A5568; background: rgba(10, 15, 25, 0.5); color: #718096 !important; padding: 16px; border-radius: 4px; margin-bottom: 12px; filter: grayscale(100%); }

    /* 优化全局按钮 */
    .stButton > button { border: 1px solid rgba(0, 229, 255, 0.3); background: rgba(0, 229, 255, 0.05); color: #00E5FF; border-radius: 4px; transition: all 0.2s;}
    .stButton > button:hover { border-color: #00E5FF; box-shadow: 0 0 10px rgba(0, 229, 255, 0.5); background: rgba(0, 229, 255, 0.1); color: #FFF; }
    </style>
""", unsafe_allow_html=True)

# 绘制趋势图辅助函数
def get_sparkline(color):
    fig = go.Figure(go.Scatter(y=np.random.randn(15).cumsum(), mode='lines', line=dict(color=color, width=2.5)))
    fig.update_layout(margin=dict(l=0,r=0,t=0,b=0), height=30, paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)', xaxis_visible=False, yaxis_visible=False)
    return fig

# ================= 4. 顶部导航与指标体系 =================
now_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
st.markdown(f"""
    <div style="background: rgba(9, 18, 36, 0.9); padding: 10px 20px; border-bottom: 2px solid #00E5FF; display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; border-radius: 8px;">
        <div style="display: flex; align-items: center; gap: 12px; font-weight: bold; color: #00E5FF; font-size: 1.2rem;">
            <span>🛡️ 朝夕相护智能安全控制总仓</span>
        </div>
        <div style="color: #00E5FF; font-weight: bold; font-family: monospace;">⏱️ {now_time}</div>
    </div>
""", unsafe_allow_html=True)

m_col1, m_col2, m_col3, m_col4 = st.columns(4)
with m_col1:
    st.metric(label="👥 已接入手环设备", value=f"{len(df)} 台", delta="实时设备数据")
    st.markdown("""
    <style>
    [data-testid="stMetric"] {
        color: #FFFFFF !important;
    }
    [data-testid="stMetricLabel"] {
        color: #FFFFFF !important;
    }
    [data-testid="stMetricValue"] {
        color: #FFFFFF !important;
        font-weight: bold !important;
    }
    [data-testid="stMetricDelta"] {
        color: #00E5FF !important;
    }
    </style>
    """, unsafe_allow_html=True)
    st.plotly_chart(get_sparkline('#00E5FF'), use_container_width=True, config={'displayModeBar': False})
with m_col2:
    online_count = int((df['status'] != '离线').sum()) if not df.empty else 0
    online_rate = online_count / len(df) if len(df) else 0
    st.metric(label="📶 智能手环终端在线率", value=f"{online_rate:.1%}", delta=f"在线 {online_count} 台")
    st.plotly_chart(get_sparkline('#FFA500'), use_container_width=True, config={'displayModeBar': False})
with m_col3:
    valid_hr_count = int((df['heart_rate'] > 0).sum()) if not df.empty else 0
    valid_hr_rate = valid_hr_count / len(df) if len(df) else 0
    st.metric(label="❤️ 有效心率采集率", value=f"{valid_hr_rate:.1%}", delta=f"有效 {valid_hr_count} 台")
    st.plotly_chart(get_sparkline('#00E5FF'), use_container_width=True, config={'displayModeBar': False})
with m_col4:
    active_alert_count = 0 if alert_df.empty else int((~alert_df['resolved']).sum())
    st.metric(label="🚨 未处理报警", value=f"{active_alert_count} 条", delta="需立即确认", delta_color="inverse")
    st.plotly_chart(get_sparkline('#FF3232'), use_container_width=True, config={'displayModeBar': False})

# ================= 5. 侧边栏全面监控 =================
with st.sidebar:
    st.markdown("<h3 style='color:#00E5FF;'>⚙️ SYSTEM_CONSOLE</h3><hr>", unsafe_allow_html=True)
    st.markdown("<b>📡 全网拓扑节点健康度</b>", unsafe_allow_html=True)
    st.progress(online_rate, text=f"在线节点 ({online_count} / {len(df)})")
    st.progress(1 - online_rate if len(df) else 0, text=f"离线节点 ({len(df) - online_count} / {len(df)})")
    
    st.markdown("<br><b>🔌 实时数据服务</b>", unsafe_allow_html=True)
    if api_error:
        st.error("数据服务连接失败")
        st.caption(api_error)
    else:
        st.success("API 已连接")
        st.caption(f"每 {REFRESH_SECONDS} 秒自动刷新")
    
    st.markdown("<hr>", unsafe_allow_html=True)
    layer_normal = st.checkbox("🌐 常规健康链路 (正常)", value=True)
    layer_warn = st.checkbox("⚠️ 异常静态链路 (预警)", value=True)
    layer_sos = st.checkbox("🚨 核心危机链路 (SOS)", value=True)
    layer_offline = st.checkbox("⚫ 离线设备", value=True)
    map_pitch = st.slider("🛰️ 轨道倾角观测", 0, 60, 50)

# ================= 6. 核心布局架构 =================
col_left, col_right = st.columns([7, 3], gap="large")

allowed_status = []
if layer_normal: allowed_status.append('正常')
if layer_warn: allowed_status.append('静止预警')
if layer_sos: allowed_status.append('SOS呼救')
if layer_offline: allowed_status.append('离线')
filtered_df = df[df['status'].isin(allowed_status)]

with col_left:
    # ---------------- 6.1 地图核心区 ----------------
    with st.container(height=520, border=True):
        st.markdown(f"""<div style="color:#00E5FF; font-size: 0.8rem; margin-bottom: 8px;">📍 坐标锁定: [{st.session_state.map_center[0]:.4f}, {st.session_state.map_center[1]:.4f}] | 缩放: {st.session_state.map_zoom:.1f}</div>""", unsafe_allow_html=True)
        scatter_layer = pdk.Layer(
            'ScatterplotLayer', data=filtered_df, get_position='[lon, lat]',
            get_fill_color='color', get_radius=75, pickable=True, auto_highlight=True, highlight_color=[255, 255, 255, 120]
        )
        view_state = pdk.ViewState(latitude=st.session_state.map_center[1], longitude=st.session_state.map_center[0], zoom=st.session_state.map_zoom, pitch=map_pitch)
        
        st.pydeck_chart(pdk.Deck(
            map_style='mapbox://styles/mapbox/dark-v10', layers=[scatter_layer],
            initial_view_state=view_state, tooltip={"text": "ID: {id}\n状态: {status}\n心率: {heart_rate} bpm"}, map_provider="mapbox" 
        ), use_container_width=True)

    # ---------------- 6.2 底部专业功能区 (修复空白问题) ----------------
    c1, c2, c3 = st.columns(3)
    
    with c1:
        # 使用原生的 st.container 构建卡片边界，完美适配组件
        with st.container(height=300, border=True):
            st.markdown("##### 📊 终端链路环状分布")
            if df.empty:
                st.info("尚未收到手环数据")
            else:
                status_counts = df['status'].value_counts()
                chart_colors = [STATUS_COLORS.get(label, [100, 116, 139, 180])[:3]
                                for label in status_counts.index]
                fig_donut = go.Figure(data=[go.Pie(
                    labels=status_counts.index, values=status_counts.values, hole=.7,
                    marker=dict(colors=[f"rgb({r},{g},{b})" for r, g, b in chart_colors])
                )])
                fig_donut.update_layout(
                    margin=dict(l=0, r=0, t=10, b=0), height=180, paper_bgcolor='rgba(0,0,0,0)',
                    showlegend=False, annotations=[dict(text=f"{len(df)}<br>总计", x=0.5, y=0.5, font_size=16, font_color="#00E5FF", showarrow=False)]
                )
                st.plotly_chart(fig_donut, use_container_width=True, config={'displayModeBar': False})
                st.markdown(f"<div style='text-align:center; font-size:12px;'>正常: {status_counts.get('正常',0)} | 预警: {status_counts.get('静止预警',0)} | SOS: {status_counts.get('SOS呼救',0)} | 离线: {status_counts.get('离线',0)}</div>", unsafe_allow_html=True)

    with c2:
        with st.container(height=300, border=True):
            st.markdown("##### ⏱️ 异常事件追溯轴")
            recent_events = alert_df.head(5) if not alert_df.empty else pd.DataFrame()
            if recent_events.empty:
                st.info("当前无异常事件")
            for _, row in recent_events.iterrows():
                if st.button(f"🕒 {row['timestamp'].strftime('%H:%M')} | {row['id']} [{row['status']}]", key=f"tl_{row['alert_id']}", use_container_width=True):
                    st.session_state.map_center = [row['lon'], row['lat']]
                    st.session_state.map_zoom = 16.0
                    st.rerun()

    with c3:
        with st.container(height=300, border=True):
            st.markdown("##### 🔥 生理态势风险热力域")
            risk_devices = df[df['status'].isin(['静止预警', 'SOS呼救'])]
            heatmap_layer = pdk.Layer(
                "HeatmapLayer", data=risk_devices, get_position="[lon, lat]",
                get_weight="heart_rate", opacity=0.8, radius_pixels=30,
                color_range=[[0, 229, 255], [255, 165, 0], [255, 50, 50]]
            )
            st.pydeck_chart(pdk.Deck(
                map_style='mapbox://styles/mapbox/dark-v10', layers=[heatmap_layer],
                initial_view_state=pdk.ViewState(latitude=39.9042, longitude=116.4074, zoom=10.5, pitch=0),
                map_provider="mapbox"
            ), use_container_width=True, height=200)

# ---------------- 6.3 右侧战术异常信息区 ----------------
with col_right:
    with st.container(height=835, border=True):
        st.markdown("<h3 style='color: #00E5FF; font-size: 1.2rem; margin-top: 0;'>🚨 战术异常工单池</h3>", unsafe_allow_html=True)
        
        btn1, btn2 = st.columns(2)
        if btn1.button("✅ 批量标记解决", use_container_width=True):
            try:
                if not alert_df.empty:
                    for alert_id in alert_df.loc[~alert_df['resolved'], 'alert_id']:
                        resolve_alert(int(alert_id))
                st.rerun()
            except requests.RequestException as exc:
                st.error(f"归档失败：{exc}")
        if btn2.button("🔄 立即刷新", use_container_width=True):
            st.rerun()
            
        st.markdown("<hr style='margin: 10px 0; border-color: rgba(0,229,255,0.2);'>", unsafe_allow_html=True)
        
        if alert_df.empty:
            active_alerts = pd.DataFrame()
            resolved_alerts = pd.DataFrame()
        else:
            active_alerts = alert_df[~alert_df['resolved']].copy()
            resolved_alerts = alert_df[alert_df['resolved']].copy()
        
        if not active_alerts.empty:
            for _, row in active_alerts.iterrows():
                card_class = "sos-card-cyber" if row['status'] == 'SOS呼救' else "warn-card-cyber"
                icon = "⚡ CRITICAL_SOS" if row['status'] == 'SOS呼救' else "⚠️ WARN_STATIC"
                color = "#FF3232" if row['status'] == 'SOS呼救' else "#FFA500"
                
                st.markdown(f"""
                <div class="{card_class}">
                    <div style="display:flex; justify-content:space-between; font-weight:bold; color:{color};">
                        <span>{icon} [{row['id']}]</span> <span>{row['timestamp'].strftime('%H:%M:%S')}</span>
                    </div>
                    <div style="font-size:0.85rem; margin-top:6px; font-family:monospace;">
                        🌍 坐标: {row['lon']:.4f}, {row['lat']:.4f} <br>❤️ 传感异常: {row['heart_rate']} bpm
                    </div>
                </div>
                """, unsafe_allow_html=True)
                
                act_c1, act_c3 = st.columns(2)
                if act_c1.button("🎯 雷达定位", key=f"loc_{row['alert_id']}", use_container_width=True):
                    st.session_state.map_center = [row['lon'], row['lat']]
                    st.session_state.map_zoom = 16.5
                    st.rerun()
                if act_c3.button("✅ 归档解决", key=f"res_{row['alert_id']}", use_container_width=True):
                    try:
                        resolve_alert(int(row['alert_id']))
                        st.rerun()
                    except requests.RequestException as exc:
                        st.error(f"归档失败：{exc}")
        else:
            st.success("🟢 当前无挂起告警，安全域平稳。")

        if not resolved_alerts.empty:
            st.markdown("<div style='margin-top: 20px; color: #718096; font-weight: bold;'>🔒 已归档日志</div>", unsafe_allow_html=True)
            for _, row in resolved_alerts.iterrows():
                st.markdown(f"""
                <div class="resolved-card-cyber">
                    <div style="display:flex; justify-content:space-between;">
                        <span>✅ [已处理] {row['id']}</span> <span>{row['timestamp'].strftime('%H:%M')}</span>
                    </div>
                </div>
                """, unsafe_allow_html=True)
