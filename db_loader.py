import pandas as pd
from sqlalchemy import create_engine

import os
from dotenv import load_dotenv

load_dotenv()
DB_URI = os.getenv("DB_URI", "")

def load_data_to_db(csv_file, table_name, db_uri):
    if not db_uri:
        print("[경고] DB_URI가 설정되지 않았습니다. 코드 상단에 DB 연결 문자열을 입력해주세요.")
        return

    print(f"[*] 데이터베이스 적재 시작: '{csv_file}' -> '{table_name}' 테이블")
    
    # 1. 데이터 불러오기 및 중복 제거
    try:
        df = pd.read_csv(csv_file)
        initial_len = len(df)
        df.drop_duplicates(subset=['상호명', '주소'], keep='first', inplace=True)
        print(f"[*] 파일에서 {initial_len}개의 데이터를 읽었습니다.")
        if initial_len > len(df):
            print(f"[*] 중복 데이터 {initial_len - len(df)}개를 제거하여 총 {len(df)}개만 적재합니다.")
    except FileNotFoundError:
        print(f"[오류] '{csv_file}' 파일을 찾을 수 없습니다.")
        return

    # 2. 데이터베이스 엔진 생성
    try:
        engine = create_engine(db_uri)
    except Exception as e:
        print(f"[오류] DB 엔진 생성 실패: {e}")
        return

    # 3. 데이터베이스에 테이블 생성 및 데이터 적재 (if_exists='replace'로 기존 테이블 덮어쓰기)
    try:
        # if_exists 값을 'replace'(덮어쓰기) 또는 'append'(추가)로 설정할 수 있습니다.
        df.to_sql(name=table_name, con=engine, if_exists='replace', index=False)
        print(f"[*] 적재 완료! '{table_name}' 테이블에 데이터가 성공적으로 저장되었습니다.")
    except Exception as e:
        print(f"[오류] 데이터베이스 적재 실패: {e}")

if __name__ == "__main__":
    input_filename = "pangyo_restaurants_final.csv"
    target_table = "pangyo_restaurants"
    
    load_data_to_db(input_filename, target_table, DB_URI)
