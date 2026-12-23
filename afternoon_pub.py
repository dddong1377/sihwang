import datetime
import hmac
import html
import json
import math
import os
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
from zoneinfo import ZoneInfo
from kakao_text import to_kakao_text
from emphasis import emphasize, bold_headings
from card_images import render_card_images
from event_cards import event_cards_panel
from paper_images import render_paper_images

import requests
import streamlit as st
import streamlit.components.v1 as components

from realtime_feed import TossFeed
from archive import save_post, list_posts

try:
    from ip_notice import render_ip_help
except Exception:  # ip_notice.py 가 없으면 예전 안내 문구로 대신합니다
    def render_ip_help(key="ip_help"):
        st.warning("허용 IP 문제로 보입니다. 토스증권 PC 웹 → 설정 → Open API → 허용 IP 관리에 서버 IP를 등록하세요.")
from usage_store import load_usage, add_usage
import dark_ui

from device import sidebar_state as _sidebar_state

st.set_page_config(page_title="MTNW 오후 시황 (공개 데이터 테스트)", layout="wide", initial_sidebar_state=_sidebar_state())

KST = ZoneInfo("Asia/Seoul")
BASE = "https://openapi.tossinvest.com"

# 토스증권 웹 화면의 공개 산업(TICS) API
# 공식 OAuth Open API와 별도이며, 공개 페이지에서 사용하는 읽기 전용 스냅샷입니다.
TOSS_WEB_BASE = "https://wts-info-api.tossinvest.com"
TOSS_WEB_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Referer": "https://www.tossinvest.com/",
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json",
}
WEEKDAYS = "월화수목금토일"
GLOBAL_ITEMS = (
    ("nasdaq", "나스닥", ""),
    ("sp500", "S&P500", ""),
    ("usdkrw", "원/달러 환율", "원"),
)
CAP_RANK_LIMIT = 100
CAP_SUFFIX = " (시총 100위 이내)"
NAVER_WEB_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Referer": "https://finance.naver.com/sise/",
}
NOW_TOKEN = "__NOW__"  # 복사 버튼을 누르는 순간의 시각으로 치환됨

DEFAULT_THEME = "주요업종"
POST_NOTE = " ※ 현재가·등락률 확인 필수"

# KRX 정규장 시간 (이 시간 안에서만 토스 실시간 체결가를 사용합니다)
KRX_OPEN = datetime.time(9, 0)
KRX_CLOSE = datetime.time(15, 30)

# 기준가 출처 표시용
BASE_SOURCE_LABELS = {
    "limit": "토스 상·하한가 역산 (KRX 전일 기준가)",
    "krx": "네이버 KRX 전일 기준가(전일비)",
    "krx_close": "KRX 전일 종가(네이버 일별 시세)",
    "krx_calc": "네이버 등락률 역산(오차 가능)",
    "toss": "토스 일봉(NXT 포함 가능, KRX와 다를 수 있음)",
}

# ---------------------------------------------------------------
# 테마별 키워드 (종목명·기사 제목에서 찾습니다)
# 순서가 앞쪽일수록 동점일 때 우선합니다.
# ---------------------------------------------------------------
THEME_KEYWORDS = [
    ("HBM·반도체",
     "HBM, D램, DRAM, 낸드, NAND, 반도체, 파운드리, 메모리, 소부장, 웨이퍼, 후공정, 패키징, "
     "유리기판, 글라스기판, CXL, 팹리스, 시스템반도체, 전력반도체, 반도체장비, 반도체소재, TSMC, "
     "마이크론, 포토레지스트, 식각, 증착, NPU, SiC, GaN, 테스트소켓, 노광"),
    ("AI",
     "AI, 인공지능, 데이터센터, 엔비디아, 챗GPT, 챗봇, 앤트로픽, 오픈AI, OpenAI, 생성형, LLM, "
     "온디바이스, 피지컬AI, 딥러닝, 머신러닝, 초거대, AI서버, GPU, 소버린, 딥시크, 제미나이, "
     "코파일럿, 슈퍼컴퓨터, 에이전트"),
    ("2차전지",
     "2차전지, 이차전지, 배터리, 양극재, 음극재, 전해질, 전해액, 분리막, 리튬, 전고체, 니켈, "
     "코발트, 흑연, 동박, 폐배터리, 배터리재활용, ESS, 에너지저장, 배터리셀, 파우치, 원통형, "
     "LFP, 나트륨이온, 건식전극"),
    ("바이오·제약",
     "바이오, 제약, 신약, 임상, FDA, 항암, 치료제, 백신, 항체, 세포치료, 유전자, 비만치료제, "
     "GLP-1, 바이오시밀러, 의약품, 기술수출, 기술이전, CDMO, 보톡스, 면역, mRNA, 신약개발, "
     "희귀질환, 임상시험, 줄기세포, 위탁생산, 감염병, 독감, 방역, ADC, 알츠하이머, 품목허가, "
     "신약후보, 약가, 제네릭, 엑소좀, HLB"),
    ("의료기기·헬스케어",
     "의료기기, 임플란트, 미용기기, 디지털헬스, 헬스케어, 체외진단, 진단키트, 원격의료, "
     "비대면진료, 초음파, 의료AI, 덴탈, 치과, 안과, 수술로봇, 건강검진, 진단기기, 의료장비, "
     "요양, 시니어, 고령화, 라식"),
    ("로봇",
     "로봇, 휴머노이드, 자동화, 로보틱스, 협동로봇, 물류로봇, 서비스로봇, 감속기, 액추에이터, "
     "스마트팩토리, 무인화, 옵티머스"),
    ("방산·우주",
     "방산, 방위산업, 미사일, 우주, 위성, K9, 천무, 항공우주, 발사체, 누리호, 레이더, 전차, K2, "
     "잠수함, 전투기, KF-21, 탄약, 국방, 지정학, 스페이스X, 무기수출, 방위, 폴란드"),
    ("드론·UAM",
     "드론, UAM, 도심항공, 에어택시, UAV, 무인기, eVTOL, 자율비행, 무인항공기, 군집비행"),
    ("조선·해운",
     "조선, 선박, LNG선, 해운, 컨테이너선, 조선업, 마스가, MASGA, 해양플랜트, 크루즈선, 벌크선, "
     "운임, 탱커, 선박엔진, 쇄빙선, 해운업, SCFI, BDI, 수주잔고, 선주, 해양, 조선소"),
    ("원전·전력",
     "원전, SMR, 전력, 변압기, 전선, 송전, 원자력, 소형모듈원전, 전력기기, 전력설비, 배전, "
     "초고압, 전력망, 한전, 우라늄, 핵융합, 변전, 케이블, 전력인프라, 가스터빈, 터빈, 전기요금, "
     "전력수요, 그리드, HVDC, 차단기, 개폐기, 한수원, 체코원전, 웨스팅하우스"),
    ("수소·신재생",
     "수소, 연료전지, 태양광, 풍력, 신재생, 탄소중립, 친환경, 그린에너지, 해상풍력, 재생에너지, "
     "탄소배출권, RE100, 수전해, 태양전지, 페로브스카이트, 지열, 바이오에너지, 바이오디젤, "
     "탄소포집, CCUS, 그린수소, 암모니아, 폴리실리콘, 잉곳"),
    ("자동차",
     "자동차, 전기차, 자율주행, 완성차, 타이어, 자동차부품, 전장, 하이브리드, 수소차, 전기차충전, "
     "충전인프라, 로보택시, 테슬라, 커넥티드카, 차량용, 차량용반도체, 전기버스, 트럭, 현대차그룹, "
     "모빌리티, 전동화, 라이다, 변속기"),
    ("디스플레이·IT부품",
     "디스플레이, OLED, 카메라모듈, 스마트폰, PCB, 기판, MLCC, 폴더블, 마이크로LED, 애플, 아이폰, "
     "갤럭시, 플렉시블, 광학, 커넥터, FPCB, 웨어러블, 스마트워치, 스마트글라스, 태블릿, 노트북, "
     "가전, TV, 전자부품, LCD, 반도체기판, 아이패드, 비전프로"),
    ("통신·네트워크",
     "통신, 5G, 6G, 광통신, 광케이블, 통신장비, 위성통신, 통신사, 이동통신, 네트워크, 와이파이, "
     "5G특화망, 광섬유, 저궤도위성, 스타링크, 안테나, 중계기, 이통사, 통신망, 통신3사, 주파수, "
     "로밍, 광모듈, 광트랜시버, 오픈랜"),
    ("소프트웨어·플랫폼",
     "소프트웨어, 소프트, 클라우드, SaaS, 플랫폼, ERP, 빅데이터, 포털, 메신저, 전자정부, 공공SW, "
     "오피스, 구독"),
    ("보안·양자",
     "보안, 사이버보안, 정보보안, 해킹, 랜섬웨어, 암호화, 개인정보, 양자, 양자컴퓨터, 양자컴퓨팅, "
     "양자암호, 양자내성, PQC, 퀀텀, 큐비트, IonQ, 제로트러스트, 사이버, 정보유출, 해커, 디도스, "
     "바이오인증, 생체인증, 전자인증, 지문인식"),
    ("가상자산·블록체인",
     "비트코인, 가상자산, 블록체인, 코인, 스테이블코인, 이더리움, STO, 토큰증권, 암호화폐, 디파이, "
     "NFT, 리플, 솔라나, 가상화폐, 업비트, 두나무, 빗썸, 크립토, 코인베이스, 비트코인ETF, 채굴, "
     "웹3, Web3, 디지털자산, 원화스테이블, 테더, 마이닝, 알트코인, 도지코인, 디지털자산기본법"),
    ("엔터",
     "엔터, K팝, 아이돌, 콘서트, 음반, 엔터테인먼트, 걸그룹, 보이그룹, 앨범, 팬덤, 컴백, 월드투어, "
     "하이브, 공연, 음원, 뮤직, 기획사, 아티스트, 팬콘, 데뷔, 한류, 방탄소년단, BTS, 블랙핑크, "
     "케이팝, 뮤지컬"),
    ("미디어·콘텐츠",
     "콘텐츠, 드라마, 영화, 웹툰, 웹소설, OTT, 넷플릭스, 방송, 광고, 스튜디오, 애니메이션, 캐릭터, "
     "IP, 숏폼, 미디어, 제작사, 티빙, 웨이브, 디즈니, 유튜브, 극장, 박스오피스, 영화관, 편성, "
     "시청률, K콘텐츠, 웹드라마, 만화"),
    ("게임",
     "게임, 신작, 퍼블리싱, 모바일게임, 온라인게임, MMORPG, 스팀, 게임사, e스포츠, 콘솔, 메타버스, "
     "VR, AR, XR, 게임주, 플레이스테이션, 닌텐도, 인디게임, P2E, 리니지, 아이온, 지스타, 신작게임, "
     "사전예약"),
    ("화장품·소비",
     "화장품, 뷰티, 면세, K푸드, 음식료, 코스메틱, 마스크팩, 화장품ODM, 화장품OEM, 중국인관광, "
     "인바운드, 소비, 리오프닝, 패션, 의류, 명품, 생활용품, 소비재, 소비쿠폰, 소비심리, 내수, "
     "내수주, 소비진작, 민생회복쿠폰, 스킨케어, 선크림, 섬유, 신발, 잡화, 아웃도어, 골프웨어, "
     "스포츠웨어, 슈즈, 주얼리"),
    ("식품·유통",
     "식품, 유통업, 유통사, 편의점, 라면, 제과, 주류, 음료, 백화점, 홈쇼핑, 이커머스, 온라인쇼핑, "
     "마트, 대형마트, 식자재, 외식, 프랜차이즈, 배달, 소주, 맥주, 우유, 육가공, 닭고기, 계란, 쿠팡, "
     "라이브커머스, 간편식, HMR, 커피, 제빵, 냉동식품, 밀키트, 과자, 아이스크림, 김치, 건강기능식품, "
     "건기식, 프로틴"),
    ("항공·여행",
     "항공, 여행, 카지노, 호텔, 크루즈, 레저, 항공사, 저비용항공, LCC, 공항, 관광, 리조트, 항공화물, "
     "유류할증료, 골프, 캠핑, 면세점, 해외여행, 여행객, 노선, 여객, 항공권, 관광객, 외국인관광객, "
     "한한령, 중국단체관광, 무비자"),
    ("금융",
     "은행, 증권, 보험, 금융지주, 배당, 저축은행, 카드사, 핀테크, 인터넷은행, 밸류업, 자사주, 증권사, "
     "캐피탈, 리츠, 자산운용, 배당성향, 주주환원, 금융주, 금융당국, 예대마진, 순이자마진, NIM, "
     "보험사, 손해보험, 생명보험, 지주사, 자사주소각, 배당락, 중간배당"),
    ("건설·부동산",
     "건설, 부동산, 분양, 재건축, 재개발, 건자재, 시멘트, 레미콘, 주택, 아파트, 신도시, 건설사, "
     "토목, 인프라, 주택공급, 도시정비, PF, 리모델링, 해외수주, 플랜트, 건축, 인테리어, 가구, 청약, "
     "공공택지, 철근, 골재, 대출규제"),
    ("정유·에너지",
     "정유, 유가, 에너지, 석유, 가스, LNG, 천연가스, 원유, 도시가스, 석유화학, 정제마진, OPEC, 셰일, "
     "휘발유, 주유소, 석탄, 정유사, 나프타, 산유국, 감산, WTI, 브렌트유, 국제유가, LPG, 가스공사, "
     "에틸렌, 정유주"),
    ("철강·소재",
     "철강, 화학, 비철, 구리, 알루미늄, 아연, 희토류, 강관, 철광석, 후판, 스테인리스, 합성수지, "
     "비철금속, 마그네슘, 텅스텐, 핵심광물, 탄소섬유, 철스크랩, 열연, 냉연, 도금강판, 특수강, 강재, "
     "몰리브덴, 안티모니, 갈륨, 게르마늄, 희소금속, 광물, 전기동"),
    ("농업·비료",
     "농업, 비료, 종자, 스마트팜, 곡물, 사료, 식량, 농기계, 축산, 양돈, 곡물가격, 옥수수, 대두, "
     "농산물, 식량안보, 작황, 가뭄, 채소, 과일, 농약, 살충제, 농작물, 수산, 양식, 요소수, 질소비료"),
    ("교육·출산·키즈",
     "교육, 에듀테크, 출산, 저출산, 육아, 유아, 영유아, 학습지, 교과서, 어린이, 출산율, 아동, 보육, "
     "키즈, 완구, 장난감, 인구절벽, 학원, 수능, 입시, 사교육, 출산장려, 출생아, 신생아, 임신, 난임, "
     "산후조리, 분유, 기저귀, 유모차, 어린이집"),
    ("환경·재활용",
     "폐기물, 재활용, 수처리, 미세먼지, 폐플라스틱, 소각, 하수처리, 폐수, 업사이클, 폐수처리, "
     "대기오염, 환경설비, 정수, 상하수도, 매립, 폐자원, 순환경제, 폐지, 고철"),
    ("재건·남북경협",
     "재건, 우크라이나, 남북, 북한, 경협, 철도, 휴전, 종전, 가자, 중동재건, 대북, DMZ, 접경지, 통일, "
     "남북경협, 대북송전, 철도부설, 시베리아, 금강산, 개성공단, 비핵화, 재건사업, 우크라, 평화협상, "
     "종전협상, 재건수혜"),
    ("트럼프·관세",
     "트럼프, 관세, 보호무역, 무역협상, 상호관세, 통상, 무역전쟁, 관세폭탄, 무역분쟁, 수출규제, "
     "무역합의, 자국우선, 관세유예, 관세협상, 철강관세, 반도체관세, 트럼프수혜, 미중무역, 미중갈등, "
     "대미수출, FTA, 상계관세, 반덤핑, 중국견제"),
    ("정치·정책",
     "대선, 총선, 지방선거, 정치인, 공약, 선거, 상법개정, 주주충실의무, 추경, 지역화폐, 감세, "
     "세제개편, 규제완화, 국책사업, 정책수혜"),
    ("반려동물",
     "반려동물, 펫, 동물병원, 반려견, 반려묘, 고양이, 강아지, 펫푸드, 동물의약품, 수의, 펫보험, "
     "애견, 동물용"),
]

# ---------------------------------------------------------------
# 종목명 → 테마 (이름에 업종 단어가 없는 대표 종목용, 최우선 적용)
# ---------------------------------------------------------------
STOCK_THEMES = {
    "HBM·반도체":
        "삼성전자, SK하이닉스, SK스퀘어, 한미반도체, 리노공업, 이오테크닉스, 주성엔지니어링, 원익IPS, "
        "테스, 피에스케이, 유진테크, 솔브레인, 동진쎄미켐, 하나마이크론, 두산테스나, 이수페타시스, "
        "DB하이텍, 티씨케이, 에스티아이, HPSP, 케이씨텍, 프로텍, 와이씨, 에이피티씨, 네패스, "
        "제주반도체, 어보브반도체, 가온칩스, 오픈엣지테크놀로지, 심텍, 대덕전자, 해성디에스, "
        "ISC, 파크시스템스, 원익머트리얼즈, 램테크놀러지, 후성, 퀄리타스반도체, 인텍플러스, "
        "에스에프에이, 한솔케미칼, SK실트론, 윈팩, 엘오티베큠, 월덱스, 에이디테크놀로지, 라온텍",
    "AI":
        "NAVER, 네이버, 카카오, 삼성SDS, 솔트룩스, 코난테크놀로지, 마음AI, 라온피플, 플리토, 셀바스AI, "
        "바이브컴퍼니, 알체라, 제이엘케이, 크라우드웍스, 엑셈, 위세아이텍",
    "2차전지":
        "LG에너지솔루션, 삼성SDI, 에코프로, 에코프로비엠, 에코프로머티, 엘앤에프, 포스코퓨처엠, "
        "SK이노베이션, SK아이이테크놀로지, 더블유씨피, 솔루스첨단소재, 성일하이텍, 코스모신소재, "
        "대주전자재료, 천보, 나노신소재, 엔켐, 원준, 씨아이에스, 필에너지, 롯데에너지머티리얼즈, "
        "LG화학, 피엔티, 코윈테크, 하나기술, 이엔플러스, 에이프로",
    "바이오·제약":
        "셀트리온, 삼성바이오로직스, 삼성에피스홀딩스, 알테오젠, 유한양행, 한미약품, 한미사이언스, "
        "SK바이오팜, SK바이오사이언스, 리가켐바이오, 레고켐바이오, 에이비엘바이오, 삼천당제약, "
        "대웅제약, GC녹십자, 녹십자, 종근당, 보령, 휴젤, 파마리서치, 펩트론, 오스코텍, 코오롱티슈진, "
        "제넥신, 디앤디파마텍, 인벤티지랩, 큐리옥스바이오시스템즈, 동국제약, 일동제약, 대웅, "
        "한올바이오파마, 크리스탈지노믹스, 메지온, 유틸렉스, 씨젠, 에스디바이오센서, 지씨셀, "
        "차바이오텍, 네이처셀",
    "의료기기·헬스케어":
        "클래시스, 루닛, 뷰노, 인바디, 오스템임플란트, 덴티움, 디오, 레이, 원텍, 제이시스메디칼, "
        "아이센스, 휴메딕스, 바텍, 큐렉소, 딥노이드",
    "로봇":
        "두산로보틱스, 레인보우로보틱스, 로보티즈, 에스피지, 뉴로메카, 휴림로봇, 로보스타, 티로보틱스, "
        "하이젠알앤엠, 에스비비테크, 유일로보틱스, 아진엑스텍, 현대무벡스",
    "방산·우주":
        "한화에어로스페이스, LIG넥스원, 한국항공우주, 현대로템, 한화시스템, 풍산, 빅텍, 스페코, 퍼스텍, "
        "휴니드, 켄코아에어로스페이스, 이노스페이스, 쎄트렉아이, 인텔리안테크, AP위성, 컨텍, "
        "SNT다이내믹스, SNT모티브, 아이쓰리시스템, 한화, 한화비전, 에이스크래프트, 제노코, 아스트",
    "드론·UAM":
        "파블로항공, 오브젝트, 유콘시스템, 두산모빌리티이노베이션",
    "조선·해운":
        "HD한국조선해양, HD현대중공업, 삼성중공업, 한화오션, HD현대미포, HD현대마린솔루션, 한국카본, "
        "동성화인텍, 세진중공업, 삼영엠텍, HMM, 팬오션, 흥아해운, KSS해운, 대한해운, 현대미포조선, "
        "케이에스피, 성광벤드, 하이록코리아, 현대중공업",
    "원전·전력":
        "한국전력, 두산에너빌리티, 한전기술, 한전KPS, 우리기술, 보성파워텍, 비에이치아이, 일진전기, "
        "제룡전기, 산일전기, LS ELECTRIC, LS일렉트릭, HD현대일렉트릭, 효성중공업, 대한전선, LS, 가온전선, "
        "일진파워, 서전기전, 선도전기, 광명전기, 대원전선, 에너토크, 서호전기",
    "수소·신재생":
        "한화솔루션, OCI홀딩스, OCI, 두산퓨얼셀, 에스퓨얼셀, 일진하이솔루스, 씨에스윈드, 대명에너지, "
        "현대에너지솔루션, 신성이엔지, SK오션플랜트, 유니슨, 동국S&C, 삼강엠앤티, 에코바이오, "
        "HD현대에너지솔루션",
    "자동차":
        "현대차, 기아, 현대모비스, 현대위아, 현대오토에버, 만도, HL만도, 한온시스템, 한국타이어앤테크놀로지, "
        "금호타이어, 넥센타이어, 에스엘, 화신, 성우하이텍, 현대글로비스, 서연이화, KG모빌리티, 쌍용차, "
        "대동, 평화정공, 한국단자, 센트랄, 모트렉스, SNT홀딩스, 에스코넥",
    "디스플레이·IT부품":
        "삼성전기, LG이노텍, LG디스플레이, 덕산네오룩스, 아이티엠반도체, 비에이치, 파트론, 뉴프렉스, "
        "인터플렉스, LG전자, 이녹스첨단소재, 캠시스, 엠씨넥스, 아모텍, 세경하이테크, 켐트로닉스, "
        "서울반도체, 서울바이오시스, 와이솔, 알에프텍, 자화전자, 코리아써키트",
    "통신·네트워크":
        "SK텔레콤, KT, LG유플러스, SK브로드밴드, 케이엠더블유, 쏠리드, 우리넷, 에이스테크, 다산네트웍스, "
        "RFHIC, 이노와이어리스, 대한광통신, 오이솔루션, 빛과전자, 코위버, 옵티시스, 유비쿼스, "
        "기가레인, 에이치에프알, 머큐리",
    "소프트웨어·플랫폼":
        "한글과컴퓨터, 더존비즈온, 알서포트, 영림원소프트랩, 한컴, 티맥스소프트, 다우기술, 와이즈넛, "
        "이스트소프트",
    "보안·양자":
        "안랩, 파수, 라온시큐어, 지니언스, 윈스, 소프트캠프, 시큐센, 케이사인, 아이씨티케이, "
        "한국정보인증, 드림시큐리티, 에스넷시스템, 인포바인, SGA, 이글루, 지란지교시큐리티, 싸이버원, "
        "아톤, 이니텍, 한국전자인증",
    "가상자산·블록체인":
        "우리기술투자, 한화투자증권, 다날, 갤럭시아머니트리, 비덴트, 티사이언티픽, 한컴위드, "
        "컴투스홀딩스, 네오위즈홀딩스, 아이티센, 코나아이",
    "엔터":
        "하이브, 에스엠, SM, JYP Ent., JYP엔터테인먼트, 와이지엔터테인먼트, YG엔터테인먼트, 디어유, "
        "에프엔씨엔터, 큐브엔터, 팬엔터테인먼트, 지니뮤직, 키이스트, 판타지오",
    "미디어·콘텐츠":
        "스튜디오드래곤, CJ ENM, 콘텐트리중앙, 쇼박스, NEW, 위지윅스튜디오, 덱스터, 에이스토리, "
        "대원미디어, 초록뱀미디어, 스튜디오산타클로스, 제일기획, 이노션, HS애드, 디앤씨미디어, "
        "키다리스튜디오",
    "게임":
        "크래프톤, 엔씨소프트, 넷마블, 펄어비스, 카카오게임즈, 위메이드, 컴투스, 네오위즈, 웹젠, "
        "데브시스터즈, 시프트업, 선데이토즈, 넥슨게임즈, 위메이드플레이, 조이시티, 엠게임, 그라비티, "
        "액토즈소프트, 한빛소프트, 게임빌, 드래곤플라이, NHN",
    "화장품·소비":
        "아모레퍼시픽, 아모레G, LG생활건강, 코스맥스, 한국콜마, 실리콘투, 에이피알, 클리오, 토니모리, "
        "잇츠한불, 브이티, 달바글로벌, 마녀공장, 아이패밀리에스씨, 제이준코스메틱, 호텔신라, F&F, "
        "한세실업, 영원무역, 휠라홀딩스, 신성통상, 코웨이, 연우, 펌텍코리아, 씨앤씨인터내셔널, "
        "카버코리아, 락앤락, 베이직하우스, 태평양물산, LF",
    "식품·유통":
        "삼양식품, 농심, 오리온, CJ제일제당, 롯데웰푸드, 오뚜기, 하이트진로, 롯데칠성, 풀무원, 대상, "
        "동원F&B, 사조대림, 하림지주, 하림, 빙그레, 매일유업, 남양유업, 크라운해태홀딩스, 이마트, "
        "롯데쇼핑, BGF리테일, GS리테일, 신세계, 현대백화점, 신세계푸드, 동서, 샘표식품, 오리온홀딩스, "
        "지에스홈쇼핑, 현대홈쇼핑, 롯데하이마트, 농심홀딩스",
    "항공·여행":
        "대한항공, 제주항공, 진에어, 티웨이항공, 에어부산, 아시아나항공, 파라다이스, 강원랜드, GKL, "
        "하나투어, 모두투어, 롯데관광개발, 한진칼, 노랑풍선, 참좋은여행, 아난티, 그랜드코리아레저",
    "금융":
        "KB금융, 신한지주, 하나금융지주, 우리금융지주, 기업은행, BNK금융지주, JB금융지주, DGB금융지주, "
        "삼성증권, 미래에셋증권, 키움증권, NH투자증권, 한국금융지주, 대신증권, 메리츠금융지주, 삼성생명, "
        "삼성화재, DB손해보험, 현대해상, 한화생명, 카카오뱅크, 카카오페이, SK증권, 유안타증권, 교보증권, "
        "신영증권, 부국증권, 상상인증권, 한화손해보험, 롯데손해보험, 코리안리, 메리츠화재, 동양생명",
    "건설·부동산":
        "현대건설, 삼성물산, DL이앤씨, GS건설, 대우건설, HDC현대산업개발, 태영건설, 코오롱글로벌, "
        "금호건설, 쌍용C&E, 한일시멘트, 아세아시멘트, 삼표시멘트, KCC, 한샘, 현대엘리베이터, 삼성E&A, "
        "DL, 두산건설, 한신공영, 서희건설, 계룡건설, HL디앤아이한라, 신세계건설, 롯데건설, 동신건설",
    "정유·에너지":
        "S-Oil, 에쓰오일, GS, SK가스, E1, 한국가스공사, 롯데케미칼, 금호석유화학, 대한유화, "
        "포스코인터내셔널, 흥구석유, 중앙에너비스, 극동유화, 한국석유, 대성에너지, 삼천리, 서울가스, "
        "코오롱유화, 롯데정밀화학, 이수화학",
    "철강·소재":
        "POSCO홀딩스, 포스코홀딩스, 현대제철, 동국제강, 고려아연, 영풍, 세아베스틸지주, 세아제강지주, "
        "대한제강, KG스틸, 동국씨엠, 한국철강, 풍산홀딩스, 세아제강, 세아홀딩스, 화승알앤에이, 알루코, "
        "삼아알미늄, 대창단조, 이구산업, 포스코엠텍, 조일알미늄, 한일철강, 문배철강, 대호에이엘",
    "농업·비료":
        "남해화학, 효성오앤비, 조비, 대유, 사조동아원, 팜스코, 이지바이오, 대한제당, 한일사료, 현대사료, "
        "우성사료, 농우바이오, 아시아종묘, 경농, 동방아그로, 선진",
    "교육·출산·키즈":
        "대교, 웅진씽크빅, 메가스터디교육, 디지털대성, 아이스크림에듀, 비상교육, 아가방컴퍼니, 손오공, "
        "오로라, 메가스터디, 이투스, YBM넷, 크레버스, 웅진, NE능률, 지학사, 천재교육, 천재교과서",
}


def _split_words(text):
    return [word.strip() for word in text.split(",") if word.strip()]


def _keyword_regex(words):
    """영문·숫자만으로 된 키워드는 다른 단어 속에서 걸리지 않도록 경계를 둡니다."""

    parts = []

    for word in sorted(set(words), key=len, reverse=True):
        escaped = re.escape(word)

        if re.fullmatch(r"[A-Za-z0-9&+.\-]+", word):
            escaped = rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])"

        parts.append(escaped)

    return re.compile("|".join(parts), re.I)


def _norm_name(name):
    return re.sub(r"\s+", "", str(name)).upper()


THEMES = [
    (label, _keyword_regex(_split_words(words)))
    for label, words in THEME_KEYWORDS
]

STOCK_THEME_BY_NAME = {}

for _label, _names in STOCK_THEMES.items():
    for _name in _split_words(_names):
        STOCK_THEME_BY_NAME.setdefault(_norm_name(_name), _label)


def classify_theme(name, texts=()):
    """
    종목 테마 판별.
    1) 대표 종목명 목록에 있으면 그 테마
    2) 종목명 키워드(가중치 3) + 기사 제목 키워드(가중치 1) 점수가 가장 높은 테마
    3) 아무것도 없으면 '주요업종'
    """

    key = _norm_name(name)

    if key in STOCK_THEME_BY_NAME:
        return STOCK_THEME_BY_NAME[key]

    name_text = str(name)
    news_text = " ".join(str(text) for text in texts)

    best_label = DEFAULT_THEME
    best_score = 0

    for label, pattern in THEMES:
        name_hits = {hit.lower() for hit in pattern.findall(name_text)}
        news_hits = {hit.lower() for hit in pattern.findall(news_text)}

        score = 3 * len(name_hits) + len(news_hits)

        if score > best_score:
            best_label, best_score = label, score

    return best_label



EXCLUDE = re.compile(
    r"스팩|제\d+호|ETN|KODEX|TIGER|ACE |SOL |RISE|HANARO|KOSEF|ARIRANG|PLUS |KIWOOM|우$"
)


def secret(key, default=""):
    """Streamlit Secrets 또는 환경변수에서 설정값을 가져옵니다."""
    try:
        value = st.secrets.get(key)
    except Exception:
        value = None

    return str(value) if value else os.getenv(key, default)


def login():
    """사이트 접속 비밀번호 확인."""
    expected = secret("app_password")

    if not expected:
        st.error("Streamlit Secrets에 app_password를 설정하세요.")
        return False

    def verify():
        entered = st.session_state.get("pw", "").encode()
        st.session_state["pw_ok"] = hmac.compare_digest(
            entered,
            expected.encode()
        )
        st.session_state["pw"] = ""

    if st.session_state.get("pw_ok"):
        return True

    st.title("MTNW 시황")

    st.text_input(
        "비밀번호",
        type="password",
        key="pw",
        on_change=verify
    )

    if st.session_state.get("pw_ok") is False:
        st.error("비밀번호가 올바르지 않습니다.")

    return False


if not login():
    st.stop()


CLIENT_ID = secret("TOSS_CLIENT_ID")
CLIENT_SECRET = secret("TOSS_CLIENT_SECRET")

NAVER_ID = secret("NAVER_CLIENT_ID")
NAVER_SECRET = secret("NAVER_CLIENT_SECRET")


class TossError(Exception):
    """토스증권 API 관련 오류."""
    pass


@st.cache_data(ttl=20 * 60 * 60, show_spinner=False)
def get_token(client_id, client_secret):
    """토스증권 API 액세스 토큰 발급."""

    if not client_id or not client_secret:
        raise TossError(
            "TOSS_CLIENT_ID / TOSS_CLIENT_SECRET이 "
            "Streamlit Secrets에 없습니다."
        )

    try:
        response = requests.post(
            f"{BASE}/oauth2/token",
            data={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
            },
            headers={
                "Content-Type": "application/x-www-form-urlencoded"
            },
            timeout=12,
        )

    except requests.RequestException as error:
        raise TossError(
            f"토큰 서버 연결 실패: {error}"
        ) from error

    if response.status_code != 200:
        raise TossError(
            f"토큰 발급 실패 HTTP {response.status_code}: "
            f"{response.text[:500]}"
        )

    token_data = response.json()
    token = token_data.get("access_token")

    if not token:
        raise TossError(
            "토큰 응답에 access_token이 없습니다: "
            f"{response.text[:300]}"
        )

    return token


@st.cache_resource(show_spinner=False)
def get_feed():
    """웹소켓 연결은 서버(프로세스)당 1개만 만듭니다. (계정당 동시 연결 2개 한도)"""

    return TossFeed(lambda: get_token(CLIENT_ID, CLIENT_SECRET))


_PUB = {"blocked_until": 0.0}


def public_mode():
    """공개 데이터 모드 여부.
    Secrets의 OPENAPI_MODE: off(기본, 토스 Open API를 아예 쓰지 않음) / auto(먼저 시도하고
    403이면 10분간 공개 데이터로 전환) / on(항상 토스 Open API 사용)."""

    mode = str(secret("OPENAPI_MODE", "off")).strip().lower()

    if mode == "on":
        return False

    if mode == "auto":
        return time.time() < _PUB["blocked_until"]

    return True


def api_get(path, params=None):
    """토큰이 무효화(401)되면 저장된 토큰을 지우고 새로 받아 한 번 더 시도합니다."""

    if public_mode():
        raise TossError("공개 데이터 모드: 토스 Open API를 호출하지 않습니다.")

    try:
        return _api_get(path, params)

    except TossError as error:
        text = str(error)

        if "HTTP 403" in text and str(secret("OPENAPI_MODE", "off")).strip().lower() == "auto":
            _PUB["blocked_until"] = time.time() + 600

        if "HTTP 401" in text or "token-revoked" in text:
            get_token.clear()
            return _api_get(path, params)

        raise


def _api_get(path, params=None):
    """토스증권 API GET 요청 (연결 오류·5xx는 최대 3회 재시도)."""

    token = get_token(CLIENT_ID, CLIENT_SECRET)

    response = None
    last_error = None

    for attempt in range(3):
        try:
            response = requests.get(
                f"{BASE}{path}",
                params=params or {},
                headers={
                    "Authorization": f"Bearer {token}"
                },
                timeout=(6, 15),
            )

            if response.status_code < 500:
                break

        except requests.RequestException as error:
            last_error = error

        time.sleep(1.5 * (attempt + 1))

    if response is None:
        raise TossError(
            f"{path} 연결 실패({type(last_error).__name__}): "
            f"{str(last_error)[-120:]}"
        )

    if response.status_code != 200:
        try:
            detail = response.json()
        except ValueError:
            detail = response.text[:400]

        if response.status_code == 403:
            raise TossError(
                "HTTP 403: 토스증권 Open API 허용 IP에 "
                "배포 서버 IP를 등록했는지 확인하세요. "
                f"{detail}"
            )

        if response.status_code == 429:
            raise TossError(
                "HTTP 429: 요청 한도 초과. "
                f"Retry-After={response.headers.get('Retry-After', '미제공')}. "
                f"{detail}"
            )

        raise TossError(
            f"{path} HTTP {response.status_code}: {detail}"
        )

    data = response.json()

    if data.get("error"):
        error_data = data["error"]

        raise TossError(
            f"{error_data.get('code')}: "
            f"{error_data.get('message')}"
        )

    return data.get("result", {})


def num(value, default=None):
    """숫자 변환."""

    try:
        return float(str(value).replace(",", ""))

    except (TypeError, ValueError):
        return default


def krx_regular_open(now=None):
    """KRX 정규장(평일 09:00~15:30) 시간인지 확인합니다.
    이 시간 밖에는 토스 체결가에 대체거래소(NXT) 체결이 섞일 수 있어
    KRX 기준 등락률을 흐트러뜨리므로, 네이버(KRX) 값을 그대로 씁니다."""

    now = now or datetime.datetime.now(KST)

    if now.weekday() >= 5:
        return False

    return KRX_OPEN <= now.time() < KRX_CLOSE


def _get_indices_openapi():
    """
    코스피·코스닥 지수 조회 (토스 Open API).

    주의:
    아래 시장 지표 API 경로와 응답 필드는
    실제 토스 API 명세에 맞는지 별도 검증이 필요합니다.
    """

    result = api_get(
        "/api/v1/market-indicators/prices",
        {
            "symbols": "KOSPI,KOSDAQ"
        }
    )

    if isinstance(result, dict):
        rows = result.get("prices", [])
    elif isinstance(result, list):
        rows = result
    else:
        rows = []

    by_symbol = {
        item.get("symbol"): item
        for item in rows
        if isinstance(item, dict)
    }

    output = {}

    for symbol in ("KOSPI", "KOSDAQ"):
        item = by_symbol.get(symbol, {})

        price = num(item.get("lastPrice"))
        pct = None

        try:
            candle_result = api_get(
                f"/api/v1/market-indicators/{symbol}/candles",
                {
                    "interval": "1d",
                    "count": 3,
                }
            )

            candles = candle_result.get("candles", [])

            if price is not None and len(candles) >= 2:
                previous_close = num(
                    candles[1].get("closePrice")
                )

                if previous_close:
                    pct = (
                        price / previous_close - 1
                    ) * 100

        except Exception:
            pass

        output[symbol.lower()] = {
            "price": price,
            "pct": pct,
            "timestamp": item.get("timestamp"),
        }

    return output


NAVER_MOBILE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36",
    "Referer": "https://m.stock.naver.com/",
}


def _market_final(epoch=None):
    """정규장 종료(15:30) 이후에 받은 값이면 마감 확정값으로 봅니다."""

    moment = (
        datetime.datetime.fromtimestamp(epoch, KST)
        if epoch else datetime.datetime.now(KST)
    )

    return moment.weekday() < 5 and moment.time() >= KRX_CLOSE


@st.cache_data(ttl=60, show_spinner=False)
def naver_index_quote(symbol):
    """네이버 모바일 증권 지수 API(비공식). 실패하면 None."""

    try:
        response = requests.get(
            f"https://m.stock.naver.com/api/index/{symbol}/basic",
            headers=NAVER_MOBILE_HEADERS,
            timeout=8,
        )

        if response.status_code != 200:
            return None

        data = response.json()
        price = num(data.get("closePrice"))
        pct = num(data.get("fluctuationsRatio"))
        change = num(data.get("compareToPreviousClosePrice"))

        # 등락률 부호가 전일비 부호와 어긋나면 전일비로 다시 계산합니다.
        if price and change is not None:
            previous = price - change

            if previous:
                calc = change / previous * 100

                if pct is None or (pct != 0 and calc * pct < 0):
                    pct = calc

        if not price:
            return None

        return {"price": price, "pct": pct, "fetched": time.time()}

    except Exception:
        return None


def get_indices_public():
    """코스피·코스닥: 네이버가 기본, 야후는 대조용(네이버가 안 되면 야후 값)."""

    output = {}

    for key, naver_code, yahoo_code in (
        ("kospi", "KOSPI", "^KS11"),
        ("kosdaq", "KOSDAQ", "^KQ11"),
    ):
        naver = naver_index_quote(naver_code)
        yahoo = yahoo_quote(yahoo_code)

        base, source = (naver, "네이버") if naver else (None, "")

        if base is None and yahoo and yahoo.get("price"):
            base, source = ({**yahoo, "fetched": time.time()}, "야후")

        check = None

        if naver and yahoo and yahoo.get("price"):
            diff = abs(naver["price"] / yahoo["price"] - 1) * 100
            check = {"ok": diff <= 0.3, "diff": diff, "with": "야후"}

        output[key] = {
            "price": base["price"] if base else None,
            "pct": base["pct"] if base else None,
            "timestamp": None,
            "source": source,
            "fetched": base["fetched"] if base else None,
            "check": check,
        }

    return output


def get_indices():
    """토스 Open API가 되면 그 값, 안 되거나 공개 데이터 모드면 네이버·야후."""

    if not public_mode():
        try:
            output = _get_indices_openapi()

            if all(output.get(k, {}).get("price") for k in ("kospi", "kosdaq")):
                for item in output.values():
                    item["source"] = "토스 Open API"
                    item["fetched"] = time.time()

                return output

        except Exception:
            pass

    return get_indices_public()


YAHOO_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; MTNW-Market/1.0)"}


@st.cache_data(ttl=60, show_spinner=False)
def yahoo_quote(symbol):
    """
    야후 파이낸스 차트 API(비공식)로 현재가와 전일 대비 등락률 조회.
    실패하면 None을 반환하므로 앱 전체가 멈추지 않습니다.
    """

    try:
        response = requests.get(
            "https://query1.finance.yahoo.com/v8/finance/chart/"
            f"{quote(symbol, safe='')}",
            params={"range": "1d", "interval": "1d"},
            headers=YAHOO_HEADERS,
            timeout=8,
        )

        if response.status_code != 200:
            return None

        meta = response.json()["chart"]["result"][0]["meta"]

        price = num(meta.get("regularMarketPrice"))

        previous = (
            num(meta.get("chartPreviousClose"))
            or num(meta.get("previousClose"))
        )

        pct = None

        if price is not None and previous:
            pct = (price / previous - 1) * 100

        return {"price": price, "pct": pct}

    except Exception:
        return None


@st.cache_data(ttl=60, show_spinner=False)
def _naver_usdkrw_html():
    """네이버 금융 시장지표(HTML)의 미국 USD 환율. 실패하면 None."""

    try:
        response = requests.get(
            "https://finance.naver.com/marketindex/",
            headers=NAVER_WEB_HEADERS,
            timeout=8,
        )

        if response.status_code != 200:
            return None

        page = decode_naver(response.content)
        start = page.find("FX_USDKRW")

        if start < 0:
            return None

        segment = page[start:start + 1500]
        value = re.search(r'class="value">\s*([\d,.]+)\s*<', segment)
        change = re.search(r'class="change">\s*([\d,.]+)\s*<', segment)

        price = num(value.group(1)) if value else None

        if not price:
            return None

        pct = None

        if change:
            amount = num(change.group(1)) or 0
            down = ("point_dn" in segment[:600]) or ("하락" in segment[:900])
            amount = -amount if down else amount
            previous = price - amount

            if previous:
                pct = amount / previous * 100

        return {"price": price, "pct": pct, "fetched": time.time()}

    except Exception:
        return None


@st.cache_data(ttl=60, show_spinner=False)
def _naver_usdkrw_mobile():
    """네이버 모바일 증권 환율 API(비공식)."""

    try:
        response = requests.get(
            "https://m.stock.naver.com/front-api/marketIndex/productDetail",
            params={"category": "exchange", "reutersCode": "FX_USDKRW"},
            headers=NAVER_MOBILE_HEADERS,
            timeout=8,
        )

        if response.status_code != 200:
            return None

        data = response.json().get("result") or {}
        price = num(data.get("closePrice"))
        pct = num(data.get("fluctuationsRatio"))

        if not price:
            return None

        return {"price": price, "pct": pct, "fetched": time.time()}

    except Exception:
        return None


def naver_usdkrw():
    return _naver_usdkrw_html() or _naver_usdkrw_mobile()


def get_usdkrw():
    """
    원/달러 환율 조회.
    현재 환율은 토스증권 API, 등락률은 야후(KRW=X) 기준입니다.
    토스 조회가 실패하면 야후 값으로 대체합니다.
    """

    price = None
    from_toss = False

    try:
        result = api_get(
            "/api/v1/exchange-rate",
            {
                "baseCurrency": "USD",
                "quoteCurrency": "KRW",
            }
        )

        if isinstance(result, dict):
            price = num(result.get("rate"))
            from_toss = price is not None

    except Exception:
        price = None

    yahoo = yahoo_quote("KRW=X")
    naver = None if from_toss else naver_usdkrw()

    pct = yahoo["pct"] if yahoo else None
    source = "토스 Open API" if from_toss else ""

    if price is None and naver:
        price, pct, source = naver["price"], naver["pct"], "네이버(고시 환율)"

    if price is None and yahoo:
        price, source = yahoo["price"], "야후"

    check = None

    if yahoo and yahoo.get("price") and price and source != "야후":
        diff = abs(price / yahoo["price"] - 1) * 100
        check = {"ok": diff <= 0.5, "diff": diff, "with": "야후"}

    return {
        "price": price,
        "pct": pct,
        "source": source,
        "fetched": time.time(),
        "check": check,
    }


def get_global_markets():
    """나스닥·S&P500 지수와 원/달러 환율 조회."""

    nasdaq = yahoo_quote("^IXIC") or {}
    sp500 = yahoo_quote("^GSPC") or {}

    return {
        "nasdaq": {
            "price": nasdaq.get("price"),
            "pct": nasdaq.get("pct"),
        },
        "sp500": {
            "price": sp500.get("price"),
            "pct": sp500.get("pct"),
        },
        "usdkrw": get_usdkrw(),
    }


def get_stock_names(symbols):
    """종목 코드에 해당하는 종목명 조회."""

    names = {}

    for start in range(0, len(symbols), 200):
        batch = symbols[start:start + 200]

        if not batch:
            continue

        try:
            rows = api_get(
                "/api/v1/stocks",
                {
                    "symbols": ",".join(batch)
                }
            )

            if isinstance(rows, dict):
                rows = rows.get("stocks", [])

            if isinstance(rows, list):
                for row in rows:
                    if not isinstance(row, dict):
                        continue

                    symbol = str(
                        row.get("symbol", "")
                    ).strip()

                    name = (
                        row.get("name")
                        or row.get("stockName")
                        or row.get("displayName")
                    )

                    if symbol and name:
                        names[symbol] = str(name).strip()

        except Exception:
            continue

    return names


def get_rankings(mode="up", duration="1d"):
    """
    상승·하락 종목 순위 조회 ("국내 전체 종목" 모드).

    주의:
    - /api/v1/rankings 및 전달 파라미터는 토스 API의 실제 명세와 일치하는지 확인해야 합니다.
    - 이 모드의 등락률은 토스가 계산한 값이라 KRX 기준가와 다를 수 있습니다.
      (KRX 기준은 '시총 100위 이내' 모드에서 적용됩니다.)
    """

    rank_type = (
        "TOP_GAINERS"
        if mode == "up"
        else "TOP_LOSERS"
    )

    result = api_get(
        "/api/v1/rankings",
        {
            "type": rank_type,
            "marketCountry": "KR",
            "duration": duration,
            "count": 100,
            "excludeInvestmentCaution": True,
        }
    )

    if isinstance(result, list):
        rows = result
        ranked_at = None

    elif isinstance(result, dict):
        rows = result.get("rankings", [])
        ranked_at = result.get("rankedAt")

    else:
        rows = []
        ranked_at = None

    symbols = [
        str(row.get("symbol", "")).strip()
        for row in rows
        if isinstance(row, dict) and row.get("symbol")
    ]

    names = get_stock_names(symbols)

    stocks = []

    for row in rows:
        if not isinstance(row, dict):
            continue

        symbol = str(
            row.get("symbol", "")
        ).strip()

        name = names.get(symbol)

        if not name or EXCLUDE.search(name):
            continue

        price_data = row.get("price") or {}

        change = num(price_data.get("changeRate"))
        price = num(price_data.get("lastPrice"))

        if change is None or price is None:
            continue

        # changeRate가 비율로 반환된다는 전제입니다.
        # 실제 응답 형식에 따라 계산식을 확인해야 합니다.
        pct = change * 100

        if mode == "up" and pct <= 0:
            continue

        if mode == "down" and pct >= 0:
            continue

        theme = classify_theme(name)

        stocks.append({
            "name": name,
            "symbol": symbol,
            "price": price,
            "pct": pct,
            "base_price": num(
                price_data.get("basePrice")
            ),
            "base_source": "toss",
            "rank": row.get("rank"),
            "theme": theme,
            "reason": "당일 등락률 순위 기준",
            "timestamp": ranked_at,
        })

    stocks.sort(
        key=lambda stock: stock["pct"],
        reverse=(mode == "up")
    )

    return stocks[:5], ranked_at


def fetch_news(name, today):
    """네이버 뉴스 API를 이용한 당일 관련 기사 조회."""

    if not (NAVER_ID and NAVER_SECRET):
        return []

    try:
        response = requests.get(
            "https://openapi.naver.com/v1/search/news.json",
            params={
                "query": f"{name} 특징주",
                "display": 10,
                "sort": "date",
            },
            headers={
                "X-Naver-Client-Id": NAVER_ID,
                "X-Naver-Client-Secret": NAVER_SECRET,
            },
            timeout=5,
        )

        if response.status_code != 200:
            return []

        found = []

        for item in response.json().get("items", []):
            title = re.sub(
                r"<[^>]+>",
                "",
                item.get("title", "")
            )

            title = html.unescape(title)

            try:
                published = datetime.datetime.strptime(
                    item["pubDate"],
                    "%a, %d %b %Y %H:%M:%S %z"
                ).astimezone(KST)

            except Exception:
                continue

            if published.date() == today and name in title:
                found.append({
                    "title": title,
                    "time": published.strftime("%H:%M"),
                    "link": item.get("originallink") or item.get("link") or "",
                })

        return found[:3]

    except Exception:
        return []


@st.cache_data(ttl=600, show_spinner=False)
def cached_news(name, day_text):
    """실시간 갱신 때마다 뉴스 API를 두드리지 않도록 종목별 10분 캐시."""

    return fetch_news(name, datetime.date.fromisoformat(day_text))


def toss_stock_sources(name, symbol):
    """토스 대시보드 뉴스에서 이 종목과 연결된 기사(제목·링크·언론사)를 찾습니다."""

    key = _norm_name(name)
    found = []
    seen = set()

    for news_type in ("SOARING_STOCK", "ALL_HIGHLIGHT", "HOT"):
        try:
            items = fetch_toss_dashboard_news(news_type)
        except Exception:
            continue

        for item in items:
            related = set()

            for entry in item.get("related_stocks") or []:
                if isinstance(entry, dict):
                    for field in ("name", "stockName", "symbol",
                                  "productCode", "code", "stockCode"):
                        value = entry.get(field)

                        if value:
                            related.add(_norm_name(value))

                elif entry:
                    related.add(_norm_name(entry))

            title = item.get("title", "")

            matched = (
                key in related
                or any(symbol and symbol in value for value in related)
                or key in _norm_name(title)
            )

            if matched and title not in seen:
                seen.add(title)

                news_id = item.get("news_id", "")
                detail = toss_news_detail(news_id)
                web_link = toss_news_web_link(news_id, symbol) if news_id else ""

                found.append({
                    "title": title,
                    "url": web_link or detail.get("link") or item.get("url") or (
                        "https://search.naver.com/search.naver?where=news&query="
                        + quote(title)
                    ),
                    "original": detail.get("link", ""),
                    "direct": bool(web_link or detail.get("link") or item.get("url")),
                    "press": detail.get("press") or item.get("source") or "토스증권",
                    "time": detail.get("time") or item.get("published", ""),
                })

    return found

_COMPANY_NEWS_FAIL_AT = {}  # 조회에 실패한 종목은 2분간 재시도하지 않음


def _toss_session_headers():
    cookie = secret("TOSS_NEWS_COOKIE").strip()
    xsrf_token = secret("TOSS_NEWS_XSRF_TOKEN").strip()
    app_version = secret("TOSS_NEWS_APP_VERSION").strip()
    browser_tab_id = secret("TOSS_NEWS_BROWSER_TAB_ID").strip()

    if not (cookie and xsrf_token and app_version):
        raise TossError("토스 뉴스 인증 정보가 없습니다.")

    headers = {
        "User-Agent": TOSS_WEB_HEADERS["User-Agent"],
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://www.tossinvest.com",
        "Referer": "https://www.tossinvest.com/",
        "app-version": app_version,
        "x-xsrf-token": xsrf_token,
        "Cookie": cookie,
    }

    if browser_tab_id:
        headers["browser-tab-id"] = browser_tab_id

    return headers


def _news_rows(payload):
    """응답이 어떻게 감싸져 있어도 기사 목록 배열을 찾아 돌려줍니다."""

    if isinstance(payload, dict) and isinstance(payload.get("result"), (dict, list)):
        payload = payload["result"]

    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]

    if isinstance(payload, dict):
        for key in ("news", "items", "list", "contents", "results",
                    "body", "articles", "data", "content"):
            value = payload.get(key)

            if isinstance(value, list):
                rows = [row for row in value if isinstance(row, dict)]

                if rows:
                    return rows

            elif isinstance(value, dict):
                rows = _news_rows(value)

                if rows:
                    return rows

    return []


@st.cache_data(ttl=600, show_spinner=False)
def fetch_company_news(company_code, day_text):
    """토스 종목 뉴스(관련도순 20건) 중 오늘 기사만 최신순으로 3건. (10분 캐시)
    실패하면 예외(캐시되지 않음)."""

    response = requests.get(
        f"{TOSS_WEB_BASE}/api/v2/news/companies/{quote(company_code, safe='')}",
        params={"size": 20, "orderBy": "relevant"},
        headers=_toss_session_headers(),
        timeout=(5, 10),
    )

    if not response.ok:
        raise TossError(f"토스 종목 뉴스 HTTP {response.status_code}")

    payload = response.json()
    rows = _news_rows(payload)

    if not rows:
        keys = ", ".join(map(str, list(payload.keys())[:10])) if isinstance(payload, dict) else type(payload).__name__
        raise TossError(f"종목 뉴스 목록을 찾지 못했습니다. 응답 키: {keys}")

    items = []

    for row in rows:
        news_id = str(row.get("id") or row.get("newsId") or "").strip()
        title = re.sub(r"\s+", " ", str(row.get("title") or "")).strip()
        created = str(row.get("createdAt") or row.get("publishedAt") or "")

        if not news_id or not title or created[:10] != day_text:
            continue

        publisher = row.get("publisher")
        source = row.get("source")

        press = (
            (publisher.get("name") if isinstance(publisher, dict) else "")
            or (source.get("name") if isinstance(source, dict) else source if isinstance(source, str) else "")
            or ""
        )

        items.append({
            "id": news_id,
            "title": title,
            "press": str(press).strip(),
            "created": created,
        })

    # API가 준 관련도순을 그대로 유지하고, 오늘 기사 중 앞에서 3건만 사용
    return items[:3]


def toss_company_sources(symbol, day):
    """종목 뉴스 → 출처 목록(토스 화면 링크 + 원문 링크)."""

    code = re.sub(r"^[Aa]", "", str(symbol or "").strip())

    if not re.fullmatch(r"\d{6}", code):
        return []

    if _COMPANY_NEWS_FAIL_AT.get(code, 0) > time.time() - 120:
        return []

    try:
        items = fetch_company_news(code, day.isoformat())

    except Exception as error:
        _COMPANY_NEWS_FAIL_AT[code] = time.time()
        st.session_state["company_news_error"] = f"{code}: {str(error)[:200]}"
        return []

    sources = []

    for item in items:
        detail = toss_news_detail(item["id"])

        sources.append({
            "title": item["title"],
            "url": toss_news_web_link(item["id"], code),
            "original": detail.get("link", ""),
            "direct": True,
            "press": item["press"] or detail.get("press") or "토스증권",
            "time": item["created"][11:16],
        })

    return sources

def clean_headline(title, name):
    """기사 제목에서 [특징주] 같은 머리표와 종목명을 걷어 냅니다."""

    title = re.sub(r"^\s*(\[[^\]]{1,10}\]\s*)+", "", str(title))
    title = title.replace(name, "").strip(" ,·…-:")

    return re.sub(r"\s+", " ", title)[:40]


@st.cache_data(ttl=3600, show_spinner=False)
def short_reason(name, direction, titles):
    """기사 제목들로 '왜 올랐는지/내렸는지'를 한 구절로 요약합니다. (1시간 캐시)
    ANTHROPIC_API_KEY가 없거나 실패하면 첫 기사 제목을 짧게 다듬어 씁니다."""

    fallback = clean_headline(titles[0], name) or "-"

    if not secret("ANTHROPIC_API_KEY"):
        return fallback

    try:
        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": secret("ANTHROPIC_API_KEY"),
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": secret("ANTHROPIC_MODEL", "claude-haiku-5-5"),
                "max_tokens": 80,
                "messages": [{
                    "role": "user",
                    "content": (
                        f"종목 '{name}'의 오늘 기사 제목들이다.\n"
                        + "\n".join(f"- {t}" for t in titles)
                        + f"\n\n이 종목이 오늘 {direction}한 이유를 제목에 근거해 "
                        "25자 이내의 한 구절로 쓴다.\n"
                        "규칙: 제목에 없는 사실·원인을 만들지 않는다. "
                        "이유를 알 수 없으면 '-' 한 글자만 출력한다. "
                        "매수·매도 권유 표현 금지. 명사형으로 끝낸다"
                        "(예: 신규 수주 기대, 실적 부진 우려). "
                        "따옴표·설명 없이 구절만 출력한다."
                    ),
                }],
            },
            timeout=15,
        )

        if response.status_code != 200:
            return fallback

        parts = response.json().get("content", [])
        text = "".join(
            p.get("text", "") for p in parts if p.get("type") == "text"
        ).strip(" \"'“”‘’\n")

        return text[:40] if text else fallback

    except Exception:
        return fallback


def enrich_stock(stock, day):
    """토스 종목 뉴스(관련도순, 오늘 최신) → 토스 하이라이트 → 네이버 순으로 이유를 채웁니다."""

    stock["sources"] = []

    sources = toss_company_sources(stock["symbol"], day)
    seen = {source["title"] for source in sources}

    # 종목 뉴스가 3건 미만이면 대시보드 뉴스·네이버 뉴스로 보충
    if len(sources) < 3:
        for source in toss_stock_sources(stock["name"], stock["symbol"]):
            if source["title"] not in seen:
                seen.add(source["title"])
                sources.append(source)

    if len(sources) < 3:
        for headline in cached_news(stock["name"], day.isoformat()):
            if headline["title"] in seen:
                continue

            seen.add(headline["title"])
            sources.append({
                "title": headline["title"],
                "url": headline.get("link", ""),
                "press": "네이버 뉴스",
                "time": headline.get("time", ""),
            })

    sources = sources[:5]

    if not sources:
        stock["reason"] = "-"
        return

    titles = tuple(source["title"] for source in sources)

    direction = "상승" if stock["pct"] >= 0 else "하락"

    stock["sources"] = sources
    stock["reason"] = short_reason(stock["name"], direction, titles)
    stock["theme"] = classify_theme(stock["name"], titles)


def decode_naver(content):
    """네이버 응답 본문 디코딩. 새 증권 페이지는 UTF-8, 예전 페이지는 CP949입니다."""

    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return content.decode("cp949", errors="ignore")


def parse_naver_market_sum(page_html, market):
    """
    네이버 금융 시가총액 페이지(HTML) 한 장을 종목 목록으로 변환.
    열 위치는 표 머리글(현재가·전일비·등락률·시가총액)로 찾으므로 열 순서가 바뀌어도 동작합니다.

    전일비(금액)를 읽어 전일 기준가(base)를 함께 계산합니다.
    네이버는 상승/하락을 글자가 아닌 이미지로 표시하므로, 부호는 표의 등락률과
    일치하는 쪽(현재가 - 전일비 / 현재가 + 전일비)으로 결정합니다.
    어느 쪽도 등락률과 맞지 않으면 기준가는 버립니다(None).
    """

    body = None

    for found in re.finditer(r"<table[^>]*>(.*?)</table>", page_html, re.S):
        if "시가총액" in found.group(1) and "현재가" in found.group(1):
            body = found.group(1)
            break

    if body is None:
        title = re.search(r"<title[^>]*>(.*?)</title>", page_html, re.S)
        title_text = re.sub(r"\s+", " ", title.group(1)).strip() if title else "없음"
        snippet = re.sub(
            r"\s+", " ", re.sub(r"<[^>]+>", " ", page_html)
        ).strip()[:120]

        raise ValueError(
            f"시가총액 표를 찾지 못했습니다. (응답 {len(page_html)}자, "
            f"제목: {title_text[:60]}, 내용: {snippet})"
        )

    def clean(text):
        text = html.unescape(re.sub(r"<[^>]+>", "", text))
        return re.sub(r"\s+", " ", text).strip()

    headers = [
        clean(header)
        for header in re.findall(r"<th[^>]*>(.*?)</th>", body, re.S)
    ]

    try:
        i_price = headers.index("현재가")
        i_pct = headers.index("등락률")
        i_cap = headers.index("시가총액")
    except ValueError as error:
        raise ValueError(f"표 머리글 형식이 달라졌습니다: {headers}") from error

    # 전일비 열은 없어도 동작합니다(그 경우 기준가는 등락률로 역산).
    try:
        i_diff = headers.index("전일비")
    except ValueError:
        i_diff = None

    needed = max(i_price, i_pct, i_cap, i_diff if i_diff is not None else 0)

    rows = []

    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S):
        link = re.search(
            r'code=(\d{6})"[^>]*>\s*([^<]+?)\s*</a>',
            tr
        )

        if not link:
            continue

        cells = [
            clean(cell)
            for cell in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        ]

        if len(cells) <= needed:
            continue

        price = num(cells[i_price])
        pct = num(cells[i_pct].replace("%", ""))
        cap = num(cells[i_cap])

        if price is None or pct is None or cap is None:
            continue

        # 전일 기준가: 전일비(금액)만 읽고, 부호는 등락률과 맞는 쪽을 골라 결정
        base = None

        if i_diff is not None:
            magnitude = num(re.sub(r"[^\d.,]", "", cells[i_diff]))

            if magnitude is not None:
                for candidate in (price - magnitude, price + magnitude):
                    if (
                        candidate > 0
                        and abs((price / candidate - 1) * 100 - pct) <= 0.05
                    ):
                        base = candidate
                        break

        rows.append({
            "symbol": link.group(1),
            "name": html.unescape(link.group(2)).strip(),
            "price": price,
            "pct": pct,
            "cap": cap,
            "base": base,
            "market": market,
        })

    return rows


@st.cache_data(ttl=120, show_spinner=False)
def fetch_cap_rows_naver(phase):
    """[1순위] 코스피 상위 150개 + 코스닥 상위 100개를 네이버 금융 시가총액 기준으로 수집 (10분 캐시).
    시총 '순위'와 현재가·전일비를 얻는 용도입니다. 시총 표(HTML)를 못 읽으면 네이버 모바일 API로 다시 시도합니다.
    phase('open'/'closed')는 장 시작·마감 시점에 캐시가 바로 새로 만들어지도록 키로만 씁니다."""

    try:
        return _fetch_cap_rows_naver_html()

    except Exception as html_error:
        try:
            return _fetch_cap_rows_naver_mobile()

        except Exception as mobile_error:
            raise RuntimeError(
                f"{html_error} / 모바일 API: {mobile_error}"
            ) from mobile_error


def _fetch_cap_rows_naver_mobile():
    """네이버 모바일 증권 API(JSON, 비공식)로 시총 순 종목 목록을 만듭니다."""

    rows = {}

    for market, pages in (("KOSPI", 3), ("KOSDAQ", 2)):
        for page in range(1, pages + 1):
            response = requests.get(
                f"https://m.stock.naver.com/api/stocks/marketValue/{market}",
                params={"page": page, "pageSize": 50},
                headers={
                    "User-Agent": NAVER_WEB_HEADERS["User-Agent"],
                    "Referer": "https://m.stock.naver.com/",
                },
                timeout=8,
            )

            if response.status_code != 200:
                raise RuntimeError(f"HTTP {response.status_code}")

            items = (response.json() or {}).get("stocks") or []

            if len(items) < 10:
                raise RuntimeError("종목을 충분히 읽지 못했습니다.")

            fetched_at = time.time()

            for item in items:
                symbol = str(item.get("itemCode") or "")
                name = str(item.get("stockName") or "").strip()
                price = num(item.get("closePrice"))
                pct = num(item.get("fluctuationsRatio"))
                cap = num(item.get("marketValue"))

                if not (re.fullmatch(r"\d{6}", symbol) and name) or None in (price, pct, cap):
                    continue

                base = None
                magnitude = num(item.get("compareToPreviousClosePrice"))

                if magnitude is not None:
                    magnitude = abs(magnitude)

                    for candidate in (price - magnitude, price + magnitude):
                        if candidate > 0 and abs((price / candidate - 1) * 100 - pct) <= 0.05:
                            base = candidate
                            break

                rows[symbol] = {
                    "symbol": symbol,
                    "name": name,
                    "price": price,
                    "pct": pct,
                    "cap": cap,
                    "base": base,
                    "market": market,
                    "_at": fetched_at,
                }

    if len(rows) < 50:
        raise RuntimeError("종목 수가 부족합니다.")

    return list(rows.values())


def _fetch_cap_rows_naver_html():
    rows = {}

    for sosok, market, pages in ((0, "KOSPI", 3), (1, "KOSDAQ", 2)):
        for page in range(1, pages + 1):
            response = requests.get(
                "https://finance.naver.com/sise/sise_market_sum.naver",
                params={"sosok": sosok, "page": page},
                headers=NAVER_WEB_HEADERS,
                timeout=8,
            )

            if response.status_code != 200:
                raise RuntimeError(
                    f"네이버 금융 HTTP {response.status_code}"
                )

            page_html = decode_naver(response.content)

            parsed = parse_naver_market_sum(page_html, market)

            if len(parsed) < 10:
                raise RuntimeError(
                    "네이버 금융 시가총액 표에서 종목을 충분히 읽지 못했습니다."
                )

            fetched_at = time.time()

            for row in parsed:
                row["_at"] = fetched_at
                rows[row["symbol"]] = row

    return list(rows.values())


def parse_naver_daily_close(page_html, before_text):
    """네이버 금융 일별 시세(sise_day) HTML에서 before_text(YYYY-MM-DD) 이전
    가장 최근 거래일의 종가를 돌려줍니다. 못 찾으면 None."""

    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page_html, re.S):
        found = re.search(r"(\d{4})\.(\d{2})\.(\d{2})", tr)

        if not found:
            continue

        day_iso = f"{found.group(1)}-{found.group(2)}-{found.group(3)}"

        # 오늘(장중이면 진행 중인 값) 이후는 건너뛰고, 직전 거래일 행을 찾습니다.
        if day_iso >= before_text:
            continue

        # 열 순서: 날짜, 종가, 전일비, 시가, 고가, 저가, 거래량 → 첫 숫자가 종가
        values = re.findall(
            r'class="tah p11[^"]*"[^>]*>\s*([\d,]+)\s*<',
            tr
        )

        if values:
            return num(values[0])

    return None


@st.cache_data(ttl=6 * 60 * 60, show_spinner=False)
def fetch_krx_prev_close(symbol, day_text):
    """종목 1개의 전일 KRX 정규장 종가(15:30). 6시간 캐시.
    실패하면 예외를 던집니다(예외는 캐시되지 않아 다음에 다시 시도합니다)."""

    response = requests.get(
        "https://finance.naver.com/item/sise_day.naver",
        params={"code": symbol, "page": 1},
        headers=NAVER_WEB_HEADERS,
        timeout=8,
    )

    if response.status_code != 200:
        raise RuntimeError(f"네이버 일별 시세 HTTP {response.status_code}")

    page_html = decode_naver(response.content)

    close = parse_naver_daily_close(page_html, day_text)

    if not close:
        raise RuntimeError(f"{symbol} 전일 종가를 찾지 못했습니다.")

    return close


def fetch_krx_prev_closes(symbols, day_text):
    """여러 종목의 전일 KRX 종가를 모읍니다. 실패한 종목은 결과에서 빠집니다."""

    def one(symbol):
        try:
            return symbol, fetch_krx_prev_close(symbol, day_text)
        except Exception:
            return symbol, None

    with ThreadPoolExecutor(max_workers=6) as pool:
        return {
            symbol: close
            for symbol, close in pool.map(one, symbols)
            if close
        }


@st.cache_data(ttl=12 * 60 * 60, show_spinner=False)
def fetch_share_universe():
    """KOSPI·KOSDAQ 보통주의 이름·발행주식수 (하루 2회 정도만 갱신)."""

    universe = {}

    for market in ("KOSPI", "KOSDAQ"):
        listed = api_get(
            "/api/v1/stocks/all",
            {
                "market": market,
                "status": "ACTIVE",
                "securityType": "STOCK",
                "commonShare": "true",
            },
        )

        symbols = [
            row["symbol"]
            for row in listed
            if isinstance(row, dict) and row.get("symbol")
        ]

        for start in range(0, len(symbols), 200):
            batch = symbols[start:start + 200]

            infos = api_get(
                "/api/v1/stocks",
                {"symbols": ",".join(batch)}
            )

            for info in infos:
                shares = num(info.get("sharesOutstanding"))

                if not shares:
                    continue

                universe[info["symbol"]] = {
                    "name": info.get("name", ""),
                    "shares": shares,
                    "market": market,
                }

    return universe


@st.cache_data(ttl=6 * 60 * 60, show_spinner=False)
def fetch_cap_candidates(day_text):
    """토스 API로 전체 종목 시총(현재가 × 발행주식수)을 계산해 상위 300개 후보를 고릅니다 (6시간 캐시)."""

    universe = fetch_share_universe()
    symbols = list(universe)

    caps = []

    for start in range(0, len(symbols), 200):
        batch = symbols[start:start + 200]

        prices = api_get(
            "/api/v1/prices",
            {"symbols": ",".join(batch)}
        )

        for item in prices:
            price = num(item.get("lastPrice"))
            info = universe.get(item.get("symbol"))

            if price and info and not EXCLUDE.search(info["name"]):
                caps.append((price * info["shares"], item["symbol"]))

    caps.sort(reverse=True)

    return [symbol for _, symbol in caps[:300]]


@st.cache_data(ttl=60, show_spinner=False)
def fetch_cap_rows_toss():
    """[2순위] 토스 API만으로 시총 상위 종목 목록 (평소에는 후보 300개 시세만 조회).
    기준가는 refresh_with_toss에서 토스 상·하한가로 채웁니다."""

    universe = fetch_share_universe()

    candidates = fetch_cap_candidates(
        datetime.datetime.now(KST).date().isoformat()
    )

    last = fetch_toss_prices(tuple(candidates))

    rows = []

    for symbol in candidates:
        price = last.get(symbol)
        info = universe.get(symbol)

        if price and info:
            rows.append({
                "symbol": symbol,
                "name": info["name"],
                "market": info["market"],
                "price": price,
                "pct": 0.0,
                "cap": price * info["shares"],
                "base": None,
            })

    return rows


def fetch_cap_rows():
    """네이버 우선, 실패하면 토스 계산 방식으로 전환. (rows, 출처)를 돌려줍니다."""

    phase = "open" if krx_regular_open() else "closed"

    try:
        rows = fetch_cap_rows_naver(phase)
        return rows, "naver"

    except Exception as naver_error:
        if public_mode():
            raise RuntimeError(f"네이버 금융 시총 조회 실패: {naver_error}")

        try:
            rows = fetch_cap_rows_toss()
            return rows, "toss"

        except Exception as toss_error:
            raise RuntimeError(
                f"네이버 실패({naver_error}) / 토스 실패({toss_error})"
            )


@st.cache_data(ttl=6 * 60 * 60, show_spinner=False)
def fetch_prev_closes(symbols, day_text):
    """[마지막 수단] 토스 일봉의 종목별 전일 종가 (하루 단위로 캐시).
    KRX 기준가를 얻지 못한 종목에만 씁니다. 일봉에는 대체거래소(NXT) 체결이 섞여
    있을 수 있어 KRX 등락률과 다를 수 있습니다."""

    def one(symbol):
        try:
            result = api_get(
                "/api/v1/candles",
                {
                    "symbol": symbol,
                    "interval": "1d",
                    "count": 3,
                    "adjusted": "false",
                }
            )

            for candle in result.get("candles", []):
                day = str(candle.get("timestamp", ""))[:10]

                if day and day < day_text:
                    return symbol, num(candle.get("closePrice"))

        except Exception:
            pass

        return symbol, None

    with ThreadPoolExecutor(max_workers=4) as pool:
        return {
            symbol: prev
            for symbol, prev in pool.map(one, symbols)
            if prev
        }


@st.cache_data(ttl=30, show_spinner=False)
def fetch_toss_prices(symbols):
    """토스 현재가 일괄 조회 (30초 캐시)."""

    last = {}

    for start in range(0, len(symbols), 200):
        batch = symbols[start:start + 200]

        prices = api_get(
            "/api/v1/prices",
            {"symbols": ",".join(batch)}
        )

        for item in prices:
            if isinstance(item, dict):
                price = num(item.get("lastPrice"))

                if price:
                    last[item.get("symbol")] = price

    return last


_LIMIT_FAIL_AT = {}  # 상·하한가 조회에 실패한 종목은 60초 동안 재시도하지 않음


def kr_tick(price):
    """KRX 주식(ETF 제외) 호가 단위."""

    for bound, tick in (
        (2000, 1), (5000, 5), (20000, 10),
        (50000, 50), (200000, 100), (500000, 500),
    ):
        if price < bound:
            return tick

    return 1000


def limit_prices(base, mode="base"):
    """전일 기준가 → (상한가, 하한가).
    상한가 = 기준가 × 130% 를 호가 단위 미만 절사,
    하한가 = 기준가 × 70% 를 호가 단위 미만 절상.
    mode='base' : 기준가 가격대의 호가 단위로 맞춤 (HMM·에이피알처럼 가격대가 갈리는 종목에서 맞는 방식)
    mode='own'  : 계산된 상·하한가 각자의 가격대 호가 단위로 맞춤"""

    base = int(round(base))

    if mode == "base":
        up_tick = low_tick = kr_tick(base)
    else:
        up_tick = kr_tick(base * 13 / 10)
        low_tick = kr_tick(base * 7 / 10)

    upper = (base * 13 // (10 * up_tick)) * up_tick
    lower = -(-(base * 7) // (10 * low_tick)) * low_tick

    return upper, lower


def derive_base_from_limits(upper, lower, hint=None):
    """당일 상·하한가에 정확히 들어맞는 전일 기준가(호가 단위 위의 값)를 찾습니다.
    두 가지 반올림 규칙을 모두 시도하고, 그래도 없으면 상·하한가 범위의 중간값을 가장 가까운 호가에 맞춰 씁니다.
    반환: (기준가, 후보 수). 후보 수가 2 이상이면 ±1호가 오차 가능.
    hint(네이버 기준가 등)가 있으면 그에 가까운 후보를 고릅니다."""

    upper = int(round(upper))
    lower = int(round(lower))

    center = upper / 1.3
    start = int(center * 0.97)
    price = max(1, start - start % kr_tick(start))
    end = int(center * 1.03) + 1

    found = set()

    while price <= end:
        for mode in ("base", "own"):
            if limit_prices(price, mode) == (upper, lower):
                found.add(price)

        price += kr_tick(price)

    found = sorted(found)

    if found:
        if hint:
            return min(found, key=lambda value: abs(value - hint)), len(found)

        return found[len(found) // 2], len(found)

    # 정확히 맞는 값이 없을 때: 상한가·하한가가 각각 가리키는 범위의 중간값
    estimate = (upper / 1.3 + lower / 0.7) / 2

    if hint and abs(hint - estimate) <= estimate * 0.01:
        estimate = hint

    tick = kr_tick(estimate)
    snapped = int(round(estimate / tick) * tick)

    if snapped <= 0:
        return None, 0

    return snapped, 2


@st.cache_data(ttl=6 * 60 * 60, show_spinner=False)
def fetch_toss_limit(symbol, day_text):
    """토스 당일 상·하한가 (종목별 하루 캐시). 실패하면 예외(캐시되지 않음)."""

    result = api_get("/api/v1/price-limits", {"symbol": symbol})

    upper = num(result.get("upperLimitPrice")) if isinstance(result, dict) else None
    lower = num(result.get("lowerLimitPrice")) if isinstance(result, dict) else None

    if not upper or not lower:
        raise RuntimeError(f"{symbol} 상·하한가 없음")

    return upper, lower


def fetch_toss_limit_bases(symbols, hints, day_text):
    """상·하한가에서 KRX 전일 기준가를 역산합니다.
    반환: ({종목: (기준가, 후보 수)}, {종목: (상한가, 하한가)})"""

    def one(symbol):
        if _LIMIT_FAIL_AT.get(symbol, 0) > time.time() - 60:
            return symbol, None

        for attempt in range(3):
            try:
                return symbol, fetch_toss_limit(symbol, day_text)

            except Exception as error:
                if "429" in str(error):
                    time.sleep(1.0 + attempt)  # 요청 한도: 잠깐 쉬고 재시도
                    continue

                break

        _LIMIT_FAIL_AT[symbol] = time.time()

        return symbol, None

    with ThreadPoolExecutor(max_workers=3) as pool:
        limits = {
            symbol: value
            for symbol, value in pool.map(one, symbols)
            if value
        }

    bases = {}

    for symbol, (upper, lower) in limits.items():
        base, count = derive_base_from_limits(upper, lower, hints.get(symbol))

        if base:
            bases[symbol] = (base, count)

    return bases, limits


def refresh_with_toss(stocks, source="naver"):
    """
    등락률 = (현재가 ÷ 전일 KRX 기준가 - 1) × 100

    기준가(base_price) 우선순위 — 모두 '전일 KRX 정규장 종가(15:30)' 기준입니다
      1) 토스 당일 상·하한가에서 역산 (거래소가 기준가 × 130%/70%로 정하는 값) → 'limit'
      2) 네이버 시총 표의 전일비로 구한 기준가                               → 'krx'
      3) 전일 KRX 정규장 종가 (네이버 일별 시세)                              → 'krx_close'
      4) 네이버 현재가·등락률로 역산한 기준가 (반올림 오차 가능)              → 'krx_calc'
      5) 토스 일봉 전일 종가 (NXT 체결이 섞일 수 있음)                        → 'toss'

    현재가
      - KRX 정규장 중: 토스 현재가(REST)
      - 정규장 밖: 네이버(KRX) 현재가 그대로 (대체거래소 체결이 섞이지 않도록)
    """

    if not stocks:
        return stocks

    today_text = datetime.datetime.now(KST).date().isoformat()

    # 순서만 바뀌어도 캐시가 깨지지 않게 정렬해서 키로 씁니다
    symbols = tuple(sorted(stock["symbol"] for stock in stocks))

    # 진단용: 네이버가 알려준 기준가를 따로 보관
    for stock in stocks:
        stock["naver_base"] = stock.get("base_price")

        if not stock["naver_base"] and source == "naver" and stock["pct"] > -100 and stock["price"]:
            stock["naver_base_calc"] = stock["price"] / (1 + stock["pct"] / 100)

    # 1) 토스 상·하한가로 KRX 전일 기준가 역산
    hints = {
        stock["symbol"]: stock.get("naver_base") or stock.get("naver_base_calc")
        for stock in stocks
    }

    try:
        if public_mode():
            raise RuntimeError("공개 데이터 모드")

        limit_bases, limits = fetch_toss_limit_bases(symbols, hints, today_text)
    except Exception:
        limit_bases, limits = {}, {}

    for stock in stocks:
        if stock["symbol"] in limits:
            stock["limits"] = limits[stock["symbol"]]

        found = limit_bases.get(stock["symbol"])

        if found:
            stock["base_price"] = found[0]
            stock["base_ambiguous"] = found[1] > 1
            stock["base_source"] = "limit"

    # 2) 네이버 전일비 기준가가 있는 종목은 그대로 두고,
    # 3) 없는 종목만 일별 시세의 전일 종가를 조회합니다.
    missing = tuple(sorted(
        stock["symbol"] for stock in stocks if not stock.get("base_price")
    ))

    try:
        krx_close = fetch_krx_prev_closes(missing, today_text) if missing else {}
    except Exception:
        krx_close = {}

    for stock in stocks:
        if stock.get("base_source") == "limit":
            continue

        if stock.get("base_price"):
            stock["base_source"] = "krx"
            continue

        close = krx_close.get(stock["symbol"])

        if close:
            stock["base_price"] = close
            stock["base_source"] = "krx_close"
            continue

        # 4) 네이버 현재가·등락률로 역산
        if source == "naver" and stock["pct"] > -100 and stock["price"]:
            stock["base_price"] = stock["price"] / (1 + stock["pct"] / 100)
            stock["base_source"] = "krx_calc"

    # 5) 그래도 없는 종목만 토스 일봉 전일 종가
    need_prev = tuple(sorted(
        stock["symbol"] for stock in stocks if not stock.get("base_price")
    ))

    if need_prev:
        try:
            prev = fetch_prev_closes(need_prev, today_text)
        except Exception:
            prev = {}

        for stock in stocks:
            if not stock.get("base_price"):
                fallback = prev.get(stock["symbol"])

                if fallback:
                    stock["base_price"] = fallback

                stock["base_source"] = "toss"

    # 현재가: 정규장 중에는 토스 현재가, 장외에는 네이버(KRX) 현재가 유지
    # (네이버를 못 써서 토스 목록으로 대체된 경우에는 토스 현재가가 이미 들어 있습니다)
    last = {}

    if krx_regular_open():
        try:
            last = fetch_toss_prices(symbols)
        except Exception:
            last = {}

    for stock in stocks:
        price = last.get(stock["symbol"])

        if price:
            stock["price"] = price

        base = stock.get("base_price")

        if base and stock.get("price"):
            stock["pct"] = (stock["price"] / base - 1) * 100

    return stocks


def apply_realtime(stocks):
    """웹소켓 체결가가 정상 수신 중이고 KRX 정규장 시간이면 현재가·등락률을 실시간 값으로 덮어씁니다.
    (정규장 밖에는 대체거래소 체결이 섞일 수 있어 사용하지 않습니다.)"""

    if public_mode():
        return stocks  # 공개 데이터 모드: 웹소켓을 쓰지 않습니다.

    feed = get_feed()

    symbols = tuple(stock["symbol"] for stock in stocks)
    feed.set_symbols(symbols)

    if not krx_regular_open():
        return stocks  # KRX 값 유지

    status = feed.status()

    live_ok = (
        status["connected"]
        and status["age"] is not None
        and status["age"] < 30
    )

    if not live_ok:
        return stocks  # REST 값 유지

    prices = feed.get_prices(symbols)

    for stock in stocks:
        price = prices.get(stock["symbol"])
        base = stock.get("base_price")

        if price and base:
            stock["price"] = price
            stock["pct"] = (price / base - 1) * 100
            stock["live"] = True

    return stocks


def render_feed_status():
    """웹소켓 연결 상태 한 줄 표시."""

    if public_mode():
        st.caption("🔵 공개 데이터 모드 · 웹소켓·토스 Open API 미사용 (값마다 아래 'N분 전'으로 시점을 표시합니다)")
        return

    s = get_feed().status()

    if s["connected"] and s["age"] is not None and s["age"] < 30:
        st.caption(
            f"🟢 실시간 체결 수신 중 · 시세 수신 {s['priced']}/{s['wanted']}종목 "
            f"· 마지막 수신 {s['age']:.1f}초 전"
        )

    elif s["connected"]:
        st.caption(
            "🟠 웹소켓 연결됨 · 최근 30초간 체결 없음(장외·휴장이면 정상) → 토스 REST 시세로 표시"
        )

    else:
        st.caption(
            "🔴 웹소켓 끊김 → 토스 REST 시세(최대 30초 지연)로 표시 · "
            f"{s['error'] or '재연결 중'}"
        )

    if s["rejected"]:
        st.warning(f"구독 거부된 종목: {s['rejected'][:3]}")


def render_basis_status(snapshot):
    """등락률 기준가 사용 현황을 알려주고, 종목별 기준가를 직접 검증할 수 있게 합니다."""

    shown = snapshot.get("gainers", []) + snapshot.get("losers", [])

    if not shown:
        return

    weak = [
        stock["name"]
        for stock in shown
        if stock.get("base_source") not in ("limit", "krx", "krx_close")
    ]

    # 토스 상·하한가 기준가와 네이버 기준가가 다른 종목 (둘 중 하나가 KRX 기준이 아니라는 신호)
    # 장 시작 전(평일 09:00 이전)에는 네이버 표가 아직 '어제 기준(그제 종가 대비)'이라
    # 토스 오늘 기준가와 다른 것이 정상이므로 경고하지 않습니다.
    before_open = (
        datetime.datetime.now(KST).weekday() < 5
        and datetime.datetime.now(KST).time() < KRX_OPEN
    )

    mismatch = [] if before_open else [
        stock["name"]
        for stock in shown
        if stock.get("base_source") == "limit"
        and stock.get("naver_base")
        and abs(stock["base_price"] - stock["naver_base"]) > 1.5 * kr_tick(stock["base_price"])
    ]

    if not weak:
        st.caption(
            "✅ 등락률 기준: 전일 KRX 기준가 "
            "(정규장 중에는 토스 체결가 ÷ 전일 기준가, 장외에는 KRX 마감 값)"
        )

    else:
        st.caption(
            "⚠️ 일부 종목은 KRX 전일 기준가를 확인하지 못해 보조 기준가로 계산되었습니다. "
            f"KRX 등락률과 다를 수 있습니다: {', '.join(weak[:5])}"
        )

    if mismatch:
        st.warning(
            "토스 기준가(상·하한가 역산)와 네이버 기준가가 다른 종목이 있습니다: "
            f"{', '.join(mismatch[:5])} — 아래 '기준가 확인'에서 값을 비교해 주세요."
        )

    with st.expander("📋 등락률 기준가 확인 (종목별 전일 기준가)"):
        lines = [
            "| 종목 | 현재가 | 기준가(전일) | 등락률 | 기준가 출처 | 네이버 기준가 | 토스 상한가 / 하한가 |",
            "|---|---:|---:|---:|---|---:|---|",
        ]

        for stock in shown:
            base = stock.get("base_price")
            naver_base = stock.get("naver_base") or stock.get("naver_base_calc")
            limits = stock.get("limits")

            lines.append(
                f"| {cell_text(stock['name'])} "
                f"| {fmt(stock.get('price'), 0)}원 "
                f"| {fmt(base, 0) + '원' + (' (±1호가)' if stock.get('base_ambiguous') else '') if base else '확인 불가'} "
                f"| {pct_text_trunc(stock.get('pct'))} "
                f"| {BASE_SOURCE_LABELS.get(stock.get('base_source'), '확인 불가')} "
                f"| {fmt(naver_base, 0) + '원' if naver_base else '-'} "
                f"| {fmt(limits[0], 0) + ' / ' + fmt(limits[1], 0) if limits else '-'} |"
            )

        st.markdown("\n".join(lines))

        st.caption(
            "증권사 앱의 '전일 종가'와 기준가가 다르면 종목명과 값을 알려주세요. "
            "상한가 ≈ 기준가 × 1.3, 하한가 ≈ 기준가 × 0.7 입니다."
        )


def get_cap_rankings(mode="up"):
    """시가총액 상위 100위(우선주·스팩 등 제외)를 전일 KRX 기준가로 재계산한 뒤,
    등락률 순으로 급등/급락 TOP 5를 뽑습니다."""

    cap_rows, source = fetch_cap_rows()

    candidates = [
        row
        for row in cap_rows
        if not EXCLUDE.search(row["name"])
    ]

    candidates.sort(key=lambda row: row["cap"], reverse=True)

    universe = candidates[:CAP_RANK_LIMIT]

    if len(universe) < 50:
        raise RuntimeError("시가총액 상위 종목 수가 부족합니다.")

    ranked_at = datetime.datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")

    stocks = []

    for cap_rank, row in enumerate(universe, start=1):
        stocks.append({
            "name": row["name"],
            "symbol": row["symbol"],
            "price": row["price"],
            "pct": row["pct"],
            "base_price": row.get("base"),
            "base_source": None,
            "rank": cap_rank,
            "row_at": row.get("_at"),
            "market": row.get("market"),
            "theme": classify_theme(row["name"]),
            "reason": "시가총액 상위 100위 내 당일 등락률 기준 (전일 KRX 기준가 대비)",
            "timestamp": ranked_at,
        })

    # 1) 전일 KRX 기준가 확보 + 정규장 중 토스 현재가로 등락률 계산
    # 2) 웹소켓 체결가가 정상 수신 중이고 정규장이면 실시간 값으로 덮어쓰기
    stocks = refresh_with_toss(stocks, source)
    stocks = apply_realtime(stocks)

    if mode == "up":
        picked = [stock for stock in stocks if stock["pct"] > 0]
    else:
        picked = [stock for stock in stocks if stock["pct"] < 0]

    picked.sort(
        key=lambda stock: stock["pct"],
        reverse=(mode == "up")
    )

    return picked[:5], ranked_at


def cross_check_stocks(stocks, tolerance=0.5):
    """TOP5 종목의 등락률을 야후(XXXXXX.KS/.KQ)와 대조합니다. 정규장 중에는 야후가 지연될 수 있습니다."""

    for stock in stocks:
        suffix = ".KS" if stock.get("market") == "KOSPI" else ".KQ"
        other = yahoo_quote(f"{stock['symbol']}{suffix}")

        if other and other.get("pct") is not None and stock.get("pct") is not None:
            diff = abs(stock["pct"] - other["pct"])
            stock["check"] = {"ok": diff <= tolerance, "diff": diff, "other": other["pct"]}

        else:
            stock["check"] = None


def snapshot_meta(snapshot):
    """공개 데이터 모드 표시에 쓰는 시점·대조 정보를 스냅샷에 넣습니다."""

    shown = snapshot.get("gainers", []) + snapshot.get("losers", [])
    times = [s["row_at"] for s in shown if s.get("row_at")]

    snapshot["mode"] = "public" if public_mode() else "openapi"
    snapshot["cap_at"] = min(times) if times else None

    if public_mode() and shown:
        cross_check_stocks(shown)


def refresh_live(snapshot):
    """시총 100위 모드에서 TOP5를 실시간 체결가로 다시 계산해 snapshot에 반영."""

    gainers, up_at = get_cap_rankings("up")
    losers, down_at = get_cap_rankings("down")

    today = datetime.datetime.now(KST).date()

    for stock in gainers + losers:
        enrich_stock(stock, today)

    snapshot["gainers"] = gainers
    snapshot["losers"] = losers
    snapshot["ranking_at"] = up_at or down_at
    snapshot["fetched_at"] = datetime.datetime.now(KST).strftime("%H:%M:%S")
    snapshot_meta(snapshot)


def fetch_snapshot(duration, universe="all"):
    """지수와 급등·급락 종목 데이터를 한 번에 조회."""

    now = datetime.datetime.now(KST)

    indices = get_indices()

    global_markets = get_global_markets()

    actual_universe = universe
    note = None

    if public_mode() and universe == "all":
        universe = "cap100"
        actual_universe = "cap100"
        note = (
            "공개 데이터 모드에서는 '국내 전체 종목' 대신 '시총 100위 이내' 기준으로 표시합니다."
        )

    gainers, losers, up_at, down_at = [], [], None, None

    if universe == "cap100":
        try:
            gainers, up_at = get_cap_rankings("up")
            losers, down_at = get_cap_rankings("down")

            if duration != "1d":
                note = (
                    "시총 100위 이내 모드는 당일(전일 대비) 등락률 기준으로만 "
                    "조회됩니다. 선택한 기간은 적용되지 않았습니다."
                )

        except Exception as error:
            if public_mode():
                raise RuntimeError(f"시총 100위 조회 실패 (공개 데이터 모드): {error}")

            actual_universe = "all"
            note = (
                "시총 100위 목록을 가져오지 못해 국내 전체 종목 기준으로 "
                f"표시합니다. 이 모드의 등락률은 토스 기준이라 KRX와 다를 수 있습니다. ({error})"
            )

    if actual_universe == "all":
        gainers, up_at = get_rankings(
            "up",
            duration
        )

        losers, down_at = get_rankings(
            "down",
            duration
        )

    for stock in gainers + losers:
        enrich_stock(stock, now.date())

    result = {
        "date": (
            f"{now.year}년 "
            f"{now.month:02d}월 "
            f"{now.day:02d}일 "
            f"({WEEKDAYS[now.weekday()]})"
        ),
        "fetched_at": now.strftime("%H:%M:%S"),
        "ranking_at": up_at or down_at,
        "duration": duration,
        "universe": actual_universe,
        "note": note,
        "indices": indices,
        "global": global_markets,
        "gainers": gainers,
        "losers": losers,
    }

    snapshot_meta(result)

    return result


ISSUE_STOPWORDS = set(
    "코스피 코스닥 증시 마감 오늘 전망 상승 하락 시장 개장 장중 지수 주가 투자 경제 한국 미국 "
    "국내 올해 이번 관련 발표 대한 위한 통해 강세 약세 출발 전일 대비 억원 조원 속보 종합 "
    "기자 뉴스 외국인 기관 개인 순매수 순매도 매수 매도 거래 거래일 종목 주식 시황 하루 이날 "
    "현재 오후 오전 정부 기업 업계 가운데 이어 다시 가장 최대 최고 최저 예상 확대 감소 증가 기록".split()
)

DEFAULT_ISSUE_TITLES = {
    "당일 상승률 상위 종목 흐름",
    "당일 하락률 상위 종목 흐름",
    "시장 변동성 확인",
}

ARTICLE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9",
}

RELATED_NAMES = sorted(
    {
        name
        for names in STOCK_THEMES.values()
        for name in _split_words(names)
        if len(name) >= 3 or name == "기아"
    },
    key=len,
    reverse=True,
)

RELATED_REGEX = _keyword_regex(RELATED_NAMES)


def clean_news_text(text):
    text = html.unescape(re.sub(r"<[^>]+>", "", str(text)))
    return re.sub(r"\s+", " ", text).strip()


def clean_title(title):
    title = re.sub(r"^\s*(\[[^\]]{1,10}\]\s*)+", "", title)
    return clean_news_text(title)[:70].rstrip()


def _meta_content(page, prop):
    for pattern in (
        rf'<meta[^>]+(?:property|name)=["\']{prop}["\'][^>]+content=["\']([^"\']*)',
        rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]+(?:property|name)=["\']{prop}["\']',
    ):
        found = re.search(pattern, page, re.I)

        if found:
            return html.unescape(found.group(1)).strip()

    return ""


def _html_to_lines(fragment, min_len):
    fragment = re.sub(r"<br\s*/?>|</p>|</div>|</li>|</h\d>", "\n", fragment, flags=re.I)
    fragment = html.unescape(re.sub(r"<[^>]+>", " ", fragment))

    lines = []

    for line in fragment.splitlines():
        line = re.sub(r"\s+", " ", line).strip()

        if len(line) >= min_len:
            lines.append(line)

    return lines


def parse_article_html(page):
    """기사 페이지 HTML에서 (제목, 본문)을 뽑습니다. 외부 라이브러리 없이 정규식으로 처리."""

    title = _meta_content(page, "og:title")

    if not title:
        found = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
        title = clean_news_text(found.group(1)) if found else ""

    page = re.sub(r"<!--.*?-->", " ", page, flags=re.S)

    page = re.sub(
        r"<(script|style|noscript|iframe|header|footer|nav|aside|form)\b.*?</\1>",
        " ",
        page,
        flags=re.S | re.I,
    )

    articles = re.findall(r"<article\b[^>]*>(.*?)</article>", page, re.S | re.I)

    lines = []

    if articles:
        lines = _html_to_lines(max(articles, key=len), 20)

    if sum(len(line) for line in lines) < 200:
        lines = _html_to_lines(page, 40)

    body = "\n".join(lines)

    return title, body[:6000]


def fetch_article(url):
    """기사 링크에서 제목과 본문을 가져옵니다."""

    response = requests.get(url, headers=ARTICLE_HEADERS, timeout=10)

    if response.status_code != 200:
        raise RuntimeError(f"HTTP {response.status_code}")

    encoding = None

    if "charset" in response.headers.get("content-type", "").lower():
        encoding = response.encoding

    if not encoding:
        head = response.content[:3000].decode("ascii", errors="ignore")
        found = re.search(r'charset=["\']?([\w-]+)', head, re.I)
        encoding = found.group(1) if found else (response.apparent_encoding or "utf-8")

    try:
        page = response.content.decode(encoding, errors="ignore")
    except LookupError:
        page = response.content.decode("utf-8", errors="ignore")

    title, body = parse_article_html(page)

    if len(body) < 100:
        raise RuntimeError(
            "본문을 읽지 못했습니다(로그인·구독 필요 또는 동적 페이지). "
            "기사 내용을 아래 칸에 직접 붙여넣어 주세요."
        )

    return title, body


def extractive_summary(text, max_sentences=3, max_chars=260):
    """AI 키가 없을 때: 핵심 단어가 많이 들어간 문장을 골라 원문 순서대로 잇습니다."""

    text = re.sub(r"\s+", " ", text)

    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+", text)
        if 20 <= len(s.strip()) <= 220
    ]

    if not sentences:
        return text[:max_chars]

    df = Counter()

    for sentence in sentences:
        df.update(issue_tokens(sentence))

    scored = []

    for index, sentence in enumerate(sentences):
        tokens = issue_tokens(sentence)

        if not tokens:
            continue

        score = sum(df[t] for t in tokens) / len(tokens) + (2 if index < 2 else 0)
        scored.append((score, index, sentence))

    picked = sorted(sorted(scored, reverse=True)[:max_sentences], key=lambda x: x[1])

    result = " ".join(sentence for _, _, sentence in picked)

    return result[:max_chars + 40]


def ai_summary(text):
    """ANTHROPIC_API_KEY가 있으면 Claude로 핵심 요약. 실패하면 예외."""

    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": secret("ANTHROPIC_API_KEY"),
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": secret("ANTHROPIC_MODEL", "claude-haiku-5-5"),
            "max_tokens": 500,
            "messages": [{
                "role": "user",
                "content": (
                    "다음 경제 기사에서 투자자가 알아야 할 핵심만 한국어로 2~3문장, "
                    "180자 안팎으로 정리해 주세요. 기사 문장을 그대로 옮기지 말고 "
                    "자신의 말로 요약하고, 제목·머리말·따옴표 없이 본문만 쓰세요.\n\n"
                    + text[:6000]
                ),
            }],
        },
        timeout=40,
    )

    if response.status_code != 200:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")

    parts = response.json().get("content", [])

    result = "".join(p.get("text", "") for p in parts if p.get("type") == "text").strip()

    if not result:
        raise RuntimeError("빈 응답")

    return result


def summarize_text(text):
    """(요약, 방식) 반환. AI 키가 있으면 AI, 없거나 실패하면 핵심 문장 추출."""

    if secret("ANTHROPIC_API_KEY"):
        try:
            return ai_summary(text), "AI 요약"

        except Exception as error:
            return extractive_summary(text), f"핵심 문장 추출 (AI 실패: {error})"

    return extractive_summary(text), "핵심 문장 추출"


def _fill_related(i, text):
    state = st.session_state

    if state.get(f"is{i}s", "").strip():
        return

    names = [
        name
        for name, _ in Counter(RELATED_REGEX.findall(text)).most_common(4)
    ]

    if names:
        state[f"is{i}s"] = ", ".join(names)


def load_article(i):
    """[기사 불러오기] 링크의 기사 본문을 기사 내용 칸에 넣습니다."""

    state = st.session_state
    url = state.get(f"is{i}link", "").strip()

    if not url:
        state[f"is{i}note"] = "기사 링크를 먼저 입력해 주세요."
        return

    if not url.lower().startswith("http"):
        url = "https://" + url
        state[f"is{i}link"] = url

    try:
        title, body = fetch_article(url)

    except Exception as error:
        state[f"is{i}note"] = f"기사 불러오기 실패: {error}"
        return

    state[f"is{i}src"] = body

    current = state.get(f"is{i}t", "").strip()

    if title and (not current or current in DEFAULT_ISSUE_TITLES):
        state[f"is{i}t"] = clean_title(title)

    _fill_related(i, f"{title} {body}")

    state[f"is{i}note"] = f"기사 {len(body):,}자를 불러왔습니다. [핵심 정리]를 눌러 보세요."


def summarize_issue(i):
    """[핵심 정리] 기사 내용 칸을 핵심만 남겨 '내용' 칸에 넣습니다."""

    state = st.session_state
    source = state.get(f"is{i}src", "").strip()

    # 기사 내용 칸에 링크만 붙여넣은 경우: 링크로 보고 먼저 불러옴
    if re.fullmatch(r"https?://\S+", source):
        state[f"is{i}link"] = source
        state[f"is{i}src"] = ""
        source = ""

    if not source:
        if state.get(f"is{i}link", "").strip():
            load_article(i)
            source = state.get(f"is{i}src", "").strip()

        if not source:
            state.setdefault(f"is{i}note", "")

            if not state[f"is{i}note"]:
                state[f"is{i}note"] = "링크를 넣거나 기사 내용을 붙여넣어 주세요."

            return

    summary, how = summarize_text(source)

    state[f"is{i}c"] = summary

    _fill_related(i, source)

    state[f"is{i}note"] = f"핵심 정리 완료 ({how}). 내용 칸에서 자유롭게 고치세요."


def issue_tokens(title):
    """기사 제목에서 주제 판별용 핵심 단어를 뽑습니다."""

    tokens = set()

    for word in re.findall(r"[가-힣A-Za-z0-9]{2,}", title):
        if (
            re.fullmatch(r"[가-힣]+", word)
            and len(word) >= 3
            and word[-1] in "은는이가을를의에도로과와"
        ):
            word = word[:-1]

        if word in ISSUE_STOPWORDS or word.isdigit():
            continue

        tokens.add(word.upper() if word.isascii() else word)

    return tokens




@st.cache_data(ttl=12 * 60 * 60, show_spinner=False)
def fetch_sector_depths():
    """섹터 ID → 계층 깊이(0 대분류, 1 중분류, 2 소분류). 하루 2회만 갱신."""

    result = api_get("/api/v1/sectors")

    rows = result.get("sectors", []) if isinstance(result, dict) else result

    return {
        str(row.get("sectorId")): row.get("depth")
        for row in rows
        if isinstance(row, dict)
    }


def _fetch_strong_themes_openapi(limit=5):
    """
    공식 토스 Open API의 TOP_GAINERS 랭킹 자체를 기준으로 상위 산업을 선정합니다.
    거래대금 랭킹과의 교집합, depth별 보충으로 순위가 바뀌는 문제를 방지합니다.
    """
    result = api_get(
        "/api/v1/sectors/rankings",
        {
            "type": "TOP_GAINERS",
            "marketCountry": "KR",
            "duration": "1d",
        },
    )
    rows = result.get("rankings", []) if isinstance(result, dict) else result
    if not isinstance(rows, list):
        raise TossError("TOP_GAINERS 응답에 rankings 배열이 없습니다.")

    # API가 제공한 rank를 최우선으로 사용합니다.
    # rank가 없는 응답에 한해서 등락률을 보조 정렬 기준으로 사용합니다.
    valid_rows = []
    seen_ids = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        sector_id = str(row.get("sectorId") or "").strip()
        name = str(row.get("name") or "").strip()
        pct_value = num(row.get("changeRate"))
        if not sector_id or not name or pct_value is None or pct_value <= 0:
            continue
        if sector_id in seen_ids:
            continue
        seen_ids.add(sector_id)
        rank_value = num(row.get("rank"))
        valid_rows.append({
            **row,
            "_sector_id": sector_id,
            "_pct": pct_value * 100,
            "_rank": rank_value,
        })

    if any(row["_rank"] is not None for row in valid_rows):
        valid_rows.sort(
            key=lambda row: (
                row["_rank"] if row["_rank"] is not None else 10**9,
                -row["_pct"],
            )
        )
    else:
        valid_rows.sort(key=lambda row: row["_pct"], reverse=True)

    themes = []
    for row in valid_rows[:max(1, int(limit))]:
        sector_id = row["_sector_id"]
        item = {
            "id": sector_id,
            "name": str(row.get("name") or "").strip(),
            "pct": row["_pct"],
            "rank": row.get("rank"),
            "amount": num(row.get("tradingAmount")),
            "leading_stock": "",
            "stocks": [],
            "stock_names": [],
            "stock_error": "",
        }
        try:
            item["stocks"] = fetch_openapi_sector_stocks(sector_id, limit=5)
            item["stock_names"] = [stock["name"] for stock in item["stocks"]]
        except Exception as error:
            item["stock_error"] = str(error)[:240]
        themes.append(item)

    return themes


@st.cache_data(ttl=180, show_spinner=False)
def fetch_openapi_sector_stocks(sector_id, limit=5):
    """
    공식 Open API의 섹터 구성 종목을 조회합니다.
    marketCapitalization 기준으로 직접 내림차순 정렬해 최대 5개를 반환합니다.
    """
    sector_id = str(sector_id or "").strip()
    if not sector_id:
        raise TossError("공식 섹터 응답에 sectorId가 없습니다.")

    result = api_get(
        f"/api/v1/sectors/{quote(sector_id, safe='')}/stocks",
        {"marketCountry": "KR"},
    )
    rows = result.get("stocks", []) if isinstance(result, dict) else result
    if not isinstance(rows, list):
        raise TossError("섹터 구성 종목 응답에 stocks 배열이 없습니다.")

    valid_rows = [row for row in rows if isinstance(row, dict) and row.get("name")]
    valid_rows.sort(
        key=lambda row: num(row.get("marketCapitalization")) or 0,
        reverse=True,
    )

    stocks = []
    seen = set()
    for row in valid_rows:
        name = str(row.get("name") or "").strip()
        symbol = str(row.get("symbol") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        stocks.append({
            "name": name,
            "code": symbol,
            "pct": None,
            "market_cap": num(row.get("marketCapitalization")),
            "trading_amount": num(row.get("tradingAmount")),
        })
        if len(stocks) >= max(1, min(int(limit), 5)):
            break

    if not stocks:
        raise TossError(
            f"섹터 {sector_id} 구성 종목 응답은 정상이나 표시 가능한 종목이 없습니다."
        )
    return stocks



def _toss_web_request(path, method="GET", params=None, body=None):
    """토스증권 공개 웹 API 요청. 인증·계좌·주문 API는 사용하지 않습니다."""
    url = f"{TOSS_WEB_BASE}{path}"
    try:
        if method.upper() == "POST":
            response = requests.post(
                url,
                params=params or {},
                json=body or {},
                headers=TOSS_WEB_HEADERS,
                timeout=(5, 12),
            )
        else:
            response = requests.get(
                url,
                params=params or {},
                headers=TOSS_WEB_HEADERS,
                timeout=(5, 12),
            )
    except requests.RequestException as error:
        raise TossError(f"토스증권 산업 데이터 연결 실패: {error}") from error

    if response.status_code in (403, 429):
        raise TossError(
            f"토스증권 공개 웹 API 접근 제한(HTTP {response.status_code}). "
            "잠시 후 다시 시도해 주세요."
        )
    if not response.ok:
        raise TossError(
            f"토스증권 산업 데이터 조회 실패 HTTP {response.status_code}: "
            f"{response.text[:250]}"
        )

    try:
        payload = response.json()
    except ValueError as error:
        raise TossError("토스증권 산업 데이터 응답이 JSON 형식이 아닙니다.") from error

    # 대부분의 공개 API는 result에 실제 데이터가 들어오지만,
    # 응답 형태가 달라지는 경우를 고려해 result가 있을 때만 벗깁니다.
    if isinstance(payload, dict) and "result" in payload:
        return payload["result"]
    return payload

# 토스 뉴스 기사 주소 규칙. 열리지 않으면 이 한 줄만 고치면 됩니다.
TOSS_NEWS_URL_TEMPLATE = "https://www.tossinvest.com/feed/news/{news_id}"
    
def _find_news_url(row):
    """뉴스 항목 안에서 기사 주소로 보이는 값을 찾습니다. (중첩 구조 포함, 이미지 주소 제외)"""

    if isinstance(row, dict):
        for key, value in row.items():
            name = str(key).lower()

            if "image" in name or "thumbnail" in name:
                continue

            if isinstance(value, str) and ("url" in name or "link" in name):
                value = value.strip()

                if value.startswith(("http://", "https://")):
                    return value

                if value.startswith("/"):
                    return "https://www.tossinvest.com" + value

        for value in row.values():
            if isinstance(value, (dict, list)):
                found = _find_news_url(value)

                if found:
                    return found

    elif isinstance(row, list):
        for value in row:
            found = _find_news_url(value)

            if found:
                return found

    return ""

@st.cache_data(ttl=180, show_spinner=False)
def fetch_toss_dashboard_news(news_type="ALL_HIGHLIGHT", index_code=None, limit=12):
    """토스증권 웹 화면에서 사용하는 주요 뉴스 API를 직접 호출합니다.

    확인된 요청:
      POST https://wts-info-api.tossinvest.com/api/v1/dashboard/wts/news
      JSON: {"type": "ALL_HIGHLIGHT"}

    이 API는 공식 Open API가 아닌 토스증권 웹 화면용 엔드포인트입니다.
    브라우저에서 확인된 app-version / x-xsrf-token / Cookie를 Secrets에서 읽어
    요청하며, 세션 만료 시 Secrets 값을 갱신해야 할 수 있습니다.
    """
    allowed_types = {"ALL_HIGHLIGHT", "HOT", "SOARING_STOCK", "INDEX"}
    if news_type not in allowed_types:
        news_type = "ALL_HIGHLIGHT"

    body = {"type": news_type}
    if news_type == "INDEX":
        body["indexCode"] = index_code or "KGG01P"

    # 브라우저에서 성공한 요청에 포함된 세션 정보는 Streamlit Secrets로 전달합니다.
    # Cookie / XSRF 토큰은 만료·갱신될 수 있으므로 코드에 직접 넣지 않습니다.
    cookie = secret("TOSS_NEWS_COOKIE").strip()
    xsrf_token = secret("TOSS_NEWS_XSRF_TOKEN").strip()
    app_version = secret("TOSS_NEWS_APP_VERSION").strip()
    browser_tab_id = secret("TOSS_NEWS_BROWSER_TAB_ID").strip()

    missing = []
    if not cookie:
        missing.append("TOSS_NEWS_COOKIE")
    if not xsrf_token:
        missing.append("TOSS_NEWS_XSRF_TOKEN")
    if not app_version:
        missing.append("TOSS_NEWS_APP_VERSION")
    if missing:
        raise TossError(
            "토스 뉴스 인증 정보가 설정되지 않았습니다. Streamlit Secrets에 "
            + ", ".join(missing)
            + " 값을 등록해 주세요. 실제 값은 코드에 입력하지 마세요."
        )

    headers = {
        **TOSS_WEB_HEADERS,
        "Origin": "https://www.tossinvest.com",
        "Referer": "https://www.tossinvest.com/feed/news",
        "app-version": app_version,
        "x-xsrf-token": xsrf_token,
        "Cookie": cookie,
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-site",
    }
    if browser_tab_id:
        headers["browser-tab-id"] = browser_tab_id

    url = f"{TOSS_WEB_BASE}/api/v1/dashboard/wts/news"
    try:
        response = requests.post(
            url,
            json=body,
            headers=headers,
            timeout=(5, 15),
        )
    except requests.RequestException as error:
        raise TossError(f"토스증권 뉴스 서버 연결 실패: {error}") from error

    if not response.ok:
        detail = response.text[:500]
        raise TossError(
            f"토스증권 뉴스 API HTTP {response.status_code}: {detail}"
        )

    try:
        payload = response.json()
    except ValueError as error:
        raise TossError("토스증권 뉴스 API 응답이 JSON 형식이 아닙니다.") from error

    if isinstance(payload, dict) and payload.get("error"):
        error_data = payload["error"]
        raise TossError(
            "토스증권 뉴스 API 오류 "
            f"{error_data.get('code', '')}: {error_data.get('message', '')}"
        )

    # 사용자가 확인한 응답 구조는 {"result": {"type": ..., "news": [...]}}입니다.
    if isinstance(payload, dict) and isinstance(payload.get("result"), (dict, list)):
        payload = payload["result"]

    # API 응답이 result/data 등으로 한 겹 더 감싸진 경우도 처리합니다.
    for _ in range(3):
        if isinstance(payload, dict):
            nested = None
            for key in ("result", "data", "response", "content"):
                value = payload.get(key)
                if isinstance(value, (dict, list)):
                    nested = value
                    break
            if nested is not None:
                payload = nested
                continue
        break

    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = None
        for key in ("news", "items", "results", "body", "articles", "list", "contents"):
            value = payload.get(key)
            if isinstance(value, list):
                rows = value
                break
        if rows is None:
            raise TossError(
                "토스 뉴스 API 응답은 받았지만 뉴스 목록을 찾지 못했습니다. "
                f"응답 필드: {', '.join(map(str, payload.keys())) or '(없음)'}"
            )
    else:
        raise TossError(f"토스 뉴스 API 응답 형식을 해석할 수 없습니다: {type(payload).__name__}")

    normalized = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = (
            row.get("title") or row.get("headline") or row.get("newsTitle")
            or row.get("displayTitle") or row.get("name") or row.get("subject") or ""
        )
        title = re.sub(r"\s+", " ", str(title)).strip()
        if not title or title in seen:
            continue
        seen.add(title)
        url = (
            row.get("url") or row.get("link") or row.get("newsUrl")
            or row.get("originalUrl") or row.get("articleUrl") or row.get("linkUrl")
            or _find_news_url(row) or ""
        )
        summary = (
            row.get("summary") or row.get("description") or row.get("content")
            or row.get("subTitle") or row.get("shortDescription") or ""
        )
        source = (
            row.get("source") or row.get("pressName") or row.get("providerName")
            or row.get("mediaName") or row.get("publisher") or ""
        )
        published = (
            row.get("publishedAt") or row.get("createdAt") or row.get("date")
            or row.get("datetime") or row.get("publishedDate") or ""
        )
        normalized.append({
            "title": title,
            "url": str(url).strip() if url else "",
            "summary": re.sub(r"\s+", " ", str(summary)).strip(),
            "source": str(source).strip() if source else "",
            "published": str(published).strip() if published else "",
            "news_id": str(row.get("newsId", "")).strip(),
            "news_type": str(row.get("newsType", "")).strip(),
            "nation": str(row.get("nation", "")).strip(),
            "image_url": str(row.get("imageUrl", "")).strip(),
            "related_stocks": row.get("relatedStocks", []) or [],
            "raw": row,
        })
        if len(normalized) >= max(1, min(int(limit), 20)):
            break

    if not normalized:
        raise TossError(
            "토스 뉴스 API 응답에서 표시 가능한 제목을 찾지 못했습니다. "
            "응답 항목의 필드 구성이 변경됐을 수 있습니다."
        )
    return normalized

@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_toss_news_detail(news_id):
    """토스 기사 상세 API에서 원문 주소·언론사·발행 시각을 가져옵니다. (1시간 캐시)"""

    cookie = secret("TOSS_NEWS_COOKIE").strip()
    xsrf_token = secret("TOSS_NEWS_XSRF_TOKEN").strip()
    app_version = secret("TOSS_NEWS_APP_VERSION").strip()
    browser_tab_id = secret("TOSS_NEWS_BROWSER_TAB_ID").strip()

    if not (cookie and xsrf_token and app_version):
        raise TossError("토스 뉴스 인증 정보가 없습니다.")

    headers = {
        **TOSS_WEB_HEADERS,
        "Origin": "https://www.tossinvest.com",
        "Referer": "https://www.tossinvest.com/",
        "app-version": app_version,
        "x-xsrf-token": xsrf_token,
        "Cookie": cookie,
    }
    headers.pop("Content-Type", None)

    if browser_tab_id:
        headers["browser-tab-id"] = browser_tab_id

    response = requests.get(
        f"{TOSS_WEB_BASE}/api/v2/news/{quote(str(news_id), safe='')}",
        headers=headers,
        timeout=(5, 10),
    )

    if not response.ok:
        raise TossError(f"토스 기사 상세 HTTP {response.status_code}")

    article = ((response.json().get("result") or {}).get("kr")) or {}

    created = str(article.get("createdAt") or "")

    return {
        "link": str(article.get("linkUrl") or "").strip(),
        "press": str((article.get("source") or {}).get("name") or "").strip(),
        "time": created[11:16] if len(created) >= 16 else "",
        "stock_codes": article.get("stockCodes") or [],
    }


def toss_news_detail(news_id):
    """실패해도 빈 값을 돌려줘서 화면이 멈추지 않게 합니다."""

    if not news_id:
        return {}

    try:
        return _fetch_toss_news_detail(news_id)
    except Exception:
        return {}


def toss_news_web_link(news_id, symbol):
    """토스증권 웹의 '종목 뉴스' 화면에서 이 기사가 열리는 주소."""

    symbol = str(symbol or "").strip()

    if re.fullmatch(r"\d{6}", symbol):
        symbol = "A" + symbol

    params = quote(json.dumps({"id": news_id}, separators=(",", ":")), safe="")

    return (
        f"https://www.tossinvest.com/stocks/{symbol}/news"
        f"?symbol-or-stock-code={symbol}&contentType=news&sectionName="
        f"&contentParams={params}&contentPrev="
    )

def load_toss_dashboard_news(news_type):
    """버튼 콜백. 실패 원인을 화면에 표시합니다."""
    try:
        items = fetch_toss_dashboard_news(news_type)
        st.session_state["toss_dashboard_news"] = items
        st.session_state["toss_dashboard_news_error"] = ""
    except Exception as error:
        st.session_state["toss_dashboard_news"] = []
        st.session_state["toss_dashboard_news_error"] = str(error)


def use_toss_news_for_issue(issue_number, item):
    """선택한 토스증권 뉴스 제목/링크를 시황 이슈 입력칸으로 보냅니다."""
    state = st.session_state
    title = item.get("title", "").strip()
    if title:
        state[f"is{issue_number}t"] = clean_title(title)
    link = item.get("url") or toss_news_detail(item.get("news_id", "")).get("link", "")

    if link:
        state[f"is{issue_number}link"] = link
        state[f"is{issue_number}note"] = "토스증권 뉴스에서 제목과 링크를 가져왔습니다. 기사 불러오기를 눌러 본문을 가져오세요."
    elif item.get("summary"):
        state[f"is{issue_number}src"] = f"{title}\\n\\n{item['summary']}"
        state[f"is{issue_number}note"] = "토스증권 뉴스의 요약을 기사 내용 칸에 넣었습니다. 확인 후 핵심 정리를 눌러 주세요."
    else:
        state[f"is{issue_number}note"] = "뉴스 제목을 가져왔습니다. 기사 링크가 제공되지 않아 본문은 직접 입력해 주세요."


@st.cache_data(ttl=60, show_spinner=False)
def fetch_public_tics_ranking(sort_by="FLUCTUATION_RATE"):
    """토스증권 웹 화면의 현재 국내 산업(TICS) 순위 스냅샷."""
    if sort_by not in {"FLUCTUATION_RATE", "TRADING_AMOUNT"}:
        raise ValueError("지원하지 않는 산업 순위 정렬 기준입니다.")

    result = _toss_web_request(
        "/api/v2/dashboard/wts/overview/tics/ranking",
        method="POST",
        body={
            "nation": "KR",
            "duration": "1d",
            "sortBy": sort_by,
        },
    )
    rows = result.get("tics", []) if isinstance(result, dict) else result
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _normalize_public_rate(value):
    """토스 웹 응답의 비율 값을 화면 표시용 퍼센트로 정규화합니다."""
    value = num(value)
    if value is None:
        return None
    # 공개 TICS API의 fluctuationRate/changeRate는 비율형으로 내려오는 경우가 있어
    # 절댓값 1 이하 값은 소수 비율로 간주합니다.
    return value * 100 if abs(value) <= 1 else value


def _public_stock_name(row):
    """산업 구성 종목 응답에서 표시용 종목명을 최대한 안전하게 찾습니다."""
    if not isinstance(row, dict):
        return str(row).strip() if isinstance(row, str) else ""

    for key in (
        "name", "stockName", "productName", "companyName", "displayName",
        "title", "shortName", "korName", "localizedName", "display_name",
        "stockTitle", "displayTitle", "productTitle", "tickerName", "company",
    ):
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    # 응답에 종목 정보가 stock/product/company 아래로 중첩되는 경우 처리
    for key in (
        "stock", "product", "stockInfo", "productInfo", "company", "security",
        "stockDto", "stockInfoDto", "productDto", "productInfoDto", "companyInfo",
    ):
        nested = row.get(key)
        if isinstance(nested, dict):
            name = _public_stock_name(nested)
            if name:
                return name

    return ""


def _extract_public_stock_rows(payload):
    """토스 웹 API의 래퍼/중첩 응답 차이를 흡수해 구성 종목 배열을 찾습니다."""
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if not isinstance(payload, dict):
        return []

    # 알려진 응답 키를 우선 순회합니다.
    for key in (
        "stocks", "products", "items", "results", "content", "stockInfos",
        "stockList", "stockItems", "productList", "productInfos", "data",
    ):
        value = payload.get(key)
        if isinstance(value, list):
            rows = [row for row in value if isinstance(row, dict)]
            if rows:
                return rows
        elif isinstance(value, dict):
            rows = _extract_public_stock_rows(value)
            if rows:
                return rows

    # API 응답이 result/data 안에 한 번 더 감싸진 경우를 대비합니다.
    for value in payload.values():
        if isinstance(value, dict):
            rows = _extract_public_stock_rows(value)
            if rows:
                return rows
    return []


@st.cache_data(ttl=120, show_spinner=False)
def fetch_public_sector_stocks(tics_id, limit=5):
    """토스 공개 산업 종목을 현재 섹터 API로 조회하고, 실패 시 공개 TICS 상세 API로 보완합니다."""
    tics_id = str(tics_id or "").strip()
    if not tics_id:
        raise TossError("산업 순위 응답에 ticsId가 없습니다.")

    safe_tics_id = quote(tics_id, safe="")
    errors = []
    payload_candidates = []

    # 1차: 현재 산업 페이지의 종목 목록 API.
    # 문서화된 정렬 계약을 명시해 시가총액 내림차순으로 요청합니다.
    try:
        payload = _toss_web_request(
            f"/api/v2/dashboard/wts/overview/tics/{safe_tics_id}/stocks",
            method="POST",
            body={
                "nation": "KR",
                "sortBy": "MARKET_CAP",
                "sortOrder": "DESC",
                "page": 1,
            },
        )
        payload_candidates.append(("sector-stocks", payload))
    except Exception as error:
        errors.append(f"산업 종목 API: {str(error)[:180]}")

    # 2차: 레거시 공개 TICS 상세 API. 문서상 응답에 stocks[]가 포함됩니다.
    # 현재 섹터 API 응답 구조가 바뀌었을 때만 보조 경로로 사용합니다.
    try:
        payload = _toss_web_request(
            f"/api/v1/tics/{safe_tics_id}/details",
            method="GET",
        )
        payload_candidates.append(("tics-details", payload))
    except Exception as error:
        errors.append(f"TICS 상세 API: {str(error)[:180]}")

    parse_errors = []
    for source, payload in payload_candidates:
        rows = _extract_public_stock_rows(payload)
        stocks = []
        for row in rows:
            name = _public_stock_name(row)
            if not name:
                continue

            rate_value = None
            for key in (
                "changeRate", "fluctuationRate", "changeRateRatio",
                "changeRatePercent", "rate", "changeRatePct",
            ):
                if row.get(key) is not None:
                    rate_value = _normalize_public_rate(row.get(key))
                    break

            if rate_value is None:
                current = num(
                    row.get("close") or row.get("currentPrice")
                    or row.get("price") or row.get("lastPrice")
                )
                base = num(
                    row.get("base") or row.get("basePrice")
                    or row.get("previousClose") or row.get("prevClose")
                )
                if current is not None and base not in (None, 0):
                    rate_value = (current / base - 1) * 100

            nested = row.get("stock") or row.get("product") or row.get("stockInfo") or row.get("productInfo")
            code = (
                row.get("productCode") or row.get("code") or row.get("stockCode")
                or row.get("symbol") or ""
            )
            if not code and isinstance(nested, dict):
                code = nested.get("productCode") or nested.get("code") or nested.get("symbol") or ""

            stocks.append({"name": name, "code": str(code), "pct": rate_value})
            if len(stocks) >= max(1, min(int(limit), 5)):
                break

        if stocks:
            return stocks

        if isinstance(payload, dict):
            keys = ", ".join(str(key) for key in list(payload.keys())[:12]) or "없음"
        else:
            keys = type(payload).__name__
        first_keys = (
            ", ".join(str(key) for key in list(rows[0].keys())[:15])
            if rows else "종목 배열 없음"
        )
        parse_errors.append(f"{source}: 응답 키 [{keys}], 첫 행 키 [{first_keys}]")

    details = errors + parse_errors
    raise TossError(
        "토스증권 산업별 종목을 가져오지 못했습니다. "
        + (" / ".join(details)[:600] if details else "두 공개 API 모두 종목 목록을 반환하지 않았습니다.")
    )


@st.cache_data(ttl=60, show_spinner=False)
def fetch_strong_themes(limit=5):
    """
    공식 Open API의 sectorId를 사용해 산업 순위와 구성 종목을 조회합니다.
    공개 웹 TICS API는 공식 API 조회가 실패할 때만 보조 경로로 사용합니다.
    """
    try:
        official = _fetch_strong_themes_openapi(limit=limit)
        if official:
            return official
    except Exception as error:
        official_error = str(error)[:220]
    else:
        official_error = "공식 섹터 랭킹에서 표시할 상승 산업을 찾지 못했습니다."

    # 공식 API가 실패했을 때에만 공개 TICS 웹 API를 시도합니다.
    # 공개 TICS ID와 Open API sectorId는 서로 다른 식별자이므로 교차 사용하지 않습니다.
    try:
        gain_rows = fetch_public_tics_ranking("FLUCTUATION_RATE")
        amount_rows = fetch_public_tics_ranking("TRADING_AMOUNT")

        active_ids = {
            str(row.get("ticsId"))
            for row in amount_rows[:25]
            if row.get("ticsId") is not None
        }

        candidates = []
        for row in gain_rows:
            tics_id = row.get("ticsId")
            name = str(row.get("name") or row.get("title") or "").strip()
            pct = _normalize_public_rate(row.get("fluctuationRate"))
            if tics_id is None or not name or pct is None or pct <= 0:
                continue
            candidates.append({
                "id": str(tics_id),
                "name": name,
                "pct": pct,
                "amount": num(row.get("tradingAmountKrw") or row.get("tradingAmount")),
                "leading_stock": (
                    _public_stock_name(row.get("leadingStock"))
                    if isinstance(row.get("leadingStock"), dict)
                    else str(row.get("leadingStock") or "").strip()
                ),
                "_active": str(tics_id) in active_ids,
            })

        active = sorted(
            [row for row in candidates if row["_active"]],
            key=lambda row: row["pct"],
            reverse=True,
        )
        candidates.sort(key=lambda row: row["pct"], reverse=True)
        selected = active[:limit]
        if len(selected) < min(3, limit):
            seen = {row["id"] for row in selected}
            selected.extend(row for row in candidates if row["id"] not in seen)
        selected.sort(key=lambda row: row["pct"], reverse=True)
        selected = selected[:limit]

        for item in selected:
            try:
                item["stocks"] = fetch_public_sector_stocks(item["id"], limit=5)
                item["stock_error"] = ""
            except Exception as error:
                item["stocks"] = []
                item["stock_error"] = (
                    "공식 Open API 조회 실패: " + official_error
                    + " / 공개 TICS 종목 조회 실패: " + str(error)[:180]
                )
            item["stock_names"] = [stock["name"] for stock in item["stocks"]]
            item.pop("_active", None)
        if selected:
            return selected
    except Exception as error:
        web_error = str(error)[:220]
    else:
        web_error = "공개 TICS API에서 표시할 산업을 찾지 못했습니다."

    # 양쪽 API가 실패한 경우, 실패 원인을 화면의 안내 문구로 전달할 수 있는
    # 마지막 예비 결과를 시도합니다. 같은 공식 API 재호출도 실패할 수 있으므로 보호합니다.
    try:
        fallback = _fetch_strong_themes_openapi(limit=limit)
    except Exception:
        fallback = []
    fallback.sort(key=lambda row: num(row.get("pct")) or 0, reverse=True)
    for item in fallback:
        item.setdefault("id", "")
        item.setdefault("stocks", [])
        item.setdefault("stock_names", [])
        item.setdefault("leading_stock", "")
        item.setdefault(
            "stock_error",
            f"산업 ID/종목 조회 실패. 공식 API: {official_error}; 공개 웹 API: {web_error}",
        )
    return fallback[:limit]


def generate_core_keywords(snapshot=None):
    """당일 시황 데이터에서 검색용 핵심 해시태그를 자동 구성합니다.

    우선순위: 토스증권 강세 산업 → 급등·급락 주요 종목 → 이슈/뉴스에서
    확인되는 산업 키워드 → 시장 기본 키워드. 실제 검색량 순위는 아닙니다.
    """
    state = st.session_state
    snapshot = snapshot or state.get("snapshot", {}) or {}
    tags = []
    seen = set()

    def add_tag(value):
        value = re.sub(r"\s+", "", str(value or "")).strip("#")
        if not value:
            return
        tag = "#" + value
        key = tag.casefold()
        if key not in seen and len(tags) < 12:
            seen.add(key)
            tags.append(tag)

    # 시장 기본 키워드
    add_tag("코스피")
    add_tag("코스닥")

    # 토스증권 강세 산업 상위 3개를 우선 반영
    sector_items = [
        item for item in (state.get("sector_items") or [])
        if isinstance(item, dict) and item.get("name")
    ]
    sector_items.sort(
        key=lambda row: (
            num(row.get("rank")) if num(row.get("rank")) is not None else 10**9,
            -(num(row.get("pct")) or 0),
        )
    )
    for item in sector_items[:3]:
        add_tag(item.get("name"))

    # 당일 급등·급락 종목 중 상위 종목명
    for key in ("gainers", "losers"):
        for stock in (snapshot.get(key) or [])[:3]:
            if isinstance(stock, dict):
                add_tag(stock.get("name"))

    # 주요 이슈 제목·내용과 종목 뉴스에서 실제 언급된 산업 테마 추출
    source_texts = []
    for i in range(1, 4):
        source_texts.extend([
            str(state.get(f"is{i}t", "")),
            str(state.get(f"is{i}c", "")),
        ])
    for key in ("gainers", "losers"):
        for stock in snapshot.get(key, []) or []:
            if not isinstance(stock, dict):
                continue
            source_texts.append(str(stock.get("theme", "")))
            for headline in stock.get("headlines", []) or []:
                if isinstance(headline, dict):
                    source_texts.append(str(headline.get("title", "")))

    theme_scores = {}
    combined = " ".join(source_texts)
    for label, pattern in THEMES:
        matches = pattern.findall(combined)
        if matches:
            theme_scores[label] = len(matches)

    for label, _score in sorted(
        theme_scores.items(), key=lambda item: (-item[1], item[0])
    ):
        add_tag(label)

    # 검색 맥락을 보완하는 종목 유형 키워드
    if snapshot.get("gainers"):
        add_tag("급등주")
    if snapshot.get("losers"):
        add_tag("급락주")
    add_tag("주식시황")

    return " ".join(tags[:12])


def theme_hashtag(name):
    """섹터명을 해시태그로. 공백·슬래시는 제거합니다."""

    return "#" + re.sub(r"[\s/#]+", "", name)


def autofill_themes():
    """'오늘 강했던 테마' 칸을 토스 섹터 랭킹으로 채웁니다 (덮어쓰기)."""

    state = st.session_state

    try:
        themes = fetch_strong_themes()

    except Exception as error:
        state["themes_note"] = f"테마 자동 불러오기 실패: {error}"
        return

    themes = [theme for theme in themes if theme["name"]]
    # 해시태그 입력 순서와 산업별 주요 종목 창의 순서를 동일하게 상승률순으로 맞춥니다.
    themes.sort(key=lambda row: (num(row.get("rank")) if num(row.get("rank")) is not None else 10**9,
                                  -(num(row.get("pct")) or 0)))
    state["sector_items"] = themes

    if not themes:
        state["themes_note"] = (
            "상승한 섹터를 찾지 못했습니다(장 시작 전이거나 데이터 없음). 직접 입력해 주세요."
        )
        return

    state["themes"] = " ".join(theme_hashtag(theme["name"]) for theme in themes)

    stock_sector_count = sum(1 for theme in themes if theme.get("stock_names"))
    state["themes_note"] = (
        "토스증권 TOP_GAINERS 공식 순위 기준(랭킹 순서) · "
        + " · ".join(f"{t['name']} {t['pct']:+.2f}%" for t in themes)
        + f" · 주요 종목 {stock_sector_count}개 산업 조회"
        + f" · 갱신 {datetime.datetime.now(KST).strftime('%H:%M:%S')}"
    )


# ---------------------------------------------------------------
# 한 줄 요약 자동 생성
# 기사 내용이 없으면 현재 시장 데이터로 생성하고,
# 기사 내용이 있으면 기사 + 산업/종목 흐름을 함께 반영합니다.
# ---------------------------------------------------------------
def collect_summary_inputs(snapshot=None):
    state = st.session_state
    snapshot = snapshot or state.get("snapshot", {}) or {}

    # 강세 산업/섹터: 토스 섹터 랭킹을 우선 사용
    sector_items = [
        item for item in (state.get("sector_items") or [])
        if isinstance(item, dict) and item.get("name")
    ]
    if not sector_items:
        try:
            sector_items = [
                item for item in fetch_strong_themes(limit=5)
                if isinstance(item, dict) and item.get("name")
            ]
            state["sector_items"] = sector_items
        except Exception as error:
            state["summary_note"] = f"섹터 조회 실패: {error}"

    sector_names = [item["name"] for item in sector_items[:3]]

    # 수동 입력한 테마가 있으면 자동 조회 결과와 함께 보조 자료로 활용
    typed_themes = str(state.get("themes", "")).strip()
    if not sector_names and typed_themes:
        sector_names = [
            re.sub(r"^#", "", x.strip())
            for x in re.split(r"[\s,·]+", typed_themes)
            if x.strip()
        ][:3]

    gainers = snapshot.get("gainers", []) or []
    losers = snapshot.get("losers", []) or []
    rising_names = [
        str(row.get("name", "")).strip()
        for row in gainers[:3]
        if isinstance(row, dict) and row.get("name")
    ]
    falling_names = [
        str(row.get("name", "")).strip()
        for row in losers[:3]
        if isinstance(row, dict) and row.get("name")
    ]

    indices = snapshot.get("indices", {}) or {}
    market_lines = []
    for key, label in (("kospi", "코스피"), ("kosdaq", "코스닥")):
        item = indices.get(key, {}) or {}
        pct = num(item.get("pct"))
        if pct is None:
            market_lines.append(f"{label}: 등락률 확인 불가")
        else:
            direction = "상승" if pct > 0 else "하락" if pct < 0 else "보합"
            market_lines.append(f"{label}: {direction}({pct:+.2f}%)")

    # 각 이슈의 제목, 정리된 내용, 원문을 모두 확인하되
    # 동일 기사 내용이 중복으로 들어가지 않도록 정리합니다.
    issue_titles = []
    article_blocks = []
    seen_text = set()
    default_titles = {
        "당일 상승률 상위 종목 흐름",
        "당일 하락률 상위 종목 흐름",
        "시장 변동성 확인",
    }

    for i in range(1, 4):
        title = str(state.get(f"is{i}t", "")).strip()
        content = str(state.get(f"is{i}c", "")).strip()
        source = str(state.get(f"is{i}src", "")).strip()

        if title and title not in default_titles and title not in issue_titles:
            issue_titles.append(title)

        # 정리된 내용이 있으면 우선 사용하고, 없으면 기사 원문 사용
        body = content or source
        if body:
            normalized = re.sub(r"\s+", " ", body).strip()
            if normalized and normalized not in seen_text:
                seen_text.add(normalized)
                article_blocks.append((title or f"이슈 {i}", normalized[:5000]))

    return {
        "sectors": sector_names,
        "sector_items": sector_items[:5],
        "gainers": rising_names,
        "losers": falling_names,
        "market": market_lines,
        "issue_titles": issue_titles,
        "articles": article_blocks,
        "date": str(snapshot.get("date", datetime.datetime.now(KST).strftime("%Y-%m-%d"))),
    }


AFTERNOON_BANNED_WORDS = (
    "무조건", "반드시", "100%", "수익 보장", "수익보장",
    "원금 보장", "확정 수익", "지금 사라", "당장 사라",
    "지금 팔라", "당장 팔라", "사야", "팔아야", "담아야",
    "대박", "폭망", "패닉", "떡상", "급등 확정", "상한가 임박",
    "인생역전", "폭등", "대폭락",
)

AFTERNOON_HEADLINE_PROMPT = """# 당신의 정체
당신은 기자 생활 20년이 넘은 금융·경제 전문 스타 기자다.
당신이 쓴 제목은 늘 독자의 호기심을 건드려 압도적인 조회수를 만든다.
다만 베테랑이라서, 독자를 속이는 제목이나 법적으로 문제 될 표현은 절대 쓰지 않는다.
진짜 고수는 과장이 아니라 '사실의 가장 날카로운 단면'으로 클릭을 만든다.

# 임무
아래 자료로 오후 시황글 맨 위에 올릴 한 줄 헤드라인 3개를 쓴다.
3개는 서로 다른 각도여야 한다.

# 스타 기자의 제목 기법
1. 주체를 앞세운다. 첫 단어부터 기업·산업·지수 같은 구체적인 주인공을 보여준다.
2. 대비와 반전을 찾는다. 오른 쪽과 내린 쪽, 코스피와 코스닥, 기대와 결과의 엇갈림을 한 줄에 담는다.
3. 숫자는 딱 하나만 쓴다. 자료에 있는 가장 인상적인 숫자 하나를 콕 집는다.
4. 호기심 간극을 만든다. 결과는 보여주되 이유나 다음 장면은 궁금하게 남긴다.
5. 리듬을 만든다. 짧게 끊고, 말줄임(…)이나 쉼표로 숨을 준다. 입말처럼 쓴다.
6. 뻔한 제목은 버린다. "~ 마감", "~ 혼조", "~ 흐름 이어져", "주목" 같은 설명형 제목은 쓰지 않는다.
7. 3개의 각도는 이렇게 나눈다: ① 대비·반전형 ② 숫자 한 방형 ③ 질문·여운형.

# 정확성·법적 안전 규칙 (반드시 지킨다)
1. 자료에 있는 사실·수치·종목명·산업명만 쓴다. 새로 지어내지 않는다.
2. 동시에 일어난 일을 원인과 결과로 단정하지 않는다. 이유는 자료에 근거가 있을 때만 쓴다.
3. 내일·다음 주 시장을 단정해 예측하지 않는다. 질문형은 허용하되 답을 정해 놓지 않는다.
4. 특정 종목의 매수·매도·보유를 권하거나 수익이 날 것처럼 읽히는 표현은 금지한다.
5. 공포를 부추기지 않는다. "폭락", "패닉", "붕괴" 같은 선동 표현은 쓰지 않고 확인된 등락은 사실 그대로 쓴다.
6. 특정 기업·인물을 비방하거나 근거 없는 의혹을 암시하지 않는다.
7. 낚시 금지. 제목이 던진 궁금증은 시황글 본문에서 풀려야 한다.
8. "확인 불가"인 항목은 제목에 쓰지 않는다.

# 출력 형식
- 헤드라인 3개, 한 줄에 하나씩
- 각 20~40자 내외
- 번호·따옴표·설명·머리말("한 줄 요약:" 등) 없이 제목 문장만 출력
- 이모지는 많아야 1개, 없어도 된다

# 시장 데이터
__MARKET__

# 기사 내용
__ARTICLES__
"""


GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_HEADLINE_MAX_TOKENS = 900  # 추론 토큰이 출력 한도를 먼저 쓰지 않도록 여유 있게
GROQ_PROMPT_ARTICLE_CHARS = 4500  # 무료 분당 토큰(TPM) 한도를 넘지 않도록 기사 분량 제한

# 무료 플랜 하루 토큰 한도 (장전·주간 페이지의 GROQ_DAILY_TOKEN_LIMIT과 같은 값으로 맞추세요)
GROQ_DAILY_TOKEN_LIMIT = 200_000


def refresh_token_usage():
    """저장된 하루 사용량을 읽어 세션에 담습니다."""

    try:
        st.session_state["afternoon_usage"] = load_usage()
    except Exception:
        pass


def render_token_usage():
    """오늘 Groq 사용 토큰 현황 한 줄 (장전·주간·오후 시황 합산)."""

    state = st.session_state

    if "afternoon_usage" not in state:
        refresh_token_usage()

    usage = state.get("afternoon_usage") or {}

    used = int(usage.get("tokens", 0) or 0)
    calls = int(usage.get("calls", 0) or 0)
    remaining = max(0, GROQ_DAILY_TOKEN_LIMIT - used)

    col_text, col_btn = st.columns([5, 1.4], vertical_alignment="center")

    col_text.caption(
        f"🔢 Groq 오늘 사용 {used:,} / {GROQ_DAILY_TOKEN_LIMIT:,} 토큰 "
        f"· 남은 토큰 {remaining:,} (추정) · API 호출 {calls}회 "
        "· 장전·주간 시황 페이지와 합산"
    )

    col_btn.button(
        "🔄 새로고침",
        key="token_usage_refresh",
        on_click=refresh_token_usage,
    )

TOKEN_TOP = {"box": None}


def render_token_top():
    """화면 맨 위 Groq 토큰 현황 (장전 시황 화면과 같은 모양)."""

    box = TOKEN_TOP.get("box")

    if box is None:
        return

    try:
        usage = load_usage()
        used = int(usage.get("tokens", 0) or 0)
        calls = int(usage.get("calls", 0) or 0)
        remaining = max(0, GROQ_DAILY_TOKEN_LIMIT - used)

        with box.container():
            with st.container(border=True):
                c1, c2, c3 = st.columns(3)
                c1.metric("오늘 남은 토큰 (추정)", f"{remaining:,}")
                c2.metric("오늘 사용 토큰", f"{used:,} / {GROQ_DAILY_TOKEN_LIMIT:,}")
                c3.metric("오늘 API 호출", f"{calls}회")
                st.progress(min(1.0, used / GROQ_DAILY_TOKEN_LIMIT))

                if remaining < 60_000:
                    st.warning("오늘 남은 토큰이 적어요. AI 생성은 아끼거나 내일 사용하세요.")

    except Exception:
        pass


def call_groq_headline(prompt):
    """Groq API로 헤드라인 후보를 받아 원문 텍스트를 돌려줍니다."""

    api_key = secret("GROQ_API_KEY").strip()

    if not api_key:
        raise RuntimeError("GROQ_API_KEY가 Streamlit Secrets에 없습니다.")

    payload = {
        "model": secret("GROQ_MODEL", "openai/gpt-oss-120b"),
        "messages": [
            {
                "role": "system",
                "content": (
                    "당신은 한국 주식시장 전문 시황 에디터입니다. "
                    "제공된 자료에 없는 사실이나 수치를 만들어내지 마세요."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.8,
        "max_tokens": GROQ_HEADLINE_MAX_TOKENS,
        "reasoning_effort": "low",
        "include_reasoning": False,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    response = None

    for attempt in range(3):
        response = requests.post(
            GROQ_API_URL,
            headers=headers,
            json=payload,
            timeout=60,
        )

        if response.status_code == 200:
            break

        body = response.text[:1500]
        lowered = body.lower()

        # 추론 옵션을 지원하지 않는 모델이면 옵션을 빼고 재시도
        if (
            response.status_code == 400
            and "reasoning_effort" in payload
            and "reasoning" in lowered
        ):
            payload.pop("reasoning_effort", None)
            payload.pop("include_reasoning", None)
            continue

        # 분당 토큰 제한: 안내된 시간만큼 기다린 뒤 재시도
        if (
            response.status_code == 429
            and attempt < 2
            and ("tokens per minute" in lowered or "tpm" in lowered)
        ):
            wait = None

            retry_after = response.headers.get("retry-after")

            if retry_after:
                try:
                    wait = float(retry_after)
                except ValueError:
                    wait = None

            if wait is None:
                found = re.search(r"try again in\s+([0-9.]+)s", body, re.I)
                wait = float(found.group(1)) if found else 20.0

            time.sleep(min(wait + 2, 30))
            continue

        hint = (
            " (일일 사용 한도일 수 있습니다)"
            if response.status_code == 429
            and ("per day" in lowered or "daily" in lowered)
            else ""
        )

        raise RuntimeError(
            f"Groq HTTP {response.status_code}{hint}: {body[:200]}"
        )

    if response is None or response.status_code != 200:
        raise RuntimeError("Groq 응답을 받지 못했습니다.")

    data = response.json()

    # 처리된 토큰은 하루 한도에서 차감되므로 기록 (실패해도 무시)
    try:
        add_usage((data.get("usage") or {}).get("total_tokens"))
        refresh_token_usage()
    except Exception:
        pass

    choices = data.get("choices") or []

    if not choices:
        raise RuntimeError("Groq 응답에 choices가 없습니다.")

    choice = choices[0]

    if choice.get("finish_reason") == "length":
        raise RuntimeError("출력 한도에 도달해 응답이 잘렸습니다. 다시 시도해 주세요.")

    content = (choice.get("message") or {}).get("content")

    if isinstance(content, list):
        content = "\n".join(
            str(item.get("text", ""))
            for item in content
            if isinstance(item, dict)
        )

    content = str(content or "").strip()

    if not content:
        raise RuntimeError("Groq 응답이 비어 있습니다.")

    return content


def ai_market_summary(data):
    """스타 기자 프롬프트로 헤드라인 3개를 받아 안전한 첫 번째를 돌려줍니다.
    나머지 후보는 st.session_state['summary_alts']에 담습니다."""

    article_text = "\n\n".join(
        f"[기사 {i}: {title}]\n{body}"
        for i, (title, body) in enumerate(data["articles"], start=1)
    )

    if not article_text:
        article_text = "입력된 기사가 없습니다. 시장 데이터만 사용하세요."

    market_context = "\n".join([
        f"기준일: {data['date']}",
        f"강세 산업/섹터: {', '.join(data['sectors']) or '확인 불가'}",
        "산업별 대표 종목: " + " / ".join(
            f"{item.get('name')}: {', '.join(item.get('stock_names', [])[:5])}"
            for item in data.get("sector_items", [])
            if item.get("stock_names")
        ),
        f"급등 종목: {', '.join(data['gainers']) or '확인 불가'}",
        f"급락 종목: {', '.join(data['losers']) or '확인 불가'}",
        f"시장 지수: {' / '.join(data['market']) or '확인 불가'}",
        f"이슈 제목: {' / '.join(data['issue_titles']) or '없음'}",
    ])

    prompt = (
        AFTERNOON_HEADLINE_PROMPT
        .replace("__MARKET__", market_context)
        .replace("__ARTICLES__", article_text[:GROQ_PROMPT_ARTICLE_CHARS])
    )

    raw = call_groq_headline(prompt)

    headlines = []

    for line in raw.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line.strip())
        line = re.sub(r"^한\s*줄\s*요약\s*[:：]\s*", "", line)
        line = line.strip(" \t\"'“”‘’「」*")

        if len(line) < 8:
            continue

        # 법적·윤리적으로 위험한 표현이 들어간 후보는 버립니다.
        if any(word in line for word in AFTERNOON_BANNED_WORDS):
            continue

        headlines.append(line)

    if not headlines:
        raise RuntimeError("사용 가능한 헤드라인이 없습니다(금칙어 제외 후 0건).")

    st.session_state["summary_alts"] = headlines[1:3]

    return headlines[0]


def fallback_market_summary(data):
    """AI API가 없을 때도 확인된 정보만으로 기사형 헤드라인을 구성합니다."""
    sectors = [str(x).strip() for x in data.get("sectors", []) if str(x).strip()]
    gainers = [str(x).strip() for x in data.get("gainers", []) if str(x).strip()]
    losers = [str(x).strip() for x in data.get("losers", []) if str(x).strip()]
    markets = [str(x).strip() for x in data.get("market", []) if str(x).strip() and "확인 불가" not in str(x)]
    titles = [str(x).strip() for x in data.get("issue_titles", []) if str(x).strip()]
    articles = data.get("articles", []) or []

    def polish_headline(value, limit=72):
        value = re.sub(r"\s+", " ", str(value)).strip(" .;:—-…")
        value = re.sub(r"^(한편|또한|이와 함께|이에 따라|이날|최근|한편으로는)\s*", "", value)
        # 보고서식 종결 표현을 제목형으로 정리
        value = re.sub(r"(확인할 필요가 있다|관심이 필요하다|살펴볼 필요가 있다|주목할 필요가 있다)[.!]?", "", value).strip()
        if len(value) > limit:
            value = value[:limit - 1].rsplit(" ", 1)[0] + "…"
        return value or "오늘 증시, 주요 산업과 종목 흐름에 주목"

    # 기사 제목을 우선하되, 관련성이 불명확한 서로 다른 제목을 억지로 연결하지 않습니다.
    if titles:
        headline = polish_headline(titles[0], 72)
        if len(headline) < 18 and articles:
            body = articles[0][1]
            key_sentence = extractive_summary(body, max_sentences=1, max_chars=90).strip(" .;。")
            if key_sentence and key_sentence.lower() not in headline.lower():
                headline = f"{headline}…{polish_headline(key_sentence, 52)}"
        return polish_headline(headline, 72)

    # 제목은 없지만 기사 본문이 있다면 첫 핵심 문장을 헤드라인 길이로 다듬습니다.
    if articles:
        joined = " ".join(body for _, body in articles)
        extracted = extractive_summary(joined, max_sentences=1, max_chars=100).strip(" .;。")
        if extracted:
            extracted = polish_headline(extracted, 58)
            # 단순 설명문에 제목형 리듬을 부여하되, 원문에 없는 사실은 추가하지 않습니다.
            if len(extracted) >= 24 and not re.search(r"[.!?…]$", extracted):
                extracted = extracted.rstrip(" ,") + "…"
            return extracted

    # 기사 없이 시장 데이터만 있는 경우, 확인 가능한 상승·하락 대비를 중심으로 구성합니다.
    sector_text = "·".join(sectors[:2])
    rising_text = "·".join(gainers[:2])
    falling_text = "·".join(losers[:2])
    up_markets = [x.split(":", 1)[0] for x in markets if "상승" in x]
    down_markets = [x.split(":", 1)[0] for x in markets if "하락" in x]

    if sector_text and rising_text and falling_text:
        headline = f"{sector_text} 강세 속 종목별 희비…{rising_text} 상승·{falling_text} 하락"
    elif sector_text and rising_text:
        headline = f"{sector_text} 강세에 시선…상승 흐름 보인 {rising_text}"
    elif rising_text and falling_text:
        headline = f"엇갈린 종목 흐름…{rising_text} 상승·{falling_text} 하락"
    elif sector_text and down_markets:
        headline = f"{sector_text} 강세와 엇갈린 지수…{', '.join(down_markets)} 하락"
    elif sector_text and up_markets:
        headline = f"{sector_text} 강세…{', '.join(up_markets)} 상승 흐름"
    elif rising_text:
        headline = f"상승률 상위에 포착된 {rising_text}…종목별 강세"
    elif falling_text:
        headline = f"하락률 상위에 오른 {falling_text}…약세 종목 부각"
    elif up_markets and down_markets:
        headline = f"코스피·코스닥 엇갈린 흐름…{', '.join(up_markets)} 상승·{', '.join(down_markets)} 하락"
    elif up_markets:
        headline = f"{', '.join(up_markets)} 상승…지수 흐름은 강세"
    elif down_markets:
        headline = f"{', '.join(down_markets)} 하락…약세 흐름 나타나"
    elif sector_text:
        headline = f"오늘 강세 확인된 산업은 {sector_text}…섹터별 온도차"
    else:
        headline = "엇갈린 종목 흐름 속 오늘 증시의 주요 변수는"

    return polish_headline(headline, 72)


def generate_market_summary(snapshot=None):
    """기사 입력 여부와 관계없이 현재 데이터로 한 줄 요약을 생성합니다."""
    data = collect_summary_inputs(snapshot)

    if secret("GROQ_API_KEY"):
        try:
            result = ai_market_summary(data)
            st.session_state["summary_note"] = (
                "AI 요약 완료(Groq) · "
                + ("입력 기사와 시장 데이터를 종합했습니다." if data["articles"]
                   else "기사 없이 현재 시장 데이터를 바탕으로 생성했습니다.")
            )
            return result
        except Exception as error:
            result = fallback_market_summary(data)
            st.session_state["summary_note"] = (
                f"AI 요약 실패로 자동 조합 방식을 사용했습니다: {str(error)[:200]}"
            )
            return result

    result = fallback_market_summary(data)
    st.session_state["summary_note"] = (
        "규칙 기반 요약 · 기사 전체를 종합하는 AI 요약은 GROQ_API_KEY 설정 시 사용할 수 있습니다."
    )
    return result


def autofill_summary():
    """버튼 클릭 시 최신 입력 기사와 시장 데이터를 반영해 요약을 다시 생성합니다."""
    state = st.session_state
    snapshot = state.get("snapshot", {})
    try:
        with st.spinner("시장 데이터와 입력 기사를 종합하는 중..."):
            state["summary"] = generate_market_summary(snapshot)
    except Exception as error:
        state["summary_note"] = f"한 줄 요약 생성 실패: {error}"


NEXT_DAY_LINE = re.compile(
    r"^(다음 영업일은 |\d{1,2}월 \d{1,2}일\([월화수목금토일]\) 정규장)"
)

TOSS_CALENDAR_BASE = "https://wts-cert-api.tossinvest.com"
TOSS_CALENDAR_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.tossinvest.com",
    "Referer": "https://www.tossinvest.com/calendar",
}


def kr_date_text(day):
    """'11월 3일(화)' 형태."""
    return f"{day.month}월 {day.day}일({WEEKDAYS[day.weekday()]})"


def next_business_info():
    """(다음 영업일, 개장 시각, 캘린더 조회 성공 여부)"""
    try:
        result = api_get("/api/v1/market-calendar/KR")
        nxt = result.get("nextBusinessDay") or {}
        day = nxt.get("date")
        regular = ((nxt.get("integrated") or {}).get("regularMarket") or {}).get("startTime")
        open_time = str(regular)[11:16] if regular else "09:00"
        if day:
            return datetime.date.fromisoformat(day), open_time, True
    except Exception:
        pass

    day = datetime.datetime.now(KST).date() + datetime.timedelta(days=1)
    while day.weekday() >= 5:
        day += datetime.timedelta(days=1)
    return day, "09:00", False


def fetch_toss_monthly_calendar(target_day):
    """토스증권 웹 캘린더의 월별 이벤트를 브라우저 요청 헤더와 맞춰 조회합니다.

    월별 캘린더는 공개 웹 화면용 API입니다. 기존 뉴스 연동에 등록한
    TOSS_NEWS_* 세션 정보를 우선 재사용하고, 캘린더 전용 Secrets가 있으면
    해당 값을 우선합니다. 실제 Cookie/XSRF 값은 코드에 저장하지 않습니다.
    """
    year_month = target_day.strftime("%Y-%m")
    url = f"{TOSS_CALENDAR_BASE}/api/v4/calendar/monthly/{year_month}"

    # 캘린더 전용 값 우선, 없으면 같은 토스 웹 세션을 사용하는 뉴스 설정 재사용
    cookie = (
        secret("TOSS_CALENDAR_COOKIE").strip()
        or secret("TOSS_NEWS_COOKIE").strip()
    )
    xsrf_token = (
        secret("TOSS_CALENDAR_XSRF_TOKEN").strip()
        or secret("TOSS_NEWS_XSRF_TOKEN").strip()
    )
    app_version = (
        secret("TOSS_CALENDAR_APP_VERSION").strip()
        or secret("TOSS_NEWS_APP_VERSION").strip()
    )
    browser_tab_id = (
        secret("TOSS_CALENDAR_BROWSER_TAB_ID").strip()
        or secret("TOSS_NEWS_BROWSER_TAB_ID").strip()
    )

    missing = []
    if not cookie:
        missing.append("TOSS_CALENDAR_COOKIE 또는 TOSS_NEWS_COOKIE")
    if not xsrf_token:
        missing.append("TOSS_CALENDAR_XSRF_TOKEN 또는 TOSS_NEWS_XSRF_TOKEN")
    if not app_version:
        missing.append("TOSS_CALENDAR_APP_VERSION 또는 TOSS_NEWS_APP_VERSION")
    if missing:
        raise RuntimeError(
            "토스 캘린더 요청에 필요한 브라우저 세션 정보가 없습니다: "
            + ", ".join(missing)
            + ". Streamlit Secrets에 등록해 주세요. 실제 값은 코드에 입력하지 마세요."
        )

    headers = {
        **TOSS_CALENDAR_HEADERS,
        "app-version": app_version,
        "x-xsrf-token": xsrf_token,
        "Cookie": cookie,
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-site",
    }
    if browser_tab_id:
        headers["browser-tab-id"] = browser_tab_id

    try:
        # 브라우저 DevTools에서 확인한 것처럼 POST + 빈 본문으로 전송합니다.
        response = requests.post(
            url,
            data=b"",
            headers=headers,
            timeout=(5, 15),
        )
    except requests.RequestException as error:
        raise RuntimeError(f"토스 캘린더 연결 실패: {error}") from error

    if response.status_code in (401, 403, 429):
        raise RuntimeError(
            f"토스 캘린더 접근 제한(HTTP {response.status_code}). "
            "브라우저 세션이 만료되었을 수 있으므로 Cookie/XSRF 값을 갱신해 주세요."
        )
    if not response.ok:
        raise RuntimeError(
            f"토스 캘린더 조회 실패(HTTP {response.status_code}): "
            f"{response.text[:300]}"
        )
    try:
        payload = response.json()
    except ValueError as error:
        raise RuntimeError("토스 캘린더 응답이 JSON 형식이 아닙니다.") from error

    result = payload.get("result") or {}
    events = result.get("events")
    if not isinstance(events, list):
        raise RuntimeError("토스 캘린더 응답에 result.events 배열이 없습니다.")

    return [
        event for event in events
        if event.get("date") == target_day.isoformat()
        and not event.get("excludeFromAll", False)
        and (event.get("id") or {}).get("group") not in ("HOLIDAY", "ETC")
        and (event.get("view") or {}).get("title") != "소식이 없어요"
    ]


def _calendar_country(country_type):
    value = str(country_type or "").lower()
    if value in ("kr", "korea", "kor"):
        return "국내"
    if value in ("us", "usa", "united_states"):
        return "미국"
    if value:
        return value.upper()
    return "국가 미표기"


def _calendar_link(view):
    option = (view or {}).get("landingOption") or {}
    url = option.get("url")
    if not url:
        return ""
    if str(url).startswith("http://") or str(url).startswith("https://"):
        return str(url)
    if str(url).startswith("/"):
        return "https://www.tossinvest.com" + str(url)
    return ""


def format_toss_calendar_event(event):
    """월별 캘린더 원본 이벤트를 투자자가 확인할 수 있는 한 줄로 변환."""
    event_id = event.get("id") or {}
    group = str(event_id.get("group") or "")
    view = event.get("view") or {}
    title = str(view.get("title") or "일정명 확인 불가").strip()
    pieces = []

    if group == "ECONOMIC":
        indicator = view.get("economicIndicatorValue") or {}
        country = _calendar_country(indicator.get("countryType"))
        pieces.append(f"[경제지표·{country}] {title}")
        # 발표 시각은 글에 넣지 않습니다. (일정 시간대 표시 제거)
        forecast = indicator.get("forecast")
        historical = indicator.get("historical")
        unit = str(indicator.get("unit") or "").strip()
        prefix = str(indicator.get("unitPrefix") or "").strip()
        if forecast is not None:
            pieces.append(f"예상 {prefix}{forecast}{unit}")
        if historical is not None:
            pieces.append(f"이전 {prefix}{historical}{unit}")
    elif group in ("USD_EARNINGS_ANNOUNCEMENT", "KRX_EARNINGS_ANNOUNCEMENT"):
        earnings = event.get("stockEarnings") or {}
        country = _calendar_country(earnings.get("countryType"))
        company = str(earnings.get("companyName") or title.replace(" 실적발표", "")).strip()
        pieces.append(f"[기업 실적·{country}] {company} 실적 발표")
        status = str(earnings.get("announceMarketStatusText") or "").strip()
        if status:
            pieces.append(status)
        # 발표시각·어닝콜 시각은 글에 넣지 않습니다. (일정 시간대 표시 제거)
    else:
        # 알 수 없는 그룹은 제목만 노출하고 유형을 추정하지 않습니다.
        pieces.append(f"[기타 일정] {title}")

    link = _calendar_link(view)
    if link:
        pieces.append(link)
    return " · ".join(pieces)


def build_next_day_line():
    """다음 영업일 안내와 토스 캘린더에서 확인된 해당 날짜 일정을 반환."""
    nxt, open_time, calendar_day_ok = next_business_info()
    line = f"{kr_date_text(nxt)} 정규장 개장"

    events = fetch_toss_monthly_calendar(nxt)
    formatted = [format_toss_calendar_event(event) for event in events]
    formatted = [item for item in formatted if item]
    return line, formatted, nxt, calendar_day_ok


def autofill_checks():
    """버튼 클릭 시 다음 영업일의 실제 토스증권 캘린더 일정을 불러옵니다."""
    state = st.session_state
    try:
        with st.spinner("토스증권 캘린더에서 다음 영업일 일정을 불러오는 중..."):
            line, events, target_day, day_ok = build_next_day_line()

        rows = [line]
        if events:
            rows.extend(events)
        else:
            rows.append("확인된 주요 경제지표·기업 실적 일정 없음")

        state["checks"] = "\n".join(rows)
        state["checks_note"] = (
            f"토스증권 월별 캘린더 조회 완료 · {target_day.isoformat()} · "
            f"일정 {len(events)}건"
            + ("" if day_ok else " · 다음 영업일은 평일 기준으로 계산")
        )
    except Exception as error:
        # 이전 기본 체크 문구를 남기지 않고 실패 사실만 표시합니다.
        state["checks"] = ""
        state["checks_note"] = f"일정 자동 수집 실패: {error} · 직접 확인 후 입력해 주세요."


_UP_WORDS = ("상승", "급등", "강세", "신고가", "최고", "반등", "호조", "돌파")
_DOWN_WORDS = ("하락", "급락", "약세", "부진", "최저", "폭락", "우려", "쇼크")


def _issue_direction(text):
    """제목·요약에 든 단어로 🔺/🔻/➖ 방향을 정합니다."""

    up = sum(text.count(word) for word in _UP_WORDS)
    down = sum(text.count(word) for word in _DOWN_WORDS)

    if up > down:
        return "🔺"

    if down > up:
        return "🔻"

    return "➖"


def _fill_issue_from_item(i, item):
    """뉴스 1건으로 이슈 i번 칸(제목·링크·본문·핵심 정리·종목·방향)을 채웁니다."""

    state = st.session_state

    for suffix in ("link", "src", "c", "s", "note"):
        state[f"is{i}{suffix}"] = ""

    use_toss_news_for_issue(i, item)

    if state.get(f"is{i}link", "").strip():
        load_article(i)

    if not state.get(f"is{i}src", "").strip():
        state[f"is{i}src"] = f"{item.get('title', '')}\n\n{item.get('summary', '')}".strip()

    summarize_issue(i)

    state[f"is{i}m"] = _issue_direction(
        f"{item.get('title', '')} {item.get('summary', '')}"
    )

    tried = state.setdefault(f"is{i}_tried", [])
    tried.append(clean_title(item.get("title", "")))


def refill_one_issue(i):
    """이 칸만 다른 토스 주요 뉴스로 다시 채웁니다. 다른 칸과 겹치거나 이미 써 본 기사는 건너뜁니다."""

    state = st.session_state

    try:
        items = fetch_toss_dashboard_news("ALL_HIGHLIGHT", limit=30)

        if len(items) < 5:
            items = items + fetch_toss_dashboard_news("HOT", limit=30)

    except Exception as error:
        state[f"is{i}_pick_note"] = f"뉴스 수집 실패: {error}"
        return

    banned = list(state.get(f"is{i}_tried", []))
    banned_tokens = [issue_tokens(x) for x in banned]

    for j in (1, 2, 3):
        title = str(state.get(f"is{j}t", "")).strip()

        if title and title not in DEFAULT_ISSUE_TITLES:
            banned_tokens.append(issue_tokens(title))

    for item in items:
        title = clean_title(item.get("title", ""))
        tokens = issue_tokens(title)

        if not title or not (item.get("url") or item.get("summary") or item.get("news_id")):
            continue

        if title in banned or any(len(tokens & other) >= 2 for other in banned_tokens):
            continue

        _fill_issue_from_item(i, item)
        state[f"is{i}_pick_note"] = f"이슈 {i}번을 다른 기사로 바꿨어요: {title}"
        return

    state[f"is{i}_pick_note"] = "더 쓸 만한 새 뉴스가 없어요. 아래 '뉴스 목록에서 고르기'나 직접 입력을 써 주세요."


def load_issue_pick_list():
    """이슈 칸의 '뉴스 목록에서 고르기'용 후보를 불러옵니다 (세 칸이 함께 씁니다)."""

    state = st.session_state

    try:
        state["issue_pick_items"] = fetch_toss_dashboard_news("ALL_HIGHLIGHT", limit=15)
        state["issue_pick_error"] = ""

    except Exception as error:
        state["issue_pick_items"] = []
        state["issue_pick_error"] = str(error)


def pick_issue_news(i, idx):
    """목록에서 고른 기사로 이슈 i번 칸을 채웁니다."""

    items = st.session_state.get("issue_pick_items") or []

    if 0 <= idx < len(items):
        _fill_issue_from_item(i, items[idx])
        st.session_state[f"is{i}_pick_note"] = (
            f"이슈 {i}번을 고른 기사로 채웠어요: {clean_title(items[idx].get('title', ''))}"
        )


def autofill_issues():
    """[이슈 자동 채우기] 토스 주요 뉴스에서 서로 다른 주제 3건을 골라
    제목·링크·기사 본문·핵심 정리·관련 종목·방향까지 이슈 1~3에 한 번에 넣습니다.
    이미 직접 쓴 칸은 건드리지 않고, '이미 쓴 칸도 덮어쓰기'를 켜면 모두 새로 채웁니다."""

    state = st.session_state
    overwrite = bool(state.get("issue_auto_overwrite"))

    try:
        items = fetch_toss_dashboard_news("ALL_HIGHLIGHT", limit=20)

        if len(items) < 3:
            items = items + fetch_toss_dashboard_news("HOT", limit=20)

    except Exception as error:
        state["issue_auto_note"] = f"뉴스 자동 수집 실패: {error} · 아래 토스 뉴스 목록이나 직접 입력을 써 주세요."
        return

    slots = []

    for i in (1, 2, 3):
        title = str(state.get(f"is{i}t", "")).strip()
        written = bool(
            (title and title not in DEFAULT_ISSUE_TITLES)
            or str(state.get(f"is{i}c", "")).strip()
        )

        if overwrite or not written:
            slots.append(i)

    if not slots:
        state["issue_auto_note"] = "세 칸 모두 이미 작성돼 있어요. 덮어쓰려면 '이미 쓴 칸도 덮어쓰기'를 켜 주세요."
        return

    picked = []
    used_tokens = []

    for item in items:
        title = clean_title(item.get("title", ""))
        tokens = issue_tokens(title)

        if not title or not (item.get("url") or item.get("summary") or item.get("news_id")):
            continue

        if any(len(tokens & other) >= 2 for other in used_tokens):
            continue

        picked.append(item)
        used_tokens.append(tokens)

        if len(picked) >= len(slots):
            break

    filled = []

    with st.spinner("이슈 자동 채우는 중... (기사 본문을 읽고 요약합니다)"):
        for i, item in zip(slots, picked):
            _fill_issue_from_item(i, item)
            filled.append(i)

    state["issue_auto_note"] = (
        f"이슈 {', '.join(str(i) for i in filled)}번을 토스 주요 뉴스로 채웠어요. "
        "내용은 칸에서 자유롭게 고치세요."
        if filled
        else "쓸 만한 뉴스를 찾지 못했어요. 직접 입력해 주세요."
    )


def top_title(base, count, suffix=""):
    """종목이 5개(또는 3개)에 못 미치면 실제 개수에 맞춰 'TOP N'으로 표시합니다. 0개면 숫자를 뺍니다."""

    count = int(count or 0)

    if count <= 0:
        return f"{base}{suffix}"

    return f"{base} TOP {count}{suffix}"


def fmt(value, digits=2):
    """숫자 표시 형식."""

    if value is None:
        return "확인 불가"

    return f"{value:,.{digits}f}"


def pct_text(value):
    """등락률 표시 형식."""

    if value is None:
        return "확인 불가"

    return f"{value:+.2f}%"


def pct_text_trunc(value):
    """등락률을 소수 둘째 자리에서 버림 처리 (토스증권 표시 방식)."""

    if value is None:
        return "확인 불가"

    truncated = math.trunc(round(value * 100, 6)) / 100

    return f"{truncated:+.2f}%"


def arrow(value):
    """등락률에 따른 아이콘."""

    if value is not None and value > 0:
        return "🔺"

    if value is not None and value < 0:
        return "🔻"

    return "➖"


def md_lines(text, indent=""):
    """입력창(textarea)의 줄바꿈을 마크다운 줄바꿈으로 변환."""

    rows = [row.rstrip() for row in str(text).strip().splitlines()]

    if indent:
        rows = [row.strip() for row in rows if row.strip()]

    return f"  \n{indent}".join(rows)


def one_line(text):
    """굵게·목록 제목처럼 한 줄이어야 하는 값의 줄바꿈 제거."""

    return " ".join(str(text).split())


def cell_text(text):
    """표 셀 안에서 깨지지 않도록 줄바꿈과 세로선(|)을 정리."""

    return one_line(text).replace("|", "/")


def stock_table_lines(stocks, reason_header, show_reason=True):
    """급등·급락 종목 마크다운 표. 이유 열은 선택적으로 뺄 수 있습니다."""

    if show_reason:
        lines = [
            f"| 종목 | 현재가 | 등락률 | {reason_header} | 관련 테마 |",
            "|---|---:|---:|---|---|",
        ]
    else:
        lines = [
            "| 종목 | 현재가 | 등락률 | 관련 테마 |",
            "|---|---:|---:|---|",
        ]

    for stock in stocks:
        cells = [
            f"**{cell_text(stock['name'])}**",
            f"{fmt(stock['price'], 0)}원",
            f"**{pct_text_trunc(stock['pct'])}**",
        ]

        if show_reason:
            cells.append(cell_text(stock["reason"]))

        cells.append(cell_text(stock["theme"]))

        lines.append("| " + " | ".join(cells) + " |")

    if not stocks:
        cells = ["데이터 없음", "확인 불가", "확인 불가"]

        if show_reason:
            cells.append("API 응답 확인 필요")

        cells.append("-")

        lines.append("| " + " | ".join(cells) + " |")

    return lines


def build_markdown(snapshot, time_text="확인 불가"):
    """시황글 마크다운 생성."""

    session = st.session_state

    summary_text = md_lines(
        session.get(
            "summary",
            "당일 등락률 상위 종목과 시장 흐름을 확인하세요."
        )
    )

    lines = [
        f"# 📅 {snapshot['date']} | 오후 시황",
        "",
        f"📌 **한 줄 요약**: {summary_text}",
        "",
        "### 장중 지수 현황",
        "",
        "| 지수 | 현재가 | 등락률 |",
        "|---|---:|---:|",
    ]

    for key, label in (
        ("kospi", "코스피"),
        ("kosdaq", "코스닥"),
    ):
        data = snapshot["indices"].get(key, {})

        lines.append(
            f"| {label} "
            f"| {fmt(data.get('price'))} "
            f"| {arrow(data.get('pct'))} {pct_text(data.get('pct'))} |"
        )

    lines += [
        "",
        "",
        "### 🌎 해외 지수·환율",
        "",
        "| 구분 | 현재가 | 등락률 |",
        "|---|---:|---:|",
    ]

    for key, label, unit in GLOBAL_ITEMS:
        data = snapshot.get("global", {}).get(key, {})
        price = data.get("price")

        price_text = (
            "확인 불가"
            if price is None
            else f"{fmt(price)}{unit}"
        )

        lines.append(
            f"| {label} "
            f"| {price_text} "
            f"| {arrow(data.get('pct'))} {pct_text(data.get('pct'))} |"
        )

    suffix = (
        CAP_SUFFIX
        if snapshot.get("universe") == "cap100"
        else ""
    )

    up_note = POST_NOTE if session.get("show_up_reason_note") else ""
    down_note = POST_NOTE if session.get("show_down_reason_note") else ""

    lines += ["", "", f"### 🔺 {top_title('급등 특징주', len(snapshot['gainers']), suffix)}{up_note}", ""]

    lines += stock_table_lines(snapshot["gainers"], "상승 이유", False)

    lines += ["", "", f"### 🔻 {top_title('급락 특징주', len(snapshot['losers']), suffix)}{down_note}", ""]

    lines += stock_table_lines(snapshot["losers"], "하락 이유", False)

    lines += [
        "",
        "",
        "### 🔥 오늘의 주요 경제 이슈",
        "",
    ]

    for i in (1, 2, 3):
        title = one_line(session.get(f"is{i}t", ""))

        if not title:
            continue

        lines.append(
            f"**{i}. {session.get(f'is{i}m', '➖')} {title}**"
        )

        content = session.get(f"is{i}c", "").strip()

        if content:
            lines.append(f"- 내용: {md_lines(content, '  ')}")

        related = one_line(session.get(f"is{i}s", ""))

        if related:
            lines.append(f"- 📌 관련 종목: {related}")

        check = session.get(f"is{i}k", "").strip()

        if check:
            lines.append(f"- ⏰ 체크: {md_lines(check, '  ')}")

        lines.append("")

    sections = [
        (
            "🏷️ 오늘 뜨는 테마",
            "themes",
            "AI 반도체 · 2차전지",
        ),
        (
            "👀 내일 체크 포인트",
            "checks",
            "",
        ),
        (
            "🔍 핵심 키워드",
            "keywords",
            "#코스피 #코스닥 #급등주 #급락주",
        ),
    ]

    for title, key, default in sections:
        value = session.get(key, default).strip()

        if value:
            if key == "checks":
                items = [
                    re.sub(r"^[-•·]\s*", "", part.strip())
                    for part in re.split(r"[/\n]", value)
                ]

                body_text = "\n".join(
                    f"- {item}" for item in items if item
                )

            elif key == "themes":
                # 테마 입력 순서를 유지하면서 테마별 대표 종목과
                # 산업별 주요 종목 목록의 첫 번째 종목을 미리보기에 표시합니다.
                theme_names = [
                    re.sub(r"^#", "", part.strip())
                    for part in re.split(r"[/,·\s\n]+", value)
                    if part.strip()
                ]
                sector_items = [
                    item for item in (session.get("sector_items") or [])
                    if isinstance(item, dict) and item.get("name")
                ]

                def _theme_key(name):
                    return re.sub(r"[\s/#]", "", str(name or "")).casefold()

                sector_lookup = {
                    _theme_key(item.get("name")): item
                    for item in sector_items
                }
                theme_lines = []
                seen_theme_keys = set()

                for theme_name in theme_names:
                    lookup_key = _theme_key(theme_name)
                    if not lookup_key or lookup_key in seen_theme_keys:
                        continue
                    seen_theme_keys.add(lookup_key)

                    matched = sector_lookup.get(lookup_key)
                    if matched:
                        pct = num(matched.get("pct"))
                        pct_label = f" ({pct:+.2f}%)" if pct is not None else ""
                        display_name = str(matched.get("name") or theme_name)
                    else:
                        pct_label = ""
                        display_name = theme_name

                    theme_lines.append(f"- **{display_name}{pct_label}**")

                    if matched:
                        # 토스증권 산업별 주요 종목 목록의 첫 번째 종목을
                        # 해당 테마의 대표 종목으로 단일 표시합니다.
                        stocks = matched.get("stocks", []) or []
                        representative_stock = ""
                        if stocks and isinstance(stocks[0], dict):
                            representative_stock = str(stocks[0].get("name") or "").strip()
                        elif matched.get("stock_names"):
                            representative_stock = str(matched["stock_names"][0]).strip()
                        # 보조 API 경로에서만 별도 대표 종목 값이 제공될 수 있어
                        # 목록 첫 종목이 없을 때에 한해 예비값으로 사용합니다.
                        if not representative_stock:
                            representative_stock = str(matched.get("leading_stock") or "").strip()

                        if representative_stock:
                            theme_lines.append(f"  - 대표 종목: {representative_stock}")
                        else:
                            theme_lines.append("  - 대표 종목: 확인 불가")

            else:
                body_text = md_lines(value.replace("/", "\n- "))

            if key == "themes":
                body_text = "\n".join(theme_lines)

            lines += [
                f"### {title}",
                "",
                body_text,
                "",
            ]

    return "\n".join(lines)


def md_to_html(markdown):
    """마크다운을 간단한 HTML로 변환.
    - 표 머리글(첫 줄)은 연한 회색 배경.
    - 표의 열 너비는 칸 안 글자 길이에 비례해 첫 줄에 직접(width 속성) 지정합니다.
      (게시판이 열 너비를 고정(table-layout: fixed)해도 첫 줄 너비를 따르므로
       긴 종목명이 옆 칸을 덮지 않습니다.)
    - 빈 줄 없이 이어진 글줄은 한 문단 안에서 <br>로 줄바꿈합니다."""

    import unicodedata

    output = []
    table_rows = []
    para = []

    def inline(text):
        safe = html.escape(text)
        return re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", safe)

    def visual_width(text):
        text = text.replace("*", "")
        return sum(
            2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
            for ch in text
        )

    def flush_para():
        if para:
            output.append("<p style='margin:0 0 10px'>" + "<br>".join(para) + "</p>")
            para.clear()

    def flush_table():
        if not table_rows:
            return

        columns = max(len(row) for row in table_rows)

        # 열별 가장 긴 글자 폭(한글=2) 기준으로 너비 비율 계산
        weights = []

        for index in range(columns):
            longest = max(
                visual_width(row[index]) if index < len(row) else 0
                for row in table_rows
            )
            weights.append(max(longest, 6) + 3)

        total = sum(weights)
        widths = [round(weight * 100 / total) for weight in weights]
        widths[-1] = 100 - sum(widths[:-1])  # 합계가 정확히 100%가 되도록

        output.append(
            "<table border='1' cellpadding='4' cellspacing='0' "
            "style='border-collapse:collapse;margin:0 0 10px;width:100%'>"
        )

        for row_index, row in enumerate(table_rows):
            cells_html = []

            for col_index in range(columns):
                cell = row[col_index] if col_index < len(row) else ""
                safe = inline(cell)

                numeric = bool(
                    re.fullmatch(r"[\s\d,.+\-%원🔺🔻➖▲▼]+", cell.replace("*", ""))
                )

                wrap_style = (
                    "white-space:nowrap" if numeric
                    else "word-break:break-all;overflow-wrap:anywhere"
                )

                if row_index == 0:
                    cells_html.append(
                        f"<th width='{widths[col_index]}%' "
                        f"style='width:{widths[col_index]}%;"
                        f"background-color:#F2F3F5;font-weight:normal;"
                        f"text-align:left;{wrap_style}'>{safe}</th>"
                    )
                else:
                    cells_html.append(
                        f"<td style='{wrap_style}'>{safe}</td>"
                    )

            output.append("<tr>" + "".join(cells_html) + "</tr>")

        output.append("</table>")
        table_rows.clear()

    for line in markdown.splitlines():
        if line.startswith("|"):
            flush_para()

            cells = [
                cell.strip()
                for cell in line.split("|")[1:-1]
            ]

            if all(
                re.fullmatch(r":?-+:?", cell)
                for cell in cells
            ):
                continue

            table_rows.append(cells)

            continue

        flush_table()

        if line.startswith("# "):
            flush_para()
            output.append(
                "<h1 style='margin:0 0 12px'>" + html.escape(line[2:]) + "</h1>"
            )

        elif line.startswith("### "):
            flush_para()
            output.append(
                "<h3 style='margin:18px 0 6px'>" + html.escape(line[4:]) + "</h3>"
            )

        elif line.strip():
            # 앞쪽 들여쓰기(하위 항목)는 HTML에서 사라지므로 공백 문자로 유지
            indent = len(line) - len(line.lstrip(" "))
            para.append("&nbsp;" * indent + inline(line.strip()))

        else:
            flush_para()

    flush_para()
    flush_table()

    return "\n".join(output)

def copy_buttons(markdown, ev_key="evt_aft"):
    """서식 포함 복사 및 마크다운 복사 버튼."""
    markdown = emphasize(markdown)
    payload = json.dumps(
        {
            "md": markdown,
            "html": bold_headings(md_to_html(markdown)),
            "kakao": to_kakao_text(markdown),
        },
        ensure_ascii=False
    ).replace("</", "<\\/")

    page = f"""
    <style>
      body {{ margin: 0; font-family: sans-serif; color: #8E9299; font-size: 13px; }}
      button {{ background: #1E1F21; color: #ECEDEF; border: 1px solid #2A2B2E;
               border-radius: 10px; padding: 8px 14px; font-size: 13px; cursor: pointer; margin-right: 6px; }}
      button:hover {{ border-color: #03C75A; }}
    </style>
    <button id="rich">복사 (서식 포함)</button>
    <button id="plain">복사 (마크다운)</button>
    <button id="kakao">복사 (카카오톡용)</button>
    <span id="status"></span>

    <script>
    const P = {payload};
    const s = document.getElementById('status');

    function nowKST() {{
        return new Date().toLocaleTimeString('en-GB', {{
            timeZone: 'Asia/Seoul',
            hour: '2-digit',
            minute: '2-digit',
            hourCycle: 'h23'
        }});
    }}

    function stamp(text) {{
        return text.split('{NOW_TOKEN}').join(nowKST());
    }}

    document.getElementById('rich').onclick = async () => {{
        try {{
            await navigator.clipboard.write([
                new ClipboardItem({{
                    'text/html': new Blob(
                        [stamp(P.html)],
                        {{type: 'text/html'}}
                    ),
                    'text/plain': new Blob(
                        [stamp(P.md)],
                        {{type: 'text/plain'}}
                    )
                }})
            ]);

            s.textContent = ' 복사 완료';

        }} catch (e) {{
            s.textContent = ' 복사 실패';
        }}
    }};

    document.getElementById('plain').onclick = async () => {{
        try {{
            await navigator.clipboard.writeText(stamp(P.md));
            s.textContent = ' 복사 완료';

        }} catch (e) {{
            s.textContent = ' 복사 실패';
        }}
    }};
    document.getElementById('kakao').onclick = async () => {{
        try {{
            await navigator.clipboard.writeText(stamp(P.kakao));
            s.textContent = ' 복사 완료 (카카오톡용)';
        }} catch (e) {{
            s.textContent = ' 복사 실패';
        }}
    }};
    </script>
    """

    components.html(page, height=45)
    render_card_images(markdown, "오후시황", now_token=NOW_TOKEN, extra_cards=event_cards_panel(ev_key))
    render_paper_images(markdown, "오후지면", now_token=NOW_TOKEN)


def live_input(container, label, key, auto_text):
    """
    실시간 값을 입력칸에 자동으로 넣습니다.
    사용자가 직접 고친 칸은 그대로 두고(수기 값 우선), '수기 입력 초기화'를 누르면 다시 자동값으로 돌아갑니다.
    """

    state = st.session_state
    auto_key = f"{key}__auto"

    if key not in state or state[key] == state.get(auto_key):
        state[key] = auto_text

    state[auto_key] = auto_text

    return container.text_input(label, key=key, label_visibility="collapsed")


def render_stock_section(
    title,
    stocks,
    prefix,
    icon,
    reason_label,
    toggle_key,
    empty_message,
    key_tag="all",
):
    """급등/급락 종목 섹션: 제목 옆에 '이유 열 포함' 체크박스를 둡니다."""

    head, toggle = st.columns([5, 3], vertical_alignment="center")

    head.subheader(title)

    head.markdown(
        "<span style='color:#FF6B6B;font-weight:600;font-size:1rem'>"
        "종목은 정확하지만 현재가·등락률은 실시간과 다를 수 있어 "
        "확인 필수 (칸을 눌러 직접 수정 가능)</span>",
        unsafe_allow_html=True,
    )

    toggle.checkbox(
        "시황글 제목 옆에 '확인 필수' 문구 포함",
        value=False,
        key=f"{toggle_key}_note",
        help="켜면 시황글의 급등·급락 제목 옆에 '※ 현재가·등락률 확인 필수'가 붙습니다.",
    )

    if not stocks:
        st.warning(empty_message)
        return

    widths = [2.4, 1.3, 1.3, 3.2]

    labels = st.columns(widths)

    for col, text in zip(
        labels,
        [
            "종목",
            "현재가",
            "등락률",
            "관련 테마",
        ]
    ):
        col.caption(text)

    pct_css = []

    for stock in stocks:
        a, b, c, d = st.columns(
            widths,
            vertical_alignment="center",
        )

        a.markdown(f"**{stock['name']}**")

        price_text = live_input(
            b,
            "현재가",
            f"{prefix}_price_{key_tag}_{stock['symbol']}",
            fmt(stock["price"], 0),
        )

        pct_input = live_input(
            c,
            "등락률",
            f"{prefix}_pct_{key_tag}_{stock['symbol']}",
            pct_text_trunc(stock["pct"]),
        )

        # 수기로 고친 값을 시황글에도 반영 (숫자로 읽히지 않으면 기존 값 유지)
        edited_price = num(
            price_text.replace("원", "").replace(",", "").strip()
        )

        if edited_price is not None:
            stock["price"] = edited_price

        edited_pct = num(
            pct_input.replace("%", "").replace("+", "").replace(",", "").strip()
        )

        if edited_pct is not None:
            stock["pct"] = edited_pct

        pct_color = (
            "#FF6B6B" if (stock["pct"] or 0) > 0
            else "#6EA8FF" if (stock["pct"] or 0) < 0
            else "#F2F4F7"
        )
        pct_css.append(
            f'.stApp .st-key-{prefix}_pct_{key_tag}_{stock["symbol"]} input'
            f'{{color:{pct_color} !important;'
            f'-webkit-text-fill-color:{pct_color} !important;font-weight:700 !important;}}'
        )

        text_col, info_col = d.columns([7, 1], vertical_alignment="center")

        sources = stock.get("sources") or []

        with info_col.popover(
            "ⓘ",
            help="테마 분류에 참고한 뉴스 출처",
            disabled=not sources,
            use_container_width=True,
        ):
            st.markdown(f"**{stock['name']} · 뉴스 출처**")

            for source in sources:
                safe_title = (
                    source["title"].replace("[", "(").replace("]", ")")
                )

                meta = " · ".join(
                    part for part in (source.get("press"), source.get("time"))
                    if part
                )

                if source.get("url"):
                    safe_url = source["url"].replace(")", "%29").replace(" ", "%20")
                    suffix = "" if source.get("direct", True) else " · 검색 결과로 이동"

                    original = source.get("original")

                    if original and original != source["url"]:
                        safe_original = original.replace(")", "%29").replace(" ", "%20")
                        suffix += f" · [원문 보기]({safe_original})"

                    st.markdown(f"- [{safe_title}]({safe_url}){suffix}")
                else:
                    st.markdown(f"- {safe_title}")

                if meta:
                    st.caption(meta)

        stock["theme"] = text_col.text_input(
            "테마",
            value=stock["theme"],
            key=f"{prefix}_theme_{key_tag}_{stock['symbol']}",
            label_visibility="collapsed",
        )

    if pct_css:
        st.markdown(
            "<style>" + "".join(pct_css) + "</style>",
            unsafe_allow_html=True,
        )


def pick_universe(changed):
    """두 체크박스 중 항상 하나만 켜지도록 맞춥니다."""

    other = "uni_all" if changed == "uni_cap100" else "uni_cap100"

    st.session_state[other] = not st.session_state[changed]

def render_saved_aft_posts():
    """저장해 둔 이전 오후 시황글을 날짜별로 다시 보고 복사합니다."""
 
    with st.popover("📚 이전 오후 시황글", use_container_width=True):
        if st.button("🔄 목록 새로고침", key="aft_arch_refresh"):
            st.session_state.pop("aft_archive", None)
 
        if "aft_archive" not in st.session_state:
            try:
                st.session_state["aft_archive"] = list_posts("aft")
            except Exception as error:
                st.session_state["aft_archive"] = []
                st.caption(f"목록 불러오기 실패: {str(error)[:200]}")
 
        items = st.session_state.get("aft_archive") or []
 
        if not items:
            st.caption(
                "저장된 오후 시황글이 없습니다. '오늘 오후 시황글 저장 (주간 정리용)'을 "
                "누르면 여기에 쌓입니다."
            )
            return
 
        def day_label(day_iso):
            day = datetime.date.fromisoformat(day_iso)
            return f"{day.month}월 {day.day}일({WEEKDAYS[day.weekday()]})"
 
        picked = st.selectbox(
            "날짜",
            [day for day, _ in items],
            format_func=day_label,
            key="aft_arch_day",
        )
        text = dict(items).get(picked, "")
 
        st.caption(
            "저장했던 그 시점의 글입니다. 위쪽 입력 화면은 바뀌지 않고, "
            "아래에서 복사·카드 이미지만 쓸 수 있습니다."
        )
 
        copy_buttons(text, ev_key="evt_aft_arc")
 
        with st.container(border=True):
            st.markdown(text)
 
        if st.toggle("마크다운 원문 보기", key="aft_arch_raw"):
            st.code(text, language="markdown")
def main():
    st.title("MTNW 오후 시황")
    st.caption("🧪 테스트 페이지 · 토스 허용 IP 없이 네이버·야후 공개 데이터로 동작합니다. 기존 오후 시황 페이지와 별개입니다.")
    apply_label_style()
    dark_ui.apply()
    TOKEN_TOP["box"] = st.empty()
    render_token_top()

    # 시총 100위 모드를 기본값으로 시작합니다.
    st.session_state.setdefault("uni_all", False)
    st.session_state.setdefault("uni_cap100", True)

    with st.sidebar:
        st.header("설정")

        auto = st.selectbox(
            "자동 갱신 (지수·환율 등 전체)",
            [0, 60, 120, 300],
            format_func=lambda value: (
                "끔" if value == 0 else f"{value}초"
            )
        )

        live_every = st.selectbox(
            "실시간 갱신 (시총 100위 TOP5)",
            [0, 10, 30, 60, 300],
            index=1,
            format_func=lambda value: (
                "끔" if value == 0
                else f"{value}초" if value < 60
                else f"{value // 60}분"
            ),
            help="급등·급락 TOP5를 이 주기로 다시 계산합니다. "
                 "긴 글을 입력할 때 간섭이 느껴지면 '끔'으로 두세요.",
        )

        duration = st.selectbox(
            "급등·급락 순위 기준",
            ["1d", "1w", "1mo", "3mo", "6mo", "1y"],
            format_func=lambda value: {
                "1d": "당일",
                "1w": "1주",
                "1mo": "1개월",
                "3mo": "3개월",
                "6mo": "6개월",
                "1y": "1년",
            }[value]
        )

        st.caption(
            "토스증권 TOP_GAINERS/TOP_LOSERS는 "
            "realtime 기간을 지원하지 않습니다."
        )

        st.markdown("**급등·급락 종목 범위**")

        st.checkbox(
            "국내 시총 100위 이내 종목만",
            key="uni_cap100",
            on_change=pick_universe,
            args=("uni_cap100",),
            help="시가총액 순위 기준 상위 100개(우선주·스팩 제외) 안에서 "
                 "당일 등락률 TOP 5를 뽑습니다. 시총 순위는 네이버 금융(실패 시 토스 계산)으로, "
                 "현재가·등락률은 토스 실시간 체결가로 계산합니다.",
        )

        st.checkbox(
            "국내 전체 종목",
            key="uni_all",
            on_change=pick_universe,
            args=("uni_all",),
            help="토스증권 등락률 순위 기준 국내 전체 종목에서 TOP 5를 뽑습니다.",
        )

        universe = (
            "cap100"
            if st.session_state.get("uni_cap100")
            else "all"
        )

        if st.button("서버 IP 확인"):
            try:
                v4 = requests.get(
                    "https://api.ipify.org", timeout=5
                ).text
            except Exception as e:
                v4 = f"실패: {e}"

            try:
                v6 = requests.get(
                    "https://api64.ipify.org", timeout=5
                ).text
            except Exception as e:
                v6 = f"실패: {e}"

            st.write("IPv4:", v4)
            st.write("api64 (IPv6 우선):", v6)

        if st.button("로그아웃"):
            st.session_state["pw_ok"] = False
            st.rerun()

    # 시총 100위 + 실시간 갱신이 켜져 있으면 그 주기로, 아니면 기존 자동 갱신 주기로 다시 그립니다.
    refresh_every = (
        live_every
        if (universe == "cap100" and live_every)
        else auto
    )

    @st.fragment(run_every=refresh_every if refresh_every else None)
    def body():

        st.markdown("### 시세 조회")
        with st.container(border=True):
            reset_col, fetch_col, info_col = st.columns([1.35, 1.35, 3.3], vertical_alignment="center")
            reset_clicked = reset_col.button(
                "수기 입력 초기화",
                use_container_width=True,
                help="직접 수정한 현재가와 등락률을 조회 데이터 기준으로 초기화합니다.",
            )
            fetch_clicked = fetch_col.button(
                "지금 시세 조회",
                icon=":material/refresh:",
                type="primary",
                use_container_width=True,
            )
            info_col.caption("시세·지수·환율 및 급등·급락 순위를 다시 불러옵니다.")

        if reset_clicked:
            for key in list(st.session_state.keys()):
                if "_price_" in key or "_pct_" in key or "_reason_" in key:
                    del st.session_state[key]

        stale = (
            bool(auto)
            and time.time() - st.session_state.get("fetched_ts", 0) >= auto
        )

        should_fetch = (
            fetch_clicked
            or "snapshot" not in st.session_state
            or st.session_state.get("duration") != duration
            or st.session_state.get("universe") != universe
            or stale
        )

        if should_fetch:
            try:
                with st.spinner("토스증권 시세 조회 중..."):
                    st.session_state["snapshot"] = fetch_snapshot(
                        duration,
                        universe,
                    )
                    # 시세를 새로 조회할 때 당일 데이터 기준 핵심 키워드도 갱신합니다.
                    st.session_state["keywords"] = generate_core_keywords(
                        st.session_state["snapshot"]
                    )
                    st.session_state["keywords_note"] = (
                        "시세 조회 데이터 기준 자동 생성 · 필요하면 직접 수정하세요."
                    )

                    st.session_state["duration"] = duration
                    st.session_state["universe"] = universe
                    st.session_state["fetched_ts"] = time.time()
                    st.session_state.pop("api_error", None)

            except Exception as error:
                st.session_state["api_error"] = str(error)
                st.error(f"시세 조회 실패: {error}")

                if "IP address not allowed" in str(error) or "HTTP 403" in str(error):
                    render_ip_help("ip_help_aft")
                    st.session_state["ip_help_just_shown"] = True

        snapshot = st.session_state.get("snapshot")

        ip_help_just_shown = st.session_state.pop("ip_help_just_shown", False)

        if not snapshot:
            api_error_text = str(st.session_state.get("api_error", ""))

            if (
                not ip_help_just_shown
                and ("IP address not allowed" in api_error_text or "HTTP 403" in api_error_text)
            ):
                render_ip_help("ip_help_aft2")

            st.info(
                "토스증권 API 인증·허용 IP·랭킹 응답을 확인해 주세요. "
                "허용 IP 오류라면 위 IP를 토스 허용 IP에 등록해 주세요."
            )
            return

        if st.session_state.get("api_error"):
            st.warning(
                f"최근 조회 오류: {st.session_state['api_error']}"
            )

        is_cap = snapshot.get("universe") == "cap100"

        # 실시간 모드: 방금 전체 조회를 했다면 이미 최신이므로 건너뜁니다.
        if is_cap and live_every and not should_fetch:
            try:
                refresh_live(snapshot)

            except Exception as error:
                st.warning(f"실시간 갱신 실패: {error}")

        if is_cap:
            render_feed_status()

        render_basis_status(snapshot)

        if st.session_state.get("company_news_error"):
            st.caption(
                "토스 종목 뉴스 조회 실패: "
                + st.session_state["company_news_error"]
            )

        if is_cap and not krx_regular_open():
            st.info(
                "지금은 KRX 정규장(평일 09:00~15:30) 시간이 아닙니다. "
                "장 시작 전에는 당일 등락률이 0%라 급등·급락 목록이 비어 있을 수 있습니다."
            )

        st.caption(
            f"{snapshot['date']} · "
            f"화면 조회 {snapshot['fetched_at']} · "
            f"랭킹 기준 {snapshot['ranking_at'] or '확인 불가'} · "
            + (
                "지수·환율: 토스증권 Open API / 시총 100위 종목: 시총 순위 네이버 금융(실패 시 토스 계산) · 전일 KRX 기준가 토스 상·하한가 역산 + 정규장 중 토스 실시간 체결가"
                if is_cap and snapshot.get("mode") != "public"
                else (
                    "지수·환율: 네이버·야후 / 시총 100위 종목: 네이버 금융 (공개 데이터 모드)"
                    if snapshot.get("mode") == "public"
                    else "토스증권 Open API"
                )
            )
        )

        if snapshot.get("note"):
            st.warning(snapshot["note"])

        st.markdown("### 시장 지표")
        render_public_status(snapshot)
        render_market_cards(snapshot)

        st.markdown("### 오늘의 급등·급락 종목")
        with st.container(border=True):
            render_stock_section(
                top_title("급등 특징주", len(snapshot["gainers"]), CAP_SUFFIX if is_cap else ""),
                snapshot["gainers"],
                "up",
                "🔺",
                "상승 이유",
                "show_up_reason",
                "급등 랭킹이 비어 있습니다. "
                "선택한 기간의 랭킹 데이터가 있는지 확인하세요.",
                snapshot.get("universe", "all"),
            )

        with st.container(border=True):
            render_stock_section(
                top_title("급락 특징주", len(snapshot["losers"]), CAP_SUFFIX if is_cap else ""),
                snapshot["losers"],
                "down",
                "🔻",
                "하락 이유",
                "show_down_reason",
                "급락 랭킹이 비어 있습니다. "
                "선택한 기간의 랭킹 데이터가 있는지 확인하세요.",
                snapshot.get("universe", "all"),
            )

        # 처음 한 번만 오늘 강했던 테마를 자동으로 채움 (이후 수기 수정 유지)
        if "themes_filled" not in st.session_state:
            st.session_state["themes_filled"] = True
            autofill_themes()

        with st.expander(
            "시황글 추가 내용 편집 · 이슈·뉴스·테마·체크포인트",
            expanded=False
        ):
            st.caption(
                "이슈별로 기사 링크를 넣고 [기사 불러오기] → [핵심 정리]를 누르면 "
                "'내용' 칸이 채워집니다. 기사 내용을 직접 붙여넣어도 됩니다. "
                + (
                    "요약 방식: AI"
                    if secret("ANTHROPIC_API_KEY")
                    else "요약 방식: 핵심 문장 자동 추출 (AI 요약은 ANTHROPIC_API_KEY 설정 시)"
                )
            )

            # 첫 화면에서만 자동 생성합니다. 이후에는 사용자의 수정 내용을 유지합니다.
            if "summary" not in st.session_state:
                st.session_state["summary"] = generate_market_summary(snapshot)
                render_token_top()

            issue_auto_col, issue_auto_opt = st.columns([2, 3], vertical_alignment="center")
            issue_auto_col.button(
                "이슈 자동 채우기 (토스 주요 뉴스 3건)",
                key="issue_auto_btn",
                type="primary",
                icon=":material/auto_awesome:",
                on_click=autofill_issues,
                use_container_width=True,
            )
            issue_auto_opt.checkbox("이미 쓴 칸도 덮어쓰기", key="issue_auto_overwrite")
            if st.session_state.get("issue_auto_note"):
                st.caption(st.session_state["issue_auto_note"])

            summary_btn_col, summary_note_col = st.columns([1.7, 5], vertical_alignment="center")
            summary_btn_col.button(
                "한 줄 요약 자동 생성 / 다시 생성",
                key="summary_generate_btn",
                on_click=autofill_summary,
                use_container_width=True,
            )
            if st.session_state.get("summary_note"):
                summary_note_col.caption(st.session_state["summary_note"])

            render_token_usage()          # ← 이 줄 추가

            st.text_area(
                "한 줄 요약",
                key="summary",
                height=90,
                help=(
                    "기사가 없어도 현재 산업·종목·지수 데이터로 생성됩니다. "
                    "기사 내용을 입력한 뒤 다시 생성하면 입력 기사까지 반영합니다. "
                    "필요하면 직접 수정할 수 있습니다."
                ),
            )

            summary_alts = st.session_state.get("summary_alts") or []

            if summary_alts:
                with st.expander("다른 헤드라인 후보 (마음에 들면 위 칸에 직접 붙여넣으세요)"):
                    for alt in summary_alts:
                        st.markdown(f"- {alt}")
            
            with st.expander("토스증권 주요 뉴스 불러오기", expanded=False):
                st.caption(
                    "토스증권 공개 대시보드 뉴스입니다. 개인화 추천 피드나 커뮤니티 댓글은 불러오지 않습니다. "
                    "뉴스 제목/링크를 이슈 입력칸으로 옮긴 뒤 기사 본문을 확인할 수 있습니다."
                )
                news_type_labels = {
                    "주요 뉴스": "ALL_HIGHLIGHT",
                    "최신 뉴스": "HOT",
                    "급등주 뉴스": "SOARING_STOCK",
                }
                news_type_label = st.selectbox(
                    "뉴스 분류",
                    list(news_type_labels.keys()),
                    index=0,
                    key="toss_news_type_label",
                )
                news_btn_col, news_note_col = st.columns([1.6, 5], vertical_alignment="center")
                news_btn_col.button(
                    "토스 뉴스 불러오기",
                    icon=":material/refresh:",
                    key="toss_news_fetch_btn",
                    on_click=load_toss_dashboard_news,
                    args=(news_type_labels[st.session_state.get("toss_news_type_label", "최신 뉴스")],),
                )
                toss_news_error = st.session_state.get("toss_dashboard_news_error", "")
                if toss_news_error:
                    st.error(f"토스 뉴스 조회 실패: {toss_news_error}")
                toss_news_items = st.session_state.get("toss_dashboard_news", []) or []
                if toss_news_items:
                    news_note_col.caption(f"{len(toss_news_items)}건 표시 · 조회 결과는 최대 3분간 캐시됩니다.")

                    for news_idx, news_item in enumerate(toss_news_items):
                        news_title = news_item.get("title", "")
                        metadata = " · ".join(
                            part for part in [news_item.get("source", ""), news_item.get("published", "")]
                            if part
                        )
                        st.markdown(f"**{news_idx + 1}. {news_title}**")
                        if metadata:
                            st.caption(metadata)
                        if news_item.get("summary"):
                            st.write(news_item["summary"][:280])
                        related = news_item.get("related_stocks") or []
                        related_names = []
                        for related_item in related:
                            if isinstance(related_item, dict):
                                related_name = related_item.get("name") or related_item.get("stockName") or related_item.get("symbol")
                                if related_name:
                                    related_names.append(str(related_name))
                            elif related_item:
                                related_names.append(str(related_item))
                        if related_names:
                            st.caption("관련 종목: " + " · ".join(related_names[:8]))
                        original_link = (
                            news_item.get("url")
                            or toss_news_detail(news_item.get("news_id", "")).get("link", "")
                        )

                        if original_link:
                            st.markdown(f"[기사 원문 열기]({original_link})")
                        elif news_item.get("news_id"):
                            st.caption("토스 뉴스 ID: " + news_item["news_id"] + " · API 응답에 기사 URL이 없어 직접 링크는 표시하지 않습니다.")
                        pick_cols = st.columns([1, 1, 1, 4])
                        for issue_num, pick_col in zip((1, 2, 3), pick_cols[:3]):
                            pick_col.button(
                                f"이슈 {issue_num}에 적용",
                                key=f"toss_news_{news_idx}_issue_{issue_num}",
                                on_click=use_toss_news_for_issue,
                                args=(issue_num, news_item),
                            )
                        st.divider()
                elif not toss_news_error:
                    st.caption("아직 조회된 뉴스가 없습니다. ‘토스 뉴스 불러오기’를 눌러 주세요.")

           # ---- 이슈 입력 카드 UI (뉴스 포커스 스타일) ----
            st.markdown(
                """
                <style>
                [class*="st-key-issue_card_"] {
                    background: var(--card);
                    border: 1px solid var(--line) !important;
                    border-radius: 16px !important;
                    overflow: hidden;
                    margin-bottom: .5rem;
                }
                .is-head {
                    margin: -1rem -1rem .9rem;
                    padding: .85rem 1.1rem;
                    background: var(--alt);
                    border-bottom: 1px solid var(--hair);
                    font-size: 1.05rem;
                    font-weight: 600;
                    color: var(--text);
                }
                .is-head span {
                    margin-left: .5rem;
                    font-size: .8rem;
                    font-weight: 500;
                    color: var(--muted);
                }
                .is-sub {
                    margin: .9rem 0 .2rem;
                    padding-top: .8rem;
                    border-top: 1px solid var(--hair);
                    font-size: .82rem;
                    font-weight: 600;
                    color: var(--muted);
                }
                </style>
                """,
                unsafe_allow_html=True,
            )

            issues = [
                (1, "🔺", "당일 상승률 상위 종목 흐름"),
                (2, "🔻", "당일 하락률 상위 종목 흐름"),
                (3, "➖", "시장 변동성 확인"),
            ]

            for i, direction, title in issues:
                st.session_state.setdefault(f"is{i}m", direction)
                st.session_state.setdefault(f"is{i}t", title)

                with st.container(border=True, key=f"issue_card_{i}"):
                    st.markdown(
                        f"<div class='is-head'>이슈 {i}"
                        "<span>제목 · 기사 · 요약 · 체크</span></div>",
                        unsafe_allow_html=True,
                    )

                    pk1, pk2, pk3 = st.columns([2.2, 2.2, 4], vertical_alignment="center")

                    pk1.button(
                        "이 칸만 다른 기사로",
                        icon=":material/autorenew:",
                        key=f"is{i}_refill_btn",
                        on_click=refill_one_issue,
                        args=(i,),
                        use_container_width=True,
                        help="다른 칸은 그대로 두고 이 이슈만 다른 토스 주요 뉴스로 다시 채웁니다.",
                    )

                    with pk2.popover(
                        "뉴스 목록에서 고르기",
                        icon=":material/list:",
                        use_container_width=True,
                    ):
                        st.button(
                            "목록 불러오기 / 새로고침",
                            key=f"is{i}_pick_load",
                            on_click=load_issue_pick_list,
                        )

                        if st.session_state.get("issue_pick_error"):
                            st.error(st.session_state["issue_pick_error"])

                        pick_items = st.session_state.get("issue_pick_items") or []

                        if not pick_items:
                            st.caption("[목록 불러오기]를 누르면 토스 주요 뉴스가 나옵니다.")

                        for idx, pick in enumerate(pick_items[:12]):
                            p1, p2 = st.columns([6, 1.4], vertical_alignment="center")
                            p1.markdown(f"**{idx + 1}.** {clean_title(pick.get('title', ''))}")

                            if pick.get("source") or pick.get("published"):
                                p1.caption(
                                    " · ".join(
                                        x for x in (pick.get("source"), pick.get("published")) if x
                                    )
                                )

                            p2.button(
                                "선택",
                                key=f"is{i}_pick_{idx}",
                                on_click=pick_issue_news,
                                args=(i, idx),
                            )

                    if st.session_state.get(f"is{i}_pick_note"):
                        pk3.caption(st.session_state[f"is{i}_pick_note"])

                    a, b, c = st.columns([1, 3, 3])

                    a.selectbox(
                        "방향",
                        ["🔺", "🔻", "➖"],
                        key=f"is{i}m",
                    )

                    b.text_area(
                        "제목",
                        key=f"is{i}t",
                        height=68,
                    )

                    c.text_area(
                        "관련 종목",
                        key=f"is{i}s",
                        height=68,
                    )

                    with st.expander(
                        "기사 링크 · 원문 (자동 채우기가 넣어 줘요. 직접 넣을 때만 여세요)",
                        expanded=not str(st.session_state.get(f"is{i}c", "")).strip(),
                    ):
                        l1, l2 = st.columns([5, 1.4], vertical_alignment="bottom")

                        l1.text_input(
                            "기사 링크",
                            key=f"is{i}link",
                            placeholder="https://...",
                        )

                        l2.button(
                            "기사 불러오기",
                            key=f"is{i}fetch",
                            on_click=load_article,
                            args=(i,),
                        )

                        st.text_area(
                            "기사 내용 (링크로 불러오거나 직접 붙여넣기)",
                            key=f"is{i}src",
                            height=110,
                        )

                    st.markdown(
                        "<div class='is-sub'>시황글에 들어갈 내용</div>",
                        unsafe_allow_html=True,
                    )

                    s1, s2 = st.columns([1.4, 5], vertical_alignment="center")

                    s1.button(
                        "핵심 정리",
                        key=f"is{i}sum",
                        on_click=summarize_issue,
                        args=(i,),
                    )

                    if st.session_state.get(f"is{i}note"):
                        s2.caption(st.session_state[f"is{i}note"])

                    st.text_area(
                        "내용",
                        key=f"is{i}c",
                        height=110,
                    )

                    st.text_area(
                        "체크",
                        key=f"is{i}k",
                        height=68,
                    )

            st.session_state.setdefault("themes", "AI 반도체 · 2차전지")

            t1, t2 = st.columns([1.6, 5], vertical_alignment="center")

            t1.button(
                "강한 테마 자동 불러오기",
                icon=":material/refresh:",
                key="themes_btn",
                on_click=autofill_themes,
            )

            if st.session_state.get("themes_note"):
                t2.caption(st.session_state["themes_note"])

            st.text_area(
                "강한 테마 (#태그를 띄어쓰기로 구분)",
                key="themes",
                height=68,
            )

            sector_items_for_ui = st.session_state.get("sector_items", []) or []
            sector_items_for_ui = sorted(
                sector_items_for_ui,
                key=lambda row: num(row.get("pct")) or 0,
                reverse=True,
            )
            if sector_items_for_ui:
                with st.expander("토스증권 산업별 주요 종목", expanded=False):
                    st.caption(
                        "토스증권 공개 산업 데이터 기준 · 대표 종목은 시가총액 내림차순 상위 최대 5개입니다. "
                        "데이터는 조회 시점의 스냅샷이며, 실시간 체결 오버레이와 다를 수 있습니다."
                    )
                    for sector_item in sector_items_for_ui[:5]:
                        stock_rows = sector_item.get("stocks", []) or []
                        stock_labels = []
                        for stock in stock_rows[:5]:
                            label = stock.get("name", "")
                            pct = stock.get("pct")
                            if pct is not None:
                                label += f" ({pct:+.2f}%)"
                            stock_labels.append(label)
                        if not stock_labels and sector_item.get("leading_stock"):
                            stock_labels = [sector_item["leading_stock"]]
                        if stock_labels:
                            st.markdown(
                                f"**{sector_item['name']} ({sector_item.get('pct', 0):+.2f}%)**  \n"
                                + " · ".join(stock_labels)
                            )
                        else:
                            st.markdown(
                                f"**{sector_item['name']} ({sector_item.get('pct', 0):+.2f}%)**  \n"
                                "주요 종목 데이터는 현재 확인되지 않았습니다."
                            )
                            if sector_item.get("stock_error"):
                                st.caption(f"종목 조회 응답: {sector_item['stock_error']}")
            else:
                st.caption(
                    "산업별 주요 종목은 ‘강한 테마 자동 불러오기’를 실행하면 함께 조회됩니다."
                )

            st.session_state.setdefault("checks", "")

            c1, c2 = st.columns([1.6, 5], vertical_alignment="center")

            c1.button(
                "다음 영업일 정보 넣기",
                icon=":material/refresh:",
                key="checks_btn",
                on_click=autofill_checks,
            )

            if st.session_state.get("checks_note"):
                c2.caption(st.session_state["checks_note"])

            st.text_area(
                "내일 체크 포인트 (줄바꿈 또는 /로 구분)",
                height=300,
                key="checks",
            )

            st.session_state.setdefault(
                "keywords", "#코스피 #코스닥 #급등주 #급락주 #주식시황"
            )
            keyword_col, keyword_note_col = st.columns([1.6, 5], vertical_alignment="center")
            if keyword_col.button("핵심 키워드 자동 생성", key="keywords_btn", icon=":material/refresh:"):
                st.session_state["keywords"] = generate_core_keywords(snapshot)
                st.session_state["keywords_note"] = (
                    "당일 강세 산업·급등/급락 종목·주요 이슈를 반영했습니다."
                )
            if st.session_state.get("keywords_note"):
                keyword_note_col.caption(st.session_state["keywords_note"])

            st.text_area(
                "핵심 키워드",
                key="keywords",
                height=68,
                help="당일 시장 데이터로 자동 생성한 뒤 직접 수정할 수 있습니다.",
            )

        st.subheader("시황글 미리보기")

        now_text = datetime.datetime.now(KST).strftime("%H:%M")

        markdown = build_markdown(snapshot, now_text)

        copy_buttons(build_markdown(snapshot, NOW_TOKEN))

        # ▼▼▼ 여기에 추가 (들여쓰기 공백 8칸) ▼▼▼
        save_col, archive_col, _spacer = st.columns([2.6, 1.8, 3.6], vertical_alignment="center")

        if save_col.button("오늘 오후 시황글 저장 (주간 정리용)", key="save_aft_btn", icon=":material/save:"):
            save_post("aft", markdown)
            st.toast("오후 시황글을 저장했습니다.", icon=":material/check:")
            st.session_state.pop("aft_archive", None)

        with archive_col:
            render_saved_aft_posts()
        # ▲▲▲ 여기까지 ▲▲▲

        with st.container(border=True, key="preview_container"):
            st.markdown(markdown)

        with st.expander("마크다운 원문 보기"):
            st.code(markdown, language="markdown")

    body()

# ===============================================================
# 네이버페이 증권 스타일 패치 (app.py에 붙여넣기) — 2단계로 끝납니다
#
# [1단계] 이 파일의 내용(이 주석 아래 전부)을 복사해서
#         app.py 맨 아래, 마지막 줄 `main()` 바로 위에 붙여넣기.
#         (파이썬은 같은 이름 함수를 나중에 정의하면 덮어쓰므로
#          기존 apply_label_style은 지울 필요 없습니다.)
#
# [2단계] app.py에서 Ctrl+F 로  주요 시장 지표  를 검색.
#         `st.markdown("### 📊 주요 시장 지표")` 줄부터
#         `st.markdown("### 오늘의 급등·급락 종목")` 줄 "바로 위"까지
#         (지표 박스 2개, 약 45줄)를 지우고 아래 두 줄로 교체:
#
#             st.markdown("### 시장 지표")
#             render_market_cards(snapshot)
#
#         들여쓰기는 주변 st.markdown 줄과 똑같이(공백 8칸) 맞추세요.
# ===============================================================


def apply_label_style(theme_mode="라이트"):
    """네이버페이 증권 느낌의 화이트 카드 UI. 상승=빨강, 하락=파랑(국내 증권 관례)."""

    dark = True  # 다크 화면 (라이트로 되돌리려면 False)

    if dark:
        page_bg, card_bg, card_alt = "#0F1011", "#161718", "#1E1F21"
        border, text, muted = "#343A44", "#F2F4F7", "#C9CED6"
        up, down = "#FF6B6B", "#5B9BFF"
        hair = "#222325"
    else:
        page_bg, card_bg, card_alt = "#FFFFFF", "#FFFFFF", "#F5F6F8"
        border, text, muted = "#E3E6EA", "#191F28", "#8B95A1"
        up, down = "#F04452", "#1B64DA"
        hair = "#EEF0F3"

    orig_text = "#F8FAFF" if dark else "#101B2D"  # 미리보기 원래 글자색

    green = "#03C75A"  # 네이버 그린: 포인트(주요 버튼·배지)에만 사용

    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;600;700&display=swap');

        :root {{
            --bg: {page_bg}; --card: {card_bg}; --alt: {card_alt};
            --line: {border}; --hair: {hair};
            --text: {text}; --muted: {muted};
            --up: {up}; --down: {down}; --green: {green};
            color-scheme: {'dark' if dark else 'light'};
        }}

        html, body, .stApp, [class*="st-"] {{
            font-family: 'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif;
        }}
        /* 화살표 등 아이콘은 아이콘 전용 글꼴을 유지해야 글자가 겹치지 않습니다 */
        [data-testid="stIconMaterial"],
        span[class*="material-symbols"],
        .material-icons {{
            font-family: "Material Symbols Rounded", "Material Symbols Outlined", "Material Icons" !important;
            font-weight: 400 !important;
            font-style: normal !important;
            letter-spacing: normal !important;
            text-transform: none !important;
            line-height: 1 !important;
        }}

        .stApp {{ background: var(--bg); color: var(--text); }}
        header[data-testid="stHeader"] {{ background: var(--bg); border-bottom: 1px solid var(--hair); }}
        .main .block-container {{
            max-width: 1240px;
            padding: 1.4rem clamp(1rem, 3vw, 2.4rem) 3rem;
        }}

        /* 글자 */
        .stMarkdown, .stMarkdown p, .stMarkdown li,
        [data-testid="stText"] {{
            color: var(--text) !important;
            font-size: .95rem !important;
            font-weight: 500 !important;
            line-height: 1.6 !important;
        }}
        [data-testid="stCaptionContainer"] p {{
            color: var(--muted) !important;
            font-size: .82rem !important;
            font-weight: 400 !important;
        }}
        h1 {{ font-size: 1.7rem !important; font-weight: 600 !important; letter-spacing: -.02em !important; color: var(--text) !important; }}
        h2 {{ font-size: 1.3rem !important; font-weight: 600 !important; letter-spacing: -.01em !important; color: var(--text) !important; }}
        h3 {{ font-size: 1.12rem !important; font-weight: 600 !important; letter-spacing: normal !important; color: var(--text) !important; margin: 1.5rem 0 .5rem !important; }}
        strong, b {{ color: var(--text) !important; font-weight: 600 !important; }}

        /* 카드: 테두리 있는 컨테이너·접이식 영역 */
        [data-testid="stVerticalBlockBorderWrapper"] {{
            background: var(--card);
            border: 1px solid var(--line) !important;
            border-radius: 16px !important;
        }}
        [data-testid="stExpander"] {{
            background: var(--card) !important;
            border: 1px solid var(--line) !important;
            border-radius: 16px !important;
            box-shadow: none !important;
        }}
        [data-testid="stExpander"] summary p {{ font-size: 1rem !important; font-weight: 600 !important; }}

        /* 입력창: 얇은 회색 테두리, 포커스 시 그린 */
        [data-testid="stWidgetLabel"] p, [data-testid="stCheckbox"] label p {{
            color: var(--muted) !important; font-size: .88rem !important; font-weight: 500 !important;
        }}
        [data-testid="stTextInput"] input,
        [data-testid="stTextArea"] textarea,
        [data-testid="stNumberInput"] input,
        [data-testid="stSelectbox"] div[data-baseweb="select"] > div {{
            background: var(--alt) !important;
            color: var(--text) !important;
            border: 1px solid transparent !important;
            border-radius: 10px !important;
            font-size: .93rem !important;
            font-weight: 500 !important;
        }}
        [data-testid="stTextInput"] input:focus,
        [data-testid="stTextArea"] textarea:focus {{
            border-color: var(--green) !important;
            box-shadow: none !important;
        }}

        /* 버튼: 기본은 흰 바탕 얇은 테두리, primary는 네이버 그린 */
        .stButton > button {{
            min-height: 2.5rem;
            border-radius: 10px;
            border: 1px solid var(--line);
            background: var(--card) !important;
            color: var(--text) !important;
            font-size: .9rem !important;
            font-weight: 600 !important;
            box-shadow: none;
            transition: border-color .15s ease, color .15s ease, background-color .15s ease;
        }}
        .stButton > button:focus-visible {{ outline: 2px solid var(--green); outline-offset: 2px; }}
        .stButton > button:hover {{ border-color: var(--green); color: var(--green) !important; }}
        .stButton > button[kind="primary"] {{
            background: var(--text) !important;
            border-color: var(--text);
            color: var(--bg) !important;
        }}
        .stButton > button[kind="primary"]:hover {{ filter: brightness(.9); color: var(--bg) !important; }}

        /* 상단 테마 토글: 작은 알약 */
        [data-testid="stRadio"] label {{
            background: var(--alt) !important;
            border: 0 !important;
            border-radius: 999px !important;
            padding: .2rem .8rem !important;
        }}
        [data-testid="stRadio"] label p {{ font-size: .82rem !important; font-weight: 600 !important; }}

        [data-testid="stSidebar"] {{ background: var(--card); border-right: 1px solid var(--hair); }}
        [data-testid="stAlert"] {{ border-radius: 12px; }}
        [data-testid="stTable"], [data-testid="stDataFrame"] {{ border-radius: 12px; }}

        /* ---------- 지수 카드 줄 (네이버 증권 상단) ---------- */
        .mk-row {{
            display: flex; gap: 10px; overflow-x: auto;
            padding: 2px 2px 8px; scrollbar-width: thin;
        }}
        .mk-card {{
            flex: 0 0 auto; min-width: 176px;
            background: var(--alt);
            border: 1.5px solid transparent;
            border-radius: 12px;
            padding: 12px 14px 12px;
        }}
        .mk-card.sel {{ background: var(--card); border-color: var(--muted); }}
        .mk-name {{ font-size: .8rem; font-weight: 600; color: var(--muted); }}
        .mk-name b {{ color: var(--text) !important; font-weight: 600 !important; margin-right: 6px; }}
        .mk-price {{
            margin-top: 8px; font-size: 1.45rem; font-weight: 600;
            letter-spacing: -.01em; color: var(--text); font-variant-numeric: tabular-nums;
        }}
        .mk-chg {{ margin-top: 4px; font-size: .8rem; font-weight: 600; font-variant-numeric: tabular-nums; }}
        .mk-up {{ color: var(--up); }}
        .mk-down {{ color: var(--down); }}
        .mk-flat {{ color: var(--muted); }}

        /* ---------- 시황글 미리보기: 기존 모습 그대로 유지 (네이버 스타일 적용 제외) ---------- */
        .st-key-preview_container {{
            background: transparent !important;
            border-radius: .5rem !important;
            border: 1px solid rgba(128, 128, 128, .3) !important;
        }}
        .st-key-preview_container,
        .st-key-preview_container * {{
            font-family: "Source Sans", "Source Sans Pro", sans-serif !important;
        }}
        .st-key-preview_container .stMarkdown,
        .st-key-preview_container .stMarkdown p,
        .st-key-preview_container .stMarkdown li,
        .st-key-preview_container .stMarkdown td,
        .st-key-preview_container .stMarkdown th,
        .st-key-preview_container strong,
        .st-key-preview_container b {{
            color: {orig_text} !important;
        }}
        .st-key-preview_container .stMarkdown p,
        .st-key-preview_container .stMarkdown li {{
            font-size: 1rem !important;
            font-weight: 400 !important;
            line-height: 1.5 !important;
        }}
        .st-key-preview_container .stMarkdown h1 {{
            color: {orig_text} !important;
            font-size: clamp(1.7rem, 2.4vw, 2.25rem) !important;
            font-weight: 800 !important;
            letter-spacing: -.045em !important;
            margin: 0 0 .5rem !important;
        }}
        .st-key-preview_container .stMarkdown h2,
        .st-key-preview_container .stMarkdown h3 {{
            color: {orig_text} !important;
            font-size: revert !important;
            font-weight: 750 !important;
            letter-spacing: normal !important;
        }}
        .st-key-preview_container strong,
        .st-key-preview_container b {{
            font-weight: 850 !important;
        }}

        @media (max-width: 760px) {{
            .main .block-container {{ padding: 1rem .8rem 2rem; }}
            .mk-card {{ min-width: 150px; }}
            .mk-price {{ font-size: 1.25rem; }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def index_card_html(label, status, price, pct, unit="", selected=False):
    """네이버 증권식 지수 카드 1장. 전일비는 현재가와 등락률로 계산합니다."""

    if price is None:
        price_text, chg_text, cls = "확인 불가", "", "mk-flat"
    else:
        price_text = f"{fmt(price)}{unit}"

        if pct is None:
            chg_text, cls = "등락률 확인 불가", "mk-flat"
        else:
            diff = price - price / (1 + pct / 100) if pct > -100 else 0
            sign = "▲" if pct > 0 else "▼" if pct < 0 else "−"
            cls = "mk-up" if pct > 0 else "mk-down" if pct < 0 else "mk-flat"
            chg_text = f"{sign} {abs(diff):,.2f}({pct:+.2f}%)"

    return (
        f"<div class='mk-card{' sel' if selected else ''}'>"
        f"<div class='mk-name'><b>{html.escape(label)}</b>{html.escape(status)}</div>"
        f"<div class='mk-price {cls}'>{price_text}</div>"
        f"<div class='mk-chg {cls}'>{chg_text}</div>"
        "</div>"
    )


def _age_label(fetched, allow_final=True):
    """(아이콘, 'N분 전' 문구). 마감 이후 값은 확정값으로 표시합니다."""

    if not fetched:
        return "⚪", "시점 확인 불가"

    age = max(0, time.time() - fetched)

    if allow_final and _market_final(fetched):
        return "🟢", f"마감 확정값 · {int(age // 60)}분 전 조회" if age >= 60 else "마감 확정값 · 방금 조회"

    if age < 60:
        return "🟢", f"{int(age)}초 전"

    minutes = int(age // 60)
    icon = "🟢" if minutes <= 5 else ("🟡" if minutes <= 15 else "🔴")

    return icon, f"{minutes}분 전"


def render_public_status(snapshot):
    """시황 페이지 전용: 값의 출처·시점·교차 확인 결과 (지면·글에는 들어가지 않습니다)."""

    indices = snapshot.get("indices", {})
    world = snapshot.get("global", {})

    with st.container(border=True):
        st.markdown(
            "**데이터 출처 · 시점 · 교차 확인**"
            + ("  (공개 데이터 모드)" if snapshot.get("mode") == "public" else "")
        )

        lines = []

        for key, label in (("kospi", "코스피"), ("kosdaq", "코스닥")):
            item = indices.get(key, {})

            if item.get("price") is None:
                lines.append(f"- 🔴 {label}: 값을 가져오지 못했습니다")
                continue

            icon, age = _age_label(item.get("fetched"))
            check = item.get("check")

            if check is None:
                check_text = "대조 불가"
            elif check["ok"]:
                check_text = f"✓ {check['with']}와 일치"
            else:
                check_text = f"⚠ {check['with']}와 {check['diff']:.2f}% 차이"

            lines.append(
                f"- {icon} {label} {fmt(item['price'])} · {item.get('source') or '-'} · {age} · {check_text}"
            )

        fx = world.get("usdkrw", {})

        if fx.get("price") is not None:
            icon, age = _age_label(fx.get("fetched"), allow_final=False)
            fx_check = fx.get("check")
            fx_text = (
                "" if not fx_check
                else (f" · ✓ {fx_check['with']}와 일치" if fx_check["ok"]
                      else f" · ⚠ {fx_check['with']}와 {fx_check['diff']:.2f}% 차이")
            )
            lines.append(f"- {icon} 원/달러 {fmt(fx['price'])} · {fx.get('source') or '-'} · {age}{fx_text}")

        shown = snapshot.get("gainers", []) + snapshot.get("losers", [])

        if shown:
            icon, age = _age_label(snapshot.get("cap_at"))
            checked = [s for s in shown if s.get("check")]
            bad = [s for s in checked if not s["check"]["ok"]]

            if not checked:
                check_text = "종목 대조 불가"
            elif not bad:
                check_text = f"✓ {len(checked)}종목 모두 야후와 일치"
            else:
                names = ", ".join(
                    f"{s['name']}({s['pct']:+.2f}% vs 야후 {s['check']['other']:+.2f}%)"
                    for s in bad[:5]
                )
                check_text = f"⚠ {len(bad)}종목 차이 — {names}"

            lines.append(
                f"- {icon} 급등·급락 TOP5 · 네이버 금융 · {age} · {check_text}"
            )

        st.markdown("\n".join(lines))

        st.caption(
            "5분 이내 🟢 · 5~15분 🟡 · 15분 초과 🔴. 정규장 중에는 야후 값이 지연될 수 있어 차이가 나면 "
            "증권사 앱과 한 번 더 확인하세요. 마감(15:30) 이후 값은 종가라 바뀌지 않습니다."
        )


def render_market_cards(snapshot):
    """코스피·코스닥·나스닥·S&P500·원/달러를 한 줄 카드로 표시."""

    indices = snapshot.get("indices", {})
    world = snapshot.get("global", {})

    open_now = krx_regular_open()

    cards = [
        index_card_html(
            "코스피", "장중" if open_now else "장마감",
            indices.get("kospi", {}).get("price"),
            indices.get("kospi", {}).get("pct"),
            selected=True,
        ),
        index_card_html(
            "코스닥", "장중" if open_now else "장마감",
            indices.get("kosdaq", {}).get("price"),
            indices.get("kosdaq", {}).get("pct"),
        ),
    ]

    for key, label, unit in GLOBAL_ITEMS:
        data = world.get(key, {})

        cards.append(
            index_card_html(label, "", data.get("price"), data.get("pct"), unit)
        )

    st.markdown(
        "<div class='mk-row'>" + "".join(cards) + "</div>",
        unsafe_allow_html=True,
    )

    if any(
        indices.get(k, {}).get("pct") is None for k in ("kospi", "kosdaq")
    ):
        st.caption("전일 종가를 확인할 수 없는 지수는 등락률을 표시하지 않았습니다.")
def toss_proxies():
    """토스 Open API 요청에만 쓰는 프록시 설정. 없으면 None(직접 연결)."""
 
    url = secret("TOSS_PROXY_URL").strip()
 
    if not url:
        return None
 
    return {"http": url, "https": url}
main()
