import streamlit as st
import pandas as pd
import os
import re # 숫자 정리를 위한 정규식 라이브러리
import pdfplumber # PDF 처리를 위한 라이브러리
import plotly.express as px # 차트용 라이브러리 추가

# --- 카테고리 설정 ---
CATEGORIES = [
    "미분류", "식비", "카페/간식", "교통/주유", "쇼핑", "온라인쇼핑",
    "생활/마트", "병원/약국", "통신/구독", "보험", "교육/육아", "여가/문화", "기타",
]

def auto_categorize(merchant):
    merchant = str(merchant)
    if any(kw in merchant for kw in ["쿠팡", "KCP", "나이스", "토스페이먼츠", "지마켓", "알라딘", "네이버페이", "컬리"]):
        return "온라인쇼핑"
    if any(kw in merchant for kw in ["이마트", "다이소", "마트", "백화점", "아파트관리비"]):
        return "생활/마트"
    if any(kw in merchant for kw in ["뚜레쥬르", "배스킨라빈스", "컴포즈", "카페", "빵", "던킨"]):
        return "카페/간식"
    if any(kw in merchant for kw in ["주유소", "GS칼텍스", "흥구석유", "하이패스", "도로공사"]):
        return "교통/주유"
    if any(kw in merchant for kw in ["의원", "약국", "병원", "메디팜", "아너스", "소아청소년과"]):
        return "병원/약국"
    if "보험" in merchant:
        return "보험"
    if "SKT" in merchant or "kt" in merchant:
        return "통신/구독"
    if any(kw in merchant for kw in ["식당", "김밥", "국밥", "가마정", "면장수", "푸른", "리안", "버거킹", "와촌", "땡겨요", "냉면", "일품", "참맛있는"]):
        return "식비"
    if any(kw in merchant for kw in ["PC방", "노래연습장", "피씨방"]):
        return "여가/문화"
    return "미분류"

# --- 데이터 전처리 헬퍼 함수 ---
def preprocess_dataframe(df, date_col, amount_col, merchant_col):
    try:
        df_processed = df[[date_col, amount_col, merchant_col, '원본파일']].copy()
        df_processed[amount_col] = df_processed[amount_col].astype(str).apply(
            lambda x: re.sub(r'[^\d-]', '', x) if x else 0
        )
        df_processed[amount_col] = pd.to_numeric(df_processed[amount_col], errors='coerce').fillna(0).astype(int)
        df_processed[date_col] = pd.to_datetime(
            df_processed[date_col], 
            format="%Y년 %m월 %d일",
            errors='coerce'
        )
        df_processed = df_processed.dropna(subset=[date_col, amount_col])
        df_processed['월'] = df_processed[date_col].dt.strftime('%Y-%m')
        df_processed = df_processed.sort_values(by=date_col)
        return df_processed
    except KeyError as e:
        st.error(f"Error: 파일에서 필요한 컬럼을 찾지 못했습니다: {e}")
        return None
    except Exception as e:
        st.error(f"데이터 전처리 중 알 수 없는 오류 발생: {e}")
        return None

# --- 메인 함수 ---
def main():
    st.set_page_config(layout="wide")
    st.title("가계부 분석기 📊 (PDF Ver.)")

    st.sidebar.header("파일 업로드")
    uploaded_files = st.sidebar.file_uploader(
        "카드 사용 내역 .pdf 파일을 업로드하세요", 
        type=["pdf"], 
        accept_multiple_files=True
    )

    if not uploaded_files:
        st.session_state.clear()
        st.info("⬅️ 왼쪽 사이드바에서 .pdf 파일을 업로드해주세요.")
        return

    DATE_COL = "이용일"
    MERCHANT_COL = "이용가맹점"
    AMOUNT_COL = "이용금액"

    # --- 파일 처리 (처음 한 번만 실행) ---
    if 'processed_df' not in st.session_state:
        all_dfs = []
        with st.spinner("PDF 파일을 읽고 처리 중입니다..."):
            for uploaded_file in uploaded_files:
                try:
                    data_header_found = False
                    header_columns = []
                    all_rows = []
                    with pdfplumber.open(uploaded_file) as pdf:
                        for page in pdf.pages:
                            table = page.extract_table()
                            if not table: continue
                            for row in table:
                                row_cleaned = ["" if v is None else str(v).strip() for v in row]
                                if not data_header_found:
                                    if DATE_COL in row_cleaned and AMOUNT_COL in row_cleaned:
                                        data_header_found = True
                                        header_columns = [str(col).strip().split('\n')[0].strip() for col in row]
                                        continue
                                if data_header_found:
                                    if row_cleaned and row_cleaned[0].startswith("202"): 
                                        all_rows.append(row)
                    
                    if data_header_found and all_rows:
                        df = pd.DataFrame(all_rows, columns=header_columns)
                        df.columns = df.columns.astype(str)
                        df = df.dropna(how='all', axis=0).dropna(how='all', axis=1)
                        df['원본파일'] = uploaded_file.name 
                        all_dfs.append(df)
                except Exception as e:
                    st.error(f"'{uploaded_file.name}' PDF 처리 중 오류: {e}")

            if all_dfs:
                combined_df = pd.concat(all_dfs, ignore_index=True)
                required_cols = {DATE_COL, MERCHANT_COL, AMOUNT_COL}
                if not required_cols.issubset(combined_df.columns):
                    missing_cols = required_cols - set(combined_df.columns)
                    st.error(f"오류: PDF에서 필수 컬럼({', '.join(missing_cols)})을 찾지 못했습니다.")
                    st.session_state.processed_df = pd.DataFrame()
                else:
                    processed_df = preprocess_dataframe(combined_df, DATE_COL, AMOUNT_COL, MERCHANT_COL)
                    if processed_df is not None and not processed_df.empty:
                        processed_df['카테고리'] = processed_df[MERCHANT_COL].apply(auto_categorize)
                        st.session_state.processed_df = processed_df
                    else:
                        st.session_state.processed_df = pd.DataFrame()
            else:
                st.session_state.processed_df = pd.DataFrame()

    # --- 분석 및 화면 표시 ---
    processed_df_from_state = st.session_state.get('processed_df')

    if processed_df_from_state is None or processed_df_from_state.empty:
        st.error("파일에서 유효한 데이터를 읽어오지 못했습니다. PDF 내용을 확인해주세요.")
        return

    st.header("📈 분석 결과")
    
    sorted_months = sorted(processed_df_from_state['월'].unique(), reverse=True)
    selected_month = st.selectbox("분석할 월을 선택하세요:", sorted_months)
    
    if selected_month:
        month_df = processed_df_from_state[
            processed_df_from_state['월'] == selected_month
        ].copy()
        
        month_df_spending = month_df[month_df[AMOUNT_COL] > 0]
        total_spent = month_df_spending[AMOUNT_COL].sum()
        total_count = len(month_df_spending)
        
        st.write(f"#### '{selected_month}'월 총 지출: {total_spent:,.0f}원 ({total_count}건)")
        
        # --- 카테고리별 현황 ---
        st.write("---")
        st.write(f"### 📊 '{selected_month}'월 카테고리별 사용 현황")
        
        summary_df = month_df[month_df[AMOUNT_COL] > 0]
        
        category_summary = summary_df.groupby('카테고리')[AMOUNT_COL].sum().reset_index()
        category_summary = category_summary.sort_values(by=AMOUNT_COL, ascending=False)
        category_summary = category_summary.rename(columns={AMOUNT_COL: '총 지출액'})
        
        col1, col2 = st.columns([0.4, 0.6])
        with col1:
            st.dataframe(
                category_summary.style.format({'총 지출액': '{:,.0f}원'}),
                use_container_width=True,
                height=400
            )
        with col2:
            fig = px.pie(
                category_summary, 
                values='총 지출액', 
                names='카테고리', 
                title='카테고리별 지출 비율',
                hole=0.3
            )
            fig.update_layout(margin=dict(l=0, r=0, t=40, b=0))
            st.plotly_chart(fig, use_container_width=True)
        
        # --- 편집 가능한 데이터 테이블 ---
        st.write("---")
        st.write("##### 🔬 상세 지출 내역 (카테고리 수정 가능)")
        
        # ★★★ 수정 1: 안내 문구 변경 ★★★
        st.info("➡️ '카테고리' 컬럼을 더블 클릭하여 수정하고, 모두 완료되면 하단의 '적용하기' 버튼을 누르세요.")

        edited_month_df = st.data_editor(
            month_df,
            column_config={
                "카테고리": st.column_config.SelectboxColumn(
                    "카테고리",
                    options=CATEGORIES,
                    required=True,
                ),
                DATE_COL: st.column_config.DateColumn("이용일", format="YYYY-MM-DD", disabled=True),
                AMOUNT_COL: st.column_config.NumberColumn("이용금액", format="%,.0f원", disabled=True),
                MERCHANT_COL: st.column_config.TextColumn("이용가맹점", width="large", disabled=True),
                "월": None,
                "원본파일": None,
            },
            use_container_width=True,
            height=500,
            disabled=[DATE_COL, AMOUNT_COL, MERCHANT_COL, '원본파일', '월']
        )
        
        # ★★★ 수정 2: 즉시 새로고침 로직(if not month_df.equals...) 삭제 ★★★
        
        # ★★★ 수정 3: '적용하기' 버튼 및 관련 로직 추가 ★★★
        if st.button("🔄 변경 사항 적용하기"):
            # 버튼을 누르면, data_editor의 최종 수정본(edited_month_df)을 
            # 세션 상태(st.session_state.processed_df)에 업데이트합니다.
            st.session_state.processed_df.update(edited_month_df)
            st.success("카테고리 변경 사항이 저장되었습니다! 차트를 새로고침합니다...")
            st.rerun() # 앱을 새로고침하여 상단 차트에 반영

        # --- 일자별 지출 추이 ---
        st.write("---")
        st.write("##### 📈 일자별 지출 추이 (취소내역 제외)")
        daily_spending = month_df_spending.groupby(month_df_spending[DATE_COL].dt.date)[AMOUNT_COL].sum().reset_index()
        daily_spending = daily_spending.rename(columns={DATE_COL: '날짜', AMOUNT_COL: '지출액'})
        st.line_chart(daily_spending.set_index('날짜'))

if __name__ == "__main__":
    main()