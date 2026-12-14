"""접근성 보강 CSS. araseo 점검에서 나온 공통 문제(작은 글씨, 흐린 보조 글자, 작은 터치 영역, 포커스 표시, 가로 넘침)만 다룹니다."""

CSS = """
<style>
:focus-visible{outline:2px solid #ffb27a !important;outline-offset:2px}
html{-webkit-text-size-adjust:100%}
.stApp [data-testid="stCaptionContainer"],.stApp [data-testid="stCaptionContainer"] *{font-size:max(12px,.8rem) !important;color:#b8aaa0 !important}
.stApp label p,.stApp [data-testid="stWidgetLabel"] p{font-size:max(13px,.85rem) !important}
.stApp [data-testid="stMarkdownContainer"] img,.stApp [data-testid="stMarkdownContainer"] table{max-width:100%}
.stApp [data-testid="stMarkdownContainer"] table{display:block;overflow-x:auto}
@media (max-width:720px){
  .stApp button,.stApp [role="tab"],.stApp [data-baseweb="radio"] label{min-height:44px}
  .stApp [data-baseweb="radio"] label{padding-top:6px;padding-bottom:6px}
  .stApp input,.stApp textarea{min-height:44px;font-size:16px !important}
}
@media (prefers-reduced-motion:reduce){*{animation-duration:.01ms !important;transition-duration:.01ms !important;scroll-behavior:auto !important}}
</style>
"""
