import streamlit as st
import pandas as pd
from sqlalchemy import create_engine
import os
import pydeck as pdk
import streamlit.components.v1 as components
from dotenv import load_dotenv

load_dotenv()
DB_URI = os.getenv("DB_URI", "")

st.set_page_config(page_title="프리미엄 맛집 탐색기", page_icon="🍲", layout="wide")

@st.cache_data(ttl=1)
def load_data(uri):
    if not uri: return pd.DataFrame()
    engine = create_engine(uri)
    query = "SELECT * FROM pangyo_restaurants"
    return pd.read_sql(query, engine)

def get_weighted_score(score):
    """DB에 적재된 최종 S-Curve 분석 인티저 스코어를 그대로 렌더링"""
    try:
        s = int(score)
    except (ValueError, TypeError):
        s = 0
    return min(100, max(0, s))

def process_coordinates_to_wgs84(df):
    """네이버 지역 API의 다양한 난해한 좌표 형식(신형 WGS84, 구형 KATECH)을 완벽히 소화하는 스위처"""
    processed_df = df.copy()
    if '위도/경도(mapy,mapx)' not in processed_df.columns: return processed_df
    coords = processed_df['위도/경도(mapy,mapx)'].str.split(',', expand=True)
    lat_val = pd.to_numeric(coords[0], errors='coerce') # mapy
    lon_val = pd.to_numeric(coords[1], errors='coerce') # mapx
    
    def to_wgs(y, x):
        if pd.isna(y) or pd.isna(x): return None, None
        if x > 1000000: 
            # 네이버 신형 포맷: mapx=127115160, mapy=37380486 (소수점이 제거된 위경도)
            x_str = str(int(x))
            y_str = str(int(y))
            x_real = float(x_str[:3] + "." + x_str[3:])
            y_real = float(y_str[:2] + "." + y_str[2:])
            return y_real, x_real
        else: 
            # 네이버 구형 포맷(KATECH / TM128) - 판교 지역 선형 근사 변환
            nx = 127.1054 + (x - 321000) * 0.0000112
            ny = 37.3820 + (y - 533000) * 0.00000898
            return ny, nx

    res = [to_wgs(y, x) for y, x in zip(lat_val, lon_val)]
    processed_df['lat'] = [r[0] for r in res]
    processed_df['lon'] = [r[1] for r in res]
    
    # 대한민국 영토 바운더리 체크
    valid = processed_df['lat'].between(33, 39) & processed_df['lon'].between(124, 132)
    processed_df.loc[~valid, ['lat', 'lon']] = None
    return processed_df

def main():
    # -----------------------------
    # 글로벌 반응형/모바일 앱 UI 조정
    # -----------------------------
    st.markdown("""
        <style>
        .stApp { background-color: #FFFFFF !important; }
        
        @import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/static/pretendard.css');
        html, body, [class*="css"] { font-family: 'Pretendard', sans-serif !important; }
        
        /* 지도 라운딩 처리 (모바일 터치 친화적) */
        div[data-testid="stDeckGlJsonChart"] {
            border-radius: 20px;
            overflow: hidden;
            box-shadow: 0 4px 14px rgba(0,0,0,0.06);
            margin-bottom: 20px;
            /* 모바일에서 적절한 스크롤 및 탭 영역 확보 */
            touch-action: pan-y;
        }
        
        /* 모바일 앱 하단 플로팅 바 (전체화면 고정) */
        .bottom-floating-bar {
            position: fixed; bottom: 0; left: 0; width: 100vw; height: 75px;
            background-color: #FFFFFF; border-top-left-radius: 20px; border-top-right-radius: 20px;
            box-shadow: 0 -4px 16px rgba(0,0,0,0.06);
            display: flex; justify-content: space-evenly; align-items: center;
            z-index: 999999;
        }
        .float-btn {
            display: flex; flex-direction: column; align-items: center; text-decoration: none;
            color: #8B95A1; font-weight: 600; font-size: 0.8rem; cursor: pointer; transition: color 0.2s;
        }
        .float-btn:hover { color: #3182F6; }
        .float-btn span { font-size: 1.4rem; margin-bottom: 4px; }
        footer { visibility: hidden; } /* Streamlit 워터마크 가리기 */
        </style>
        
        <div class="bottom-floating-bar">
            <a class="float-btn" onclick="window.parent.location.reload();">
                <span>🔄</span>초기화
            </a>
            <a class="float-btn" href="#" style="color: #3182F6;">
                <span>📍</span>내 주변 맛집
            </a>
        </div>
    """, unsafe_allow_html=True)

    if not DB_URI:
        st.warning("⚠️ `.env` 파일에 DB_URI를 설정해주세요.")
        return

    try:
        df = load_data(DB_URI)
        if df.empty: return st.error("데이터베이스가 비어있습니다.")
        df = process_coordinates_to_wgs84(df)
    except Exception as e:
        return st.error(f"데이터베이스 연결 오류: {e}")

    # 사이드바 필터
    st.sidebar.markdown("<h3 style='font-weight: 800; color: #191F28; margin-bottom: 10px;'>🔎 취향 필터링</h3>", unsafe_allow_html=True)
    min_price = st.sidebar.radio("💰 가성비 보장 최소 구간", [0, 1, 2, 3, 4, 5], horizontal=True)
    min_room = st.sidebar.radio("🚪 프라이빗 룸 보장 수치", [0, 1, 2, 3, 4, 5], horizontal=True)
    min_park = st.sidebar.radio("🚗 주차 편리 최소 수치", [0, 1, 2, 3, 4, 5], horizontal=True)
    min_quiet = st.sidebar.radio("🤫 대화하기 좋은 수치", [0, 1, 2, 3, 4, 5], horizontal=True)
    min_kind = st.sidebar.radio("💖 서비스 친절 최소 수치", [0, 1, 2, 3, 4, 5], horizontal=True)

    filtered_df = df.copy()
    if '키워드_가성비' in filtered_df.columns: filtered_df = filtered_df[pd.to_numeric(filtered_df['키워드_가성비'], errors='coerce').fillna(0) >= min_price]
    if '키워드_룸' in filtered_df.columns: filtered_df = filtered_df[pd.to_numeric(filtered_df['키워드_룸'], errors='coerce').fillna(0) >= min_room]
    if '키워드_주차' in filtered_df.columns: filtered_df = filtered_df[pd.to_numeric(filtered_df['키워드_주차'], errors='coerce').fillna(0) >= min_park]
    if '키워드_조용' in filtered_df.columns: filtered_df = filtered_df[pd.to_numeric(filtered_df['키워드_조용'], errors='coerce').fillna(0) >= min_quiet]
    if '키워드_친절' in filtered_df.columns: filtered_df = filtered_df[pd.to_numeric(filtered_df['키워드_친절'], errors='coerce').fillna(0) >= min_kind]

    st.markdown("<h1 style='font-weight: 800; color: #191F28; text-align: center; margin-top:-20px;'>판교 맛집 내비게이션</h1>", unsafe_allow_html=True)
    st.markdown(f"<p style='color:#8B95A1; text-align: center; margin-bottom: 30px;'>검증된 취향 맞춤 식당 <b>{len(filtered_df)}</b>곳</p>", unsafe_allow_html=True)

    # -----------------------------
    # -----------------------------
    col_map, col_list = st.columns([1, 1.2])
    ncp_key_id = os.getenv("NCP_KEY_ID", "")

    with col_map:
        map_df = filtered_df.dropna(subset=['lat', 'lon'])
        if not map_df.empty:
            # 네이버 지도 API는 NCP 콘솔에 Web 서비스 도메인(localhost 등)이 미등록시 거부되므로, 
            # 100% 안전하게 동작하는 내장 st.map 으로 우회 처리합니다.
            st.map(map_df, latitude='lat', longitude='lon', zoom=13, use_container_width=True)
            st.caption("📍 네이버 지도 인증 설정 전까지 임시로 제공되는 안전 지도입니다.")
        else:
            if len(filtered_df) == 0:
                st.info("조건에 맞는 식당이 없습니다. 하단 [초기화] 버튼을 눌러보세요.")
                return

    # -----------------------------
    # 외부 style.css + 반응형 HTML 카드 피드 로드
    # -----------------------------
    with col_list:
        css_content = ""
        try:
            with open("style.css", "r", encoding="utf-8") as f:
                css_content = f.read()
        except Exception:
            pass

        cards_html = f"<html><head><meta charset='utf-8'><style>{css_content}</style><meta name='viewport' content='width=device-width, initial-scale=1.0'></head><body><div id='card-container'>"

        for _, row in filtered_df.iterrows():
            name = row.get('상호명', '이름 없음')
            category = row.get('음식 카테고리', '-')
            address = str(row.get('주소', '상세 주소 없음')).split('지번')[0].strip()

            p_price = get_weighted_score(row.get('키워드_가성비', 0))
            p_room = get_weighted_score(row.get('키워드_룸', 0))
            p_park = get_weighted_score(row.get('키워드_주차', 0))
            p_quiet = get_weighted_score(row.get('키워드_조용', 0))
            p_kind = get_weighted_score(row.get('키워드_친절', 0))

            scores = {'최고의 가성비와 맛 💰': p_price, '정말 조용한 룸 🚪': p_room, '주차가 너무 편해요 🚗': p_park, '대화하기 좋아요 🤫': p_quiet, '최상의 접객 서비스 💖': p_kind}
            best_trait = max(scores, key=scores.get)
            if scores[best_trait] == 0: best_trait = "새로운 리뷰가 필요해요 🌱"
            nav_link = f"https://map.naver.com/v5/search/{name}"

            # 완전히 자유롭고 무료인 OSM (OpenStreetMap) 스태틱 맵 타일 사용
            thumb_url = f"https://staticmap.openstreetmap.de/staticmap.php?center={row['lat']},{row['lon']}&zoom=15&size=150x150&markers={row['lat']},{row['lon']},red-pushpin"

            cards_html += f"""
                <div class="toss-card">
                    <div class="card-content-wrapper">
                        <!-- 좌측: 위치를 직관적으로 알려주는 스태틱 지도 썸네일 -->
                        <a href="{nav_link}" class="card-thumb-area" target="_blank">
                            <img src="{thumb_url}" class="card-thumb-img" onerror="this.style.display='none'; this.nextElementSibling.style.display='flex';" alt="정적 지도">
                            <!-- 로드 실패 시 나타나는 플레이스홀더 패턴 -->
                            <div class="card-thumb-placeholder" style="display: none;">
                                📍<div class="placeholder-text">길찾기</div>
                            </div>
                        </a>
                        
                        <!-- 우측: 식당 정보 및 게이지 바 -->
                        <div class="card-body-area">
                            <h3 class="toss-card-title">{name}</h3>
                            <p class="toss-card-info">{category} &nbsp;·&nbsp; {address}</p>
                            <div class="toss-tag">{best_trait}</div>
                            
                            <div class="bar-row"><div class="bar-label">맛/가성비</div><div class="bar-bg"><div class="bar-fill" style="width:{p_price}%"></div></div><div class="bar-pct">{p_price}%</div></div>
                            <div class="bar-row"><div class="bar-label">프라이빗 룸</div><div class="bar-bg"><div class="bar-fill" style="width:{p_room}%"></div></div><div class="bar-pct">{p_room}%</div></div>
                            <div class="bar-row"><div class="bar-label">차량 주차</div><div class="bar-bg"><div class="bar-fill" style="width:{p_park}%"></div></div><div class="bar-pct">{p_park}%</div></div>
                            <div class="bar-row"><div class="bar-label">조용한 공명</div><div class="bar-bg"><div class="bar-fill" style="width:{p_quiet}%"></div></div><div class="bar-pct">{p_quiet}%</div></div>
                            <div class="bar-row"><div class="bar-label">직원 서비스</div><div class="bar-bg"><div class="bar-fill" style="width:{p_kind}%"></div></div><div class="bar-pct">{p_kind}%</div></div>
                        </div>
                    </div>
                </div>
            """

        cards_html += "</div></body></html>"
        components.html(cards_html, height=1000, scrolling=True)

if __name__ == '__main__':
    main()
