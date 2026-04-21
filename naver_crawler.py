import os
import time
import re
import requests
import pandas as pd

from dotenv import load_dotenv
load_dotenv()

NCP_KEY_ID = os.getenv("NCP_KEY_ID", "")
NAVER_CLIENT_ID = os.getenv("NAVER_CLIENT_ID", "")
NAVER_CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET", "")

# 네이버 지역 검색 API 페이징 한계를 극복하기 위한 '다중 키워드' 로직
QUERIES = [
    "판교역 회식", "판교 맛집", "판교 고기집", "판교 이자카야", "삼평동 맛집",
    "분당 회식", "서현역 맛집", "정자역 맛집", "수내역 맛집", "야탑역 맛집"
]
REVIEWS_PER_RESTAURANT = 5
OUTPUT_FILENAME = "pangyo_restaurants_reviews.csv"

def clean_html(text):
    if not text: return ""
    return re.sub(r'<[^>]+>', '', text)

def get_naver_restaurants(queries):
    url = "https://openapi.naver.com/v1/search/local.json"
    headers = {
        "X-Naver-Client-Id": NAVER_CLIENT_ID,
        "X-Naver-Client-Secret": NAVER_CLIENT_SECRET
    }
    
    restaurants = []
    display = 5 
    
    for query in queries:
        params = {
            "query": query,
            "display": display,
            "start": 1,
            "sort": "comment"
        }
        
        try:
            print(f"\n[API 호출] 키워드: '{query}' -> 상위 5곳 탐색")
            response = requests.get(url, headers=headers, params=params)
            
            if response.status_code != 200:
                print(f"[API 에러] 상태코드: {response.status_code}, 메시지: {response.text}")
                continue
                
            data = response.json()
            items = data.get("items", [])
            print(f"    -> 정상 응답: {len(items)}건 확보")
            
            for item in items:
                restaurants.append({
                    "상호명": clean_html(item.get("title", "")),
                    "음식 카테고리": item.get("category", ""),
                    "주소": item.get("roadAddress", "") or item.get("address", ""),
                    "위도/경도(mapy,mapx)": f"{item.get('mapy', '')}, {item.get('mapx', '')}"
                })
            
            time.sleep(0.5)
            
        except Exception as e:
            print(f"[{query}] 수집 에러: {e}")
            
    return restaurants

def get_naver_blog_reviews(restaurant_name):
    url = "https://openapi.naver.com/v1/search/blog.json"
    headers = {
        "X-Naver-Client-Id": NAVER_CLIENT_ID,
        "X-Naver-Client-Secret": NAVER_CLIENT_SECRET
    }
    
    params = {
        "query": f"분당 {restaurant_name} 회식",
        "display": REVIEWS_PER_RESTAURANT,
        "start": 1,
        "sort": "sim"
    }
    
    reviews = []
    try:
        response = requests.get(url, headers=headers, params=params)
        response.raise_for_status()
        data = response.json()
        
        for idx, item in enumerate(data.get("items", []), 1):
            reviews.append(f"{idx}. {clean_html(item.get('title', ''))} ({item.get('link', '')})")
    except Exception as e:
        print(f"[{restaurant_name}] 리뷰 에러: {e}")
        
    return "\n".join(reviews)

def generate_mock_data():
    print("\n[경고]: 네이버 API 키가 설정되지 않아 임시 Mock 데이터를 생성합니다.\n")
    return [{"상호명": f"임시식당 {i}", "음식 카테고리": "한식", "주소": "판교역로", "위도/경도(mapy,mapx)": f"37.3{i}, 127.1{i}", "최신 블로그 리뷰 5개": "임시 텍스트"} for i in range(1, 51)]

def main():
    print(f"[*] 다중 검색어 스와이핑 방식 크롤링 시작 (총 10개 키워드 x 5곳 = 50곳 목표)...\n")
    
    if not NAVER_CLIENT_ID or not NAVER_CLIENT_SECRET:
        final_data = generate_mock_data()
    else:
        restaurants = get_naver_restaurants(QUERIES)
        print(f"\n[*] 1차 검색 완료! 리스트에 누적된 식당 수: {len(restaurants)}개\n")
        
        final_data = []
        for i, rest in enumerate(restaurants, 1):
            print(f"[{i}/{len(restaurants)}] '{rest['상호명']}' 블로그 리뷰 탐색 중...")
            rest["최신 블로그 리뷰 5개"] = get_naver_blog_reviews(rest['상호명'])
            final_data.append(rest)
            time.sleep(0.5)
            
    df = pd.DataFrame(final_data)
    initial_len = len(df)
    df.drop_duplicates(subset=['상호명', '주소'], inplace=True)
    if initial_len > len(df):
        print(f"\n[*] 중복 제거: {initial_len - len(df)}개의 데이터 배제 (최종 추출: {len(df)}개)")
    
    df.to_csv(OUTPUT_FILENAME, index=False, encoding='utf-8-sig')
    print(f"\n[성공] 데이터가 '{OUTPUT_FILENAME}'에 저장되었습니다. (전체 {len(df)}개)")

if __name__ == "__main__":
    main()
