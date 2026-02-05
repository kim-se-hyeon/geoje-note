"""
거제시 자영업자 매출 관리 대시보드

[앱이 하는 일]
1. 로그인/회원가입 → 사장님 아이디와 관심 동네(상동동, 아주동, 옥포동, 고현동)를 DB에 저장
2. 로그인하면 → "어서오세요, [아이디] 사장님! 오늘 [내 동네] 장사 지수는 85점입니다" 환영 문구 표시
3. 실시간 혼잡도 → 로그인한 사장님 동네 카드를 맨 위에 크게 보여 줌 (비로그인 시 데이터 숨김)
4. 그 외 → 오늘의 거제 알림, 매출 요약, 상권 날씨, 매출 차트, 리뷰 분석 등
"""

import streamlit as st
from datetime import datetime, timedelta
from typing import Optional, Tuple
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
import random
import sqlite3
import hashlib
import os

# 페이지 설정 (모바일 우선)
st.set_page_config(
    page_title="거제시 매출 관리",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ============================================================
# 1단계: 데이터베이스 만들기 (users.db)
# - 유저의 [아이디, 비밀번호, 관심동네]를 저장하는 표(테이블)를 만듭니다.
# ============================================================
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "users.db")


def init_db():
    """users.db 파일이 없으면 만들고, 유저 정보를 넣을 표(테이블)를 만듭니다."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    # 아이디, 비밀번호(암호화된 값), 관심동네(선호지역) 세 개 칸을 가진 표
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            preferred_region TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def hash_password(password: str) -> str:
    """비밀번호를 그대로 저장하지 않고, 암호화된 문자열로 바꿔 줍니다. (보안)"""
    return hashlib.sha256(password.encode()).hexdigest()


def register_user(user_id: str, password: str, preferred_region: str) -> bool:
    """새 사장님을 DB에 가입시킵니다. 아이디가 이미 있으면 False를 돌려줍니다."""
    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (user_id, password_hash, preferred_region) VALUES (?, ?, ?)",
            (user_id.strip(), hash_password(password), preferred_region),
        )
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        return False


def login_user(user_id: str, password: str) -> Tuple[bool, Optional[str]]:
    """아이디·비밀번호가 맞으면 (True, 관심동네)를, 틀리면 (False, None)을 돌려줍니다."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "SELECT preferred_region FROM users WHERE user_id = ? AND password_hash = ?",
        (user_id.strip(), hash_password(password)),
    )
    row = cur.fetchone()
    conn.close()
    if row:
        return True, row[0]
    return False, None


init_db()
# 화면이 바뀌어도 "지금 로그인한 사람"을 기억하기 위한 저장소
if "user_id" not in st.session_state:
    st.session_state.user_id = None
    st.session_state.preferred_region = None

# 상단 CSS: <style> 태그 포함 문자열을 변수에 담고, st.markdown(변수, unsafe_allow_html=True)로만 출력
PAGE_CSS = """<style>
    /* 전체 배경 & 폰트 */
    @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@300;400;500;600;700&display=swap');
    
    .stApp {
        background: linear-gradient(180deg, #f8fafc 0%, #f1f5f9 100%);
        font-family: 'Noto Sans KR', -apple-system, sans-serif;
    }
    
    /* 메인 타이틀 */
    .main-title {
        color: #1e3a5f;
        font-size: 1.75rem;
        font-weight: 700;
        margin-bottom: 0.5rem;
        letter-spacing: -0.02em;
    }
    
    .main-subtitle {
        color: #64748b;
        font-size: 0.95rem;
        font-weight: 400;
        margin-bottom: 2rem;
    }
    
    /* 요약 카드 공통 스타일 */
    .summary-card {
        background: #ffffff;
        border-radius: 16px;
        padding: 1.5rem 1.75rem;
        box-shadow: 0 2px 12px rgba(30, 58, 95, 0.08);
        border: 1px solid rgba(30, 58, 95, 0.06);
        transition: box-shadow 0.2s ease, transform 0.2s ease;
        height: 140px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }
    
    .summary-card:hover {
        box-shadow: 0 8px 24px rgba(30, 58, 95, 0.12);
    }
    
    .card-label {
        color: #64748b;
        font-size: 0.875rem;
        font-weight: 500;
        margin-bottom: 0.25rem;
    }
    
    .card-value {
        color: #1e3a5f;
        font-size: 1.75rem;
        font-weight: 700;
        letter-spacing: -0.02em;
    }
    
    .card-value.accent {
        color: #2563eb;
    }
    
    .card-value.warning {
        color: #0ea5e9;
    }
    
    .card-hint {
        color: #94a3b8;
        font-size: 0.75rem;
        margin-top: 0.25rem;
    }
    
    /* 오늘의 상권 날씨 섹션 */
    .weather-section {
        background: linear-gradient(135deg, #ffffff 0%, #f0f7ff 100%);
        border-radius: 16px;
        padding: 1.75rem 2rem;
        box-shadow: 0 2px 16px rgba(30, 58, 95, 0.08);
        border: 1px solid rgba(37, 99, 235, 0.12);
        margin-top: 0.5rem;
    }
    
    .weather-title {
        color: #1e3a5f;
        font-size: 1.1rem;
        font-weight: 700;
        margin-bottom: 1rem;
        display: flex;
        align-items: center;
        gap: 0.5rem;
    }
    
    .weather-message {
        color: #334155;
        font-size: 1.05rem;
        line-height: 1.6;
        margin-bottom: 1.25rem;
        padding: 1rem 1.25rem;
        background: rgba(255,255,255,0.7);
        border-radius: 12px;
        border-left: 4px solid #2563eb;
    }
    
    .weather-data-row {
        display: flex;
        gap: 1.5rem;
        flex-wrap: wrap;
    }
    
    .weather-badge {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        padding: 0.4rem 0.75rem;
        border-radius: 8px;
        font-size: 0.85rem;
        font-weight: 500;
    }
    
    .weather-badge.tourist {
        background: #dbeafe;
        color: #1e40af;
    }
    
    .weather-badge.shipyard {
        background: #e0f2fe;
        color: #0369a1;
    }
    
    /* 오늘의 거제 알림 */
    .geoje-alert {
        background: linear-gradient(135deg, #1e40af 0%, #2563eb 100%);
        color: #fff;
        border-radius: 12px;
        padding: 1rem 1.25rem;
        margin-bottom: 1.5rem;
        box-shadow: 0 4px 14px rgba(37, 99, 235, 0.25);
        font-size: 0.95rem;
        line-height: 1.5;
    }
    
    .geoje-alert-title {
        font-weight: 700;
        margin-bottom: 0.35rem;
        font-size: 0.9rem;
        opacity: 0.95;
    }
    
    /* 리뷰 분석 섹션 */
    .review-analysis-box {
        background: #f8fafc;
        border-radius: 12px;
        padding: 1.25rem 1.5rem;
        border-left: 4px solid #2563eb;
        margin-top: 1rem;
        color: #334155;
        font-size: 0.95rem;
        line-height: 1.6;
    }
    
    /* 리뷰 카드 (테이블 대신 카드 위젯) */
    .review-card {
        background: #ffffff;
        border-radius: 14px;
        padding: 1.1rem 1.25rem;
        margin-bottom: 0.75rem;
        box-shadow: 0 2px 10px rgba(30, 58, 95, 0.06);
        border: 1px solid rgba(30, 58, 95, 0.06);
    }
    .review-card-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        margin-bottom: 0.5rem;
    }
    .review-card-date { color: #64748b; font-size: 0.9rem; font-weight: 500; }
    .review-card-stars { color: #f59e0b; font-size: 1.1rem; letter-spacing: 0.05em; }
    .review-card-text { color: #334155; font-size: 1rem; line-height: 1.55; }
    
    /* 거제 주요 지점 혼잡도 - 다크 모드 카드 리스트 (고도화) */
    .congestion-section {
        background: #1e293b;
        border-radius: 16px;
        padding: 1.25rem 1.25rem 1.5rem;
        margin: 1.5rem 0 0;
        box-shadow: 0 4px 20px rgba(0,0,0,0.15);
    }
    .congestion-section-title {
        color: #f1f5f9;
        font-size: 1.2rem;
        font-weight: 700;
        margin-bottom: 1rem;
        padding-left: 0.15rem;
    }
    .congestion-card {
        background: #1f2937;
        border-radius: 14px;
        padding: 1rem 1.2rem;
        margin-bottom: 0.65rem;
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 0.5rem 1rem;
        border: 1px solid rgba(255,255,255,0.08);
        box-shadow: 0 0 20px rgba(59, 130, 246, 0.08), inset 0 1px 0 rgba(255,255,255,0.04);
    }
    .congestion-card:last-child { margin-bottom: 0; }
    .congestion-card-name { color: #f1f5f9; font-size: 1.05rem; font-weight: 600; flex: 1; min-width: 0; }
    .congestion-card-advice { width: 100%; font-size: 0.85rem; color: #94a3b8; margin-top: 0.35rem; padding-top: 0.35rem; border-top: 1px solid rgba(255,255,255,0.06); }
    .congestion-signal {
        display: flex;
        align-items: center;
        gap: 0.35rem;
    }
    .signal-dot {
        width: 14px; height: 14px;
        border-radius: 50%;
        background: #475569;
        transition: box-shadow 0.2s, background 0.2s;
    }
    @keyframes signal-glow {
        0%, 100% { box-shadow: 0 0 8px currentColor; opacity: 1; }
        50% { box-shadow: 0 0 18px currentColor, 0 0 24px currentColor; opacity: 0.95; }
    }
    @keyframes signal-blink {
        0%, 100% { opacity: 1; box-shadow: 0 0 12px currentColor; }
        50% { opacity: 0.4; box-shadow: 0 0 6px currentColor; }
    }
    .signal-dot.on-0 { background: #22c55e; color: rgba(34,197,94,0.8); box-shadow: 0 0 12px rgba(34,197,94,0.6); animation: signal-glow 2s ease-in-out infinite; }
    .signal-dot.on-1 { background: #eab308; color: rgba(234,179,8,0.8); box-shadow: 0 0 12px rgba(234,179,8,0.6); animation: signal-glow 2s ease-in-out infinite; }
    .signal-dot.on-2 { background: #f97316; color: rgba(249,115,22,0.8); box-shadow: 0 0 12px rgba(249,115,22,0.6); animation: signal-blink 1.2s ease-in-out infinite; }
    .signal-dot.on-3 { background: #ef4444; color: rgba(239,68,68,0.8); box-shadow: 0 0 12px rgba(239,68,68,0.6); animation: signal-blink 1.2s ease-in-out infinite; }
    .congestion-label {
        font-size: 0.85rem;
        font-weight: 600;
        min-width: 4.2em;
        text-align: right;
    }
    .congestion-label.lvl-0 { color: #22c55e; }
    .congestion-label.lvl-1 { color: #eab308; }
    .congestion-label.lvl-2 { color: #f97316; }
    .congestion-label.lvl-3 { color: #ef4444; }
    .congestion-label.lvl-rush { color: #94a3b8; font-weight: 500; }
    .congestion-card.my-region { padding: 1.25rem 1.4rem !important; border-color: rgba(59, 130, 246, 0.35) !important; box-shadow: 0 0 24px rgba(59, 130, 246, 0.15), inset 0 1px 0 rgba(255,255,255,0.06) !important; }
    .congestion-card.my-region .congestion-card-name { font-size: 1.15rem !important; }
    .welcome-msg { background: linear-gradient(135deg, #1e40af 0%, #2563eb 100%); color: #fff; border-radius: 14px; padding: 1rem 1.35rem; margin-bottom: 1.25rem; font-size: 1.1rem; font-weight: 600; box-shadow: 0 4px 14px rgba(37, 99, 235, 0.25); }
    .login-prompt { background: #f1f5f9; color: #475569; border-radius: 12px; padding: 1rem 1.25rem; margin-bottom: 1rem; font-size: 0.95rem; border: 1px solid rgba(30, 58, 95, 0.1); }
    .congestion-alert-heavy {
        background: linear-gradient(135deg, #7f1d1d 0%, #b91c1c 100%);
        color: #fff;
        border-radius: 12px;
        padding: 1rem 1.2rem;
        margin-top: 1rem;
        font-size: 1rem;
        font-weight: 600;
        text-align: center;
        border: 1px solid rgba(254,226,226,0.2);
    }
    @media (max-width: 768px) {
        .congestion-section { padding: 1.2rem 1rem; margin-top: 1.25rem; }
        .congestion-section-title { font-size: 1.3rem !important; }
        .congestion-card { padding: 1.15rem 1.2rem; flex-wrap: wrap; }
        .congestion-card-name { font-size: 1.1rem !important; width: 100%; margin-bottom: 0.35rem; }
        .congestion-signal { order: 2; }
        .congestion-label { font-size: 0.9rem !important; }
    }
    
    /* 모바일 최적화 (스마트폰) */
    @media (max-width: 768px) {
        .main .block-container { padding: 1rem 0.75rem; max-width: 100%; }
        .main-title { font-size: 2rem !important; margin-bottom: 0.25rem !important; }
        .main-subtitle { font-size: 1.1rem !important; margin-bottom: 1.5rem !important; }
        .summary-card {
            height: auto !important; min-height: 130px;
            padding: 1.35rem 1.4rem !important;
        }
        .card-label { font-size: 1rem !important; }
        .card-value { font-size: 2rem !important; }
        .card-hint { font-size: 0.85rem !important; }
        .geoje-alert {
            font-size: 1.05rem !important; line-height: 1.55 !important;
            padding: 1.2rem 1.15rem !important; margin-bottom: 1.25rem !important;
        }
        .geoje-alert-title { font-size: 1.05rem !important; }
        .weather-section { padding: 1.4rem 1.2rem !important; }
        .weather-title { font-size: 1.25rem !important; }
        .weather-message { font-size: 1.1rem !important; padding: 1rem 1.1rem !important; }
        .weather-badge { font-size: 0.95rem !important; padding: 0.5rem 0.85rem !important; }
        .review-analysis-box {
            font-size: 1.05rem !important; line-height: 1.65 !important;
            padding: 1.25rem 1.2rem !important;
        }
        .review-card { padding: 1.2rem 1.2rem !important; }
        .review-card-date { font-size: 0.95rem !important; }
        .review-card-stars { font-size: 1.2rem !important; }
        .review-card-text { font-size: 1.05rem !important; line-height: 1.6 !important; }
        [data-testid="stMarkdown"] h3 { font-size: 1.35rem !important; margin-top: 1.25rem !important; }
        [data-testid="stMarkdown"] p { font-size: 1.05rem !important; line-height: 1.5 !important; }
    }
    @media (max-width: 480px) {
        .main .block-container { padding: 0.85rem 0.6rem; }
        .main-title { font-size: 1.85rem !important; }
        .card-value { font-size: 1.85rem !important; }
        .summary-card { padding: 1.2rem 1.15rem !important; }
    }
    
    /* Streamlit 기본 요소 숨김/조정 */
    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; }
    header { visibility: hidden; }
</style>"""
st.markdown(PAGE_CSS, unsafe_allow_html=True)

# 데모 데이터 (실제 연동 시 API/DB로 교체)
def get_demo_data():
    return {
        "today_sales": 1_240_000,
        "week_expected_sales": 8_650_000,
        "unpaid_card_sales": 320_000,
    }


# ----- 오늘의 거제 알림 (랜덤 메시지) -----
GEOJE_ALERTS = [
    "오늘 장승포항 유동인구가 평소보다 20% 많습니다. 재료 준비에 신경 쓰세요!",
    "해금강·외도 관광선 승객이 늘어나는 날입니다. 점심 시간대 인력 여유를 확인해보세요.",
    "조선소 정기 퇴근일이라 저녁 6~7시 단체 손님 수가 늘 수 있습니다.",
    "거제 대중교통 이용객이 전일 대비 15% 증가했습니다. 혼잡 시간대를 참고하세요.",
    "오늘은 거제시 축제가 있는 날입니다. 주변 상권 흐름이 활발할 수 있어요.",
    "기상 악화로 해상 관광이 제한될 수 있습니다. 당일 예약 변동에 유의하세요.",
    "장승포 시장 일대 보행량이 평소보다 많습니다. 재고·메뉴 준비를 권장합니다.",
    "삼성조선해양 특근일로 인근 식당가 저녁 수요가 늘어날 수 있습니다.",
]


def get_today_geoje_alert() -> str:
    """날짜 시드로 오늘 보여줄 거제 알림 1개 선택 (같은 날은 같은 메시지)"""
    seed = datetime.now().date().isoformat()
    random.seed(seed)
    return random.choice(GEOJE_ALERTS)


# ----- 거제 주요 지점 실시간 혼잡도 -----
# 대상 지점: type=혼잡도 계산용, rush_zone=퇴근 시간 시 단순 퇴근 정체 표시, advice_type=관광지/주거지 조언
GEOJE_SPOTS = [
    {"name": "매미성", "type": "관광지", "rush_zone": False, "advice_type": "관광지"},
    {"name": "바람의 언덕", "type": "관광지", "rush_zone": False, "advice_type": "관광지"},
    {"name": "고현시장", "type": "시장", "rush_zone": False, "advice_type": None},
    {"name": "장승포항", "type": "관광지", "rush_zone": False, "advice_type": None},
    {"name": "고현동 엠파크", "type": "상권", "rush_zone": True, "advice_type": None},
    {"name": "옥포동 매립지 인근", "type": "상권", "rush_zone": False, "advice_type": None},
    {"name": "아주동 경동리 인근", "type": "상권", "rush_zone": True, "advice_type": "주거지"},
    {"name": "상동동 힐스테이트 인근", "type": "상권", "rush_zone": True, "advice_type": "주거지"},
]
CONGESTION_LABELS = ("여유", "보통", "혼잡", "매우 혼잡")


def is_rush_hour(dt: Optional[datetime] = None) -> bool:
    """평일(월~금) 오후 5시~7시 퇴근 시간 여부"""
    dt = dt or datetime.now()
    return dt.weekday() < 5 and 17 <= dt.hour < 20


def _hour_score(hour: int, place_type: str) -> float:
    """현재 시간대별 혼잡도 점수 0~1. 관광지=낮, 시장=오전~점심, 상권=저녁."""
    if place_type == "관광지":
        # 10~17시 피크
        if 10 <= hour <= 17:
            return 0.5 + 0.4 * (1 - abs(hour - 13.5) / 4)
        return 0.2 + 0.1 * (hour % 6)
    if place_type == "시장":
        # 9~14시 피크
        if 9 <= hour <= 14:
            return 0.5 + 0.35 * (1 - abs(hour - 11.5) / 3)
        return 0.15
    # 상권: 17~21시 피크
    if 17 <= hour <= 21:
        return 0.5 + 0.4 * (1 - abs(hour - 19) / 3)
    if 12 <= hour <= 14:
        return 0.35
    return 0.2


def get_congestion_level(place_type: str, dt: Optional[datetime] = None) -> int:
    """
    현재 시간·요일 기준 평균 혼잡도 계산.
    반환: 0=여유, 1=보통, 2=혼잡, 3=매우 혼잡.
    (실제 데이터 연동 시 populartimes 등으로 교체 가능)
    """
    dt = dt or datetime.now()
    hour = dt.hour
    wd = dt.weekday()
    weekend = 1.25 if wd >= 5 else 1.0
    base = _hour_score(hour, place_type)
    # 요일·미세 변동
    seed = (dt.month * 31 + dt.day + hour) % 17
    noise = 0.85 + (seed / 17) * 0.3
    score = min(1.0, base * weekend * noise)
    # 0~1 -> 0~3
    if score < 0.3:
        return 0
    if score < 0.55:
        return 1
    if score < 0.8:
        return 2
    return 3


def get_last_30days_sales() -> pd.DataFrame:
    """지난 30일 일별 매출 데모 데이터 (재현 가능한 패턴)"""
    today = datetime.now().date()
    dates = [today - timedelta(days=i) for i in range(29, -1, -1)]
    base = 900_000
    # 요일·주차에 따른 변동 (주말 상승, 평일 하락)
    sales = []
    for d in dates:
        wd = d.weekday()  # 0=월 ... 6=일
        weekend_boost = 1.25 if wd >= 5 else 1.0
        # 약간의 일별 변동
        day_seed = (d.month * 31 + d.day) % 17
        variation = 0.85 + (day_seed / 17) * 0.3
        val = int(base * weekend_boost * variation)
        sales.append(val)
    return pd.DataFrame({"날짜": dates, "매출(원)": sales})


def get_hourly_sales_by_weekday() -> pd.DataFrame:
    """요일·시간대별 매출 데모 (점심·저녁 피크 반영, 조선소 퇴근 시간대 반영)"""
    weekdays_kr = ["월", "화", "수", "목", "금", "토", "일"]
    hours = list(range(8, 23))  # 8시~22시
    rows = []
    for wd in range(7):
        for h in hours:
            # 점심 12~13, 저녁 18~20 피크
            lunch = 1.8 if 12 <= h <= 13 else 1.0
            dinner = 1.9 if 18 <= h <= 20 else 1.0
            if 12 <= h <= 13 and 18 <= h <= 20:
                peak = 1.9
            else:
                peak = max(lunch, dinner)
            # 금·토 저녁 더 높게
            weekend = 1.2 if wd >= 5 else 1.0
            # 조선소 퇴근 17~18시 보너스 (평일)
            shipyard = 1.25 if wd < 5 and 17 <= h <= 18 else 1.0
            val = int(40_000 * peak * weekend * shipyard * (0.7 + (h % 5) * 0.05))
            rows.append({"요일": weekdays_kr[wd], "시간대": f"{h}시", "매출(원)": val})
    return pd.DataFrame(rows)


def get_yearly_sales() -> pd.DataFrame:
    """지난 1년(365일) 그럴듯한 일별 매출 데모 (계절·휴일·주말 반영)"""
    today = datetime.now().date()
    start = today - timedelta(days=364)
    dates = [start + timedelta(days=i) for i in range(365)]
    base = 850_000
    sales = []
    for d in dates:
        wd = d.weekday()
        weekend = 1.22 if wd >= 5 else 1.0
        # 거제 관광 성수기: 4~5월, 7~8월, 10월
        month = d.month
        if month in (4, 5):
            season = 1.15 + (month - 4) * 0.03
        elif month in (7, 8):
            season = 1.18
        elif month == 10:
            season = 1.12
        elif month in (1, 2):
            season = 0.92  # 겨울
        else:
            season = 1.0
        # 설·추석 연휴 근접일 보정 (간단 휴일 효과)
        day_of_year = (d - d.replace(month=1, day=1)).days
        if 0 <= day_of_year <= 5 or 264 <= day_of_year <= 272:
            holiday = 1.2
        else:
            holiday = 1.0
        # 일별 미세 변동 (재현 가능)
        seed = (d.month * 31 + d.day) % 23
        noise = 0.88 + (seed / 23) * 0.24
        val = int(base * weekend * season * holiday * noise)
        sales.append(val)
    return pd.DataFrame({"날짜": dates, "매출(원)": sales})


def get_monthly_sales_from_yearly(df_yearly: pd.DataFrame) -> pd.DataFrame:
    """1년 일별 데이터에서 월별 집계"""
    df = df_yearly.copy()
    df["연월"] = pd.to_datetime(df["날짜"]).dt.to_period("M").astype(str)
    monthly = df.groupby("연월", as_index=False)["매출(원)"].agg(["sum", "mean", "count"])
    monthly.columns = ["연월", "월매출(원)", "일평균매출(원)", "영업일수"]
    return monthly


def format_currency(value: int) -> str:
    """금액을 한국 원화 형식으로 포맷 (만 원 단위)"""
    if value >= 10_000:
        return f"{value / 10_000:,.0f}만 원"
    return f"{value:,}원"


# ----- 오늘의 상권 날씨 (거제시 특화) -----
TOURIST_OPTIONS = {"많음": "high", "보통": "normal", "적음": "low"}
SHIPYARD_OPTIONS = {"정시 퇴근": "normal", "특근 (늦은 퇴근)": "overtime", "조기 퇴근": "early"}


def get_weather_message(tourist: str, shipyard: str) -> str:
    """관광객 유입 + 조선소 퇴근 상황에 따른 상권 날씨 문구 생성"""
    messages = []
    # 조선소
    if shipyard == "overtime":
        messages.append("오늘은 조선소 특근이 있는 날이라 저녁 단체 손님이 많을 것 같아요!")
    elif shipyard == "early":
        messages.append("조선소 조기 퇴근일이라 오후부터 일찍 유동인구가 늘어날 수 있어요.")
    else:
        messages.append("조선소 정시 퇴근일이라 저녁 6시 전후로 평소와 비슷한 흐름이 예상돼요.")
    # 관광객
    if tourist == "high":
        messages.append("관광객 유입이 많은 날이라 낮·저녁 외식·쇼핑 수요가 늘 수 있으니 재고와 인력 준비를 해두시면 좋아요.")
    elif tourist == "low":
        messages.append("관광객이 적은 날이라 지역 단골·출퇴근 손님 비중이 클 수 있어요.")
    return " ".join(messages)


def get_tourist_label(key: str) -> str:
    return {"high": "관광객 유입 많음", "normal": "관광객 유입 보통", "low": "관광객 유입 적음"}.get(key, key)


def get_shipyard_label(key: str) -> str:
    return {"overtime": "조선소 특근", "early": "조선소 조기 퇴근", "normal": "조선소 정시 퇴근"}.get(key, key)


# ----- 리뷰 분석 (가상 리뷰 + AI 요약) -----
FAKE_REVIEWS = [
    {"날짜": "2025-01-28", "평점": 5, "리뷰": "사장님이 너무 친절하시고 음식도 맛있어요. 다만 주차할 곳이 좁아서 불편했어요."},
    {"날짜": "2025-01-25", "평점": 4, "리뷰": "맛과 양 다 좋은데 주차 공간이 부족해요. 거제도는 차가 많아서 그런지 더 답답했어요."},
    {"날짜": "2025-01-22", "평점": 5, "리뷰": "친절도 최고! 단체로 왔는데 배려해 주셔서 감사했습니다. 주차는 조금 애매한 편."},
    {"날짜": "2025-01-18", "평점": 4, "리뷰": "가격 대비 훌륭해요. 직원 분들이 다 웃으면서 맞아줘서 기분 좋았어요. 주차 불편."},
    {"날짜": "2025-01-15", "평점": 5, "리뷰": "친절하고 음식 맛있음. 다만 주차하기 힘들다 싶었어요. 재방문 의사 있습니다."},
    {"날짜": "2025-01-10", "평점": 4, "리뷰": "서비스가 좋고 분위기도 좋아요. 주차가 불편하다는 점만 아쉬워요."},
    {"날짜": "2025-01-05", "평점": 5, "리뷰": "사장님 친절하고 맛도 좋고요. 주차 공간이 좁은 게 유일한 단점."},
]


def summarize_reviews(reviews: list[dict]) -> str:
    """리뷰 목록을 바탕으로 친절도/주차 등 키워드 분석 후 한 줄 요약 (규칙 기반)"""
    # 실제로는 키워드 빈도로 분석 가능. 여기서는 가상 리뷰에 맞춘 고정 요약
    return "이 가게는 친절도가 높지만 주차가 불편하다는 의견이 많습니다."


# ============================================================
# 2단계: 왼쪽 사이드바에 로그인 / 회원가입 만들기
# - 로그인: 아이디, 비밀번호 입력 후 버튼
# - 회원가입: 아이디, 비밀번호, 관심동네(상동동/아주동/옥포동/고현동 중 선택)
# ============================================================
# 가입 시 선택할 수 있는 동네는 네 곳만 (실시간 혼잡도 카드와 연결됨)
SIGNUP_REGION_OPTIONS = [
    "상동동 힐스테이트 인근",
    "아주동 경동리 인근",
    "옥포동 매립지 인근",
    "고현동 엠파크",
]

with st.sidebar:
    st.markdown("### 🔐 로그인")
    if st.session_state.user_id:
        # 이미 로그인한 경우: 누가 로그인했는지 보여주고, 로그아웃 버튼
        st.success(f"**{st.session_state.preferred_region}** 사장님")
        if st.button("로그아웃"):
            st.session_state.user_id = None
            st.session_state.preferred_region = None
            st.rerun()
    else:
        # 로그인 칸: 아이디, 비밀번호(화면에 안 보이게)
        login_id = st.text_input("아이디", key="login_id")
        login_pw = st.text_input("비밀번호", type="password", key="login_pw")
        if st.button("로그인"):
            if login_id.strip() and login_pw:
                ok, region = login_user(login_id, login_pw)
                if ok:
                    st.session_state.user_id = login_id.strip()
                    st.session_state.preferred_region = region
                    st.success("로그인되었습니다.")
                    st.rerun()
                else:
                    st.error("아이디 또는 비밀번호를 확인하세요.")
            else:
                st.warning("아이디와 비밀번호를 입력하세요.")
        st.markdown("---")
        st.markdown("### 📝 회원가입 (아이디가 없을 때)")
        sign_id = st.text_input("가입 아이디", key="sign_id")
        sign_pw = st.text_input("가입 비밀번호", type="password", key="sign_pw")
        sign_region = st.selectbox("내 동네 설정", options=SIGNUP_REGION_OPTIONS, key="sign_region")
        if st.button("가입하기"):
            if sign_id.strip() and sign_pw:
                if register_user(sign_id, sign_pw, sign_region):
                    st.session_state.user_id = sign_id.strip()
                    st.session_state.preferred_region = sign_region
                    st.success("가입 완료. 로그인되었습니다.")
                    st.rerun()
                else:
                    st.error("이미 사용 중인 아이디입니다.")
            else:
                st.warning("아이디와 비밀번호를 입력하세요.")
    st.markdown("---")
    st.markdown("### ⚙️ 설정")
    st.caption("현재 데모 데이터가 표시됩니다.")
    st.markdown("### 🌤️ 상권 날씨 가상 설정")
    tourist_display = st.selectbox(
        "관광객 유입",
        options=list(TOURIST_OPTIONS.keys()),
        index=1,
        help="거제시 관광객 유입 수준을 가상으로 설정합니다.",
    )
    shipyard_display = st.selectbox(
        "조선소 퇴근 시간",
        options=list(SHIPYARD_OPTIONS.keys()),
        index=1,
        help="조선소 퇴근 스케줄을 가상으로 설정합니다.",
    )

# ----- 메인 화면 -----
# ① 오늘의 거제 알림 (상단)
alert_message = get_today_geoje_alert()
html_alert = f'<div class="geoje-alert"><div class="geoje-alert-title">🔔 오늘의 거제 알림</div>{alert_message}</div>'
st.markdown(html_alert, unsafe_allow_html=True)

# ② 로그인했을 때만: 환영 문구 + 오늘 장사 지수 (85점 등)
if st.session_state.user_id and st.session_state.preferred_region:
    my_id = st.session_state.user_id
    my_region = st.session_state.preferred_region
    business_score = 85
    welcome_html = f'<div class="welcome-msg">어서오세요, <strong>{my_id}</strong> 사장님! 오늘 <strong>{my_region}</strong> 장사 지수는 {business_score}점입니다.</div>'
    st.markdown(welcome_html, unsafe_allow_html=True)

html_title = '<p class="main-title">거제시 자영업자 매출 관리</p>'
html_subtitle = '<p class="main-subtitle">오늘의 매출과 예상 매출을 한눈에 확인하세요.</p>'
st.markdown(html_title, unsafe_allow_html=True)
st.markdown(html_subtitle, unsafe_allow_html=True)

data = get_demo_data()

# 모바일에서 카드가 세로로 쌓이도록 columns 사용 (좁은 화면은 1열로 자동 전환)
col1, col2, col3 = st.columns([1, 1, 1])

html_card1 = f'<div class="summary-card"><div><div class="card-label">오늘의 매출</div><div class="card-value">{format_currency(data["today_sales"])}</div><div class="card-hint">당일 정산 기준</div></div></div>'
html_card2 = f'<div class="summary-card"><div><div class="card-label">이번 주 예상 매출</div><div class="card-value accent">{format_currency(data["week_expected_sales"])}</div><div class="card-hint">일 평균 매출 기반 추정</div></div></div>'
html_card3 = f'<div class="summary-card"><div><div class="card-label">미입금 카드 매출</div><div class="card-value warning">{format_currency(data["unpaid_card_sales"])}</div><div class="card-hint">입금 예정 금액</div></div></div>'
with col1:
    st.markdown(html_card1, unsafe_allow_html=True)
with col2:
    st.markdown(html_card2, unsafe_allow_html=True)
with col3:
    st.markdown(html_card3, unsafe_allow_html=True)

# ----- 오늘의 상권 날씨 섹션 -----
html_br = "<br>"
st.markdown(html_br, unsafe_allow_html=True)

tourist_key = TOURIST_OPTIONS[tourist_display]
shipyard_key = SHIPYARD_OPTIONS[shipyard_display]
weather_message = get_weather_message(tourist_key, shipyard_key)
html_weather = f'<div class="weather-section"><div class="weather-title">🌤️ 오늘의 상권 날씨</div><div class="weather-message">{weather_message}</div><div class="weather-data-row"><span class="weather-badge tourist">👥 {get_tourist_label(tourist_key)}</span><span class="weather-badge shipyard">🏭 {get_shipyard_label(shipyard_key)}</span></div></div>'
st.markdown(html_weather, unsafe_allow_html=True)

# ============================================================
# 3단계: 실시간 혼잡도 - 로그인하면 내 동네가 맨 위에 크게 보임
# - 로그인 안 하면: 안내 문구만 보이고, 데이터(카드 목록)는 숨김
# - 로그인 했으면: 사장님이 고른 동네 카드를 맨 위에, 가장 크게 표시
# ============================================================
st.markdown("### 📍 거제 주요 지점 실시간 혼잡도")

preferred_region = st.session_state.get("preferred_region")
is_logged_in = bool(st.session_state.user_id)

if not is_logged_in:
    # 보안: 로그인 안 했을 때는 안내만 보여주고, 혼잡도 데이터는 숨깁니다.
    login_prompt_html = '<div class="login-prompt">🔒 로그인 후 사장님 동네의 맞춤 정보를 확인하세요.</div>'
    st.markdown(login_prompt_html, unsafe_allow_html=True)
else:
    # 로그인했을 때: 사장님이 설정한 동네 카드를 맨 위로 올리고, 그 카드만 크게 표시
    spots_order = list(GEOJE_SPOTS)
    if preferred_region:
        for i, s in enumerate(spots_order):
            if s["name"] == preferred_region:
                spots_order.insert(0, spots_order.pop(i))
                break

    now = datetime.now()
    rush_hour = is_rush_hour(now)
    congestion_cards_html = ""
    has_very_crowded = False
    for spot in spots_order:
        level = get_congestion_level(spot["type"], now)
        if level == 3:
            has_very_crowded = True
        if spot.get("rush_zone") and rush_hour and level >= 1:
            label = "[단순 퇴근 정체]"
            label_class = "lvl-rush"
        else:
            label = CONGESTION_LABELS[level]
            label_class = f"lvl-{level}"
        advice = ""
        if spot.get("advice_type") == "관광지" and level >= 2:
            advice = "🚨 관광객 급증! 재료 확인하세요"
        if spot.get("advice_type") == "주거지" and rush_hour and level >= 2:
            advice = "🏠 주민 귀가 중! 배달 주문 증가 예상"
        advice_html = f'<div class="congestion-card-advice">{advice}</div>' if advice else ""
        dots = "".join(
            f'<span class="signal-dot on-{level}"></span>' if i == level else '<span class="signal-dot"></span>'
            for i in range(4)
        )
        card_class = "congestion-card my-region" if (preferred_region and spot["name"] == preferred_region) else "congestion-card"
        congestion_cards_html += f'<div class="{card_class}"><span class="congestion-card-name">{spot["name"]}</span><div class="congestion-signal">{dots}</div><span class="congestion-label {label_class}">{label}</span>{advice_html}</div>'
    alert_div = '<div class="congestion-alert-heavy">🔴 지금 손님들이 이동을 시작했습니다! 준비하세요.</div>' if has_very_crowded else ''
    html_congestion = f'<div class="congestion-section"><div class="congestion-section-title">🕐 실시간 혼잡도</div>{congestion_cards_html}{alert_div}</div>'
    st.markdown(html_congestion, unsafe_allow_html=True)

# ----- 지난 30일 매출 추이 (Plotly 선 그래프) -----
st.markdown(html_br, unsafe_allow_html=True)
st.markdown("### 📈 지난 30일 매출 추이")

df_30d = get_last_30days_sales()
fig_line = go.Figure()
fig_line.add_trace(
    go.Scatter(
        x=df_30d["날짜"],
        y=df_30d["매출(원)"],
        mode="lines+markers",
        name="일별 매출",
        line=dict(color="#2563eb", width=2.5),
        marker=dict(size=6),
        fill="tozeroy",
        fillcolor="rgba(37, 99, 235, 0.1)",
    )
)
fig_line.update_layout(
    template="plotly_white",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(255,255,255,0.8)",
    font=dict(family="Noto Sans KR, sans-serif", size=13),
    margin=dict(t=40, b=50, l=60, r=30),
    xaxis=dict(
        title="날짜",
        gridcolor="rgba(30, 58, 95, 0.08)",
        tickformat="%m/%d",
    ),
    yaxis=dict(
        title="매출 (원)",
        gridcolor="rgba(30, 58, 95, 0.08)",
        tickformat=",d",
    ),
    hovermode="x unified",
    hoverlabel=dict(bgcolor="white", font_size=13),
    showlegend=False,
    height=340,
)
fig_line.update_traces(hovertemplate="%{x|%Y-%m-%d}<br>매출: %{y:,.0f}원<extra></extra>")
st.plotly_chart(fig_line, use_container_width=True)

# ----- 지난 1년 월별 매출 추이 (상세) -----
st.markdown("### 📊 지난 1년 월별 매출 추이")

df_yearly = get_yearly_sales()
df_monthly = get_monthly_sales_from_yearly(df_yearly)

fig_month = go.Figure()
fig_month.add_trace(
    go.Bar(
        x=df_monthly["연월"],
        y=df_monthly["월매출(원)"],
        name="월 매출",
        marker_color="#2563eb",
        marker_line_color="#1e40af",
        marker_line_width=1,
        text=[f"{v/10000:.0f}만" for v in df_monthly["월매출(원)"]],
        textposition="outside",
        hovertemplate="%{x}<br>월 매출: %{y:,.0f}원<extra></extra>",
    )
)
fig_month.add_trace(
    go.Scatter(
        x=df_monthly["연월"],
        y=df_monthly["일평균매출(원)"],
        name="일 평균 매출",
        mode="lines+markers",
        line=dict(color="#0ea5e9", width=2, dash="dot"),
        marker=dict(size=8),
        yaxis="y2",
        hovertemplate="%{x}<br>일 평균: %{y:,.0f}원<extra></extra>",
    )
)
fig_month.update_layout(
    template="plotly_white",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(255,255,255,0.8)",
    font=dict(family="Noto Sans KR, sans-serif", size=12),
    margin=dict(t=50, b=60, l=55, r=50),
    xaxis=dict(title="연월", gridcolor="rgba(30, 58, 95, 0.08)", tickangle=-30),
    yaxis=dict(title="월 매출 (원)", gridcolor="rgba(30, 58, 95, 0.08)", tickformat=",d"),
    yaxis2=dict(title="일 평균 (원)", overlaying="y", side="right", gridcolor="rgba(30, 58, 95, 0.06)", tickformat=",d"),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    hovermode="x unified",
    height=400,
)
st.plotly_chart(fig_month, use_container_width=True)

# ----- 요일별 매출이 가장 높은 시간대 (Plotly 히트맵 + 요약) -----
st.markdown("### 🕐 요일별 최고 매출 시간대 분석")

df_hourly = get_hourly_sales_by_weekday()
pivot = df_hourly.pivot(index="요일", columns="시간대", values="매출(원)")
# 요일 순서 고정
week_order = ["월", "화", "수", "목", "금", "토", "일"]
pivot = pivot.reindex(week_order)

fig_heat = go.Figure(
    data=go.Heatmap(
        z=pivot.values,
        x=pivot.columns,
        y=pivot.index,
        colorscale=[[0, "#e0f2fe"], [0.5, "#7dd3fc"], [1, "#2563eb"]],
        hoverongaps=False,
        hovertemplate="%{y} %{x}<br>매출: %{z:,.0f}원<extra></extra>",
    )
)
fig_heat.update_layout(
    template="plotly_white",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(255,255,255,0.8)",
    font=dict(family="Noto Sans KR, sans-serif", size=12),
    margin=dict(t=40, b=50, l=50, r=30),
    xaxis=dict(title="시간대", side="bottom", gridcolor="rgba(30, 58, 95, 0.06)"),
    yaxis=dict(title="요일", gridcolor="rgba(30, 58, 95, 0.06)", autorange="reversed"),
    height=320,
)
st.plotly_chart(fig_heat, use_container_width=True)

# 요일별 최고 매출 시간대 요약 (막대: 해당 시간대 표시)
peak_hours = pivot.idxmax(axis=1)
peak_sales = pivot.max(axis=1)
df_peak = pd.DataFrame({
    "요일": peak_hours.index,
    "최고 매출 시간대": peak_hours.values,
    "해당 시간대 매출(원)": peak_sales.values,
})
df_peak = df_peak.set_index("요일").reindex(week_order).reset_index()

fig_bar = go.Figure(
    data=[
        go.Bar(
            x=df_peak["요일"],
            y=df_peak["해당 시간대 매출(원)"],
            text=df_peak["최고 매출 시간대"],
            textposition="outside",
            marker_color="#2563eb",
            marker_line_color="#1e40af",
            marker_line_width=1,
            hovertemplate="%{x}요일 최고 매출: %{text}<br>매출: %{y:,.0f}원<extra></extra>",
        )
    ]
)
fig_bar.update_layout(
    template="plotly_white",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(255,255,255,0.8)",
    font=dict(family="Noto Sans KR, sans-serif", size=13),
    margin=dict(t=40, b=50, l=60, r=30),
    xaxis=dict(title="요일", gridcolor="rgba(30, 58, 95, 0.08)"),
    yaxis=dict(title="매출 (원)", gridcolor="rgba(30, 58, 95, 0.08)", tickformat=",d"),
    showlegend=False,
    height=300,
)
st.plotly_chart(fig_bar, use_container_width=True)

# ----- 리뷰 분석 (카드 형태 위젯 + AI 요약) -----
st.markdown("### 💬 리뷰 분석")

# 리뷰를 카드 형태로 표시 (한눈에 들어오는 위젯)
review_cards_html = ""
for r in FAKE_REVIEWS:
    stars = "⭐" * r["평점"] + "☆" * (5 - r["평점"])
    review_cards_html += f'<div class="review-card"><div class="review-card-header"><span class="review-card-date">{r["날짜"]}</span><span class="review-card-stars">{stars}</span></div><div class="review-card-text">{r["리뷰"]}</div></div>'
html_review_cards = f'<div class="review-cards-wrap">{review_cards_html}</div>'
st.markdown(html_review_cards, unsafe_allow_html=True)

review_summary = summarize_reviews(FAKE_REVIEWS)
html_review_summary = f'<div class="review-analysis-box"><strong>📌 AI 리뷰 요약</strong><br>{review_summary}</div>'
st.markdown(html_review_summary, unsafe_allow_html=True)

# 하단 여백
html_br2 = "<br><br>"
st.markdown(html_br2, unsafe_allow_html=True)
