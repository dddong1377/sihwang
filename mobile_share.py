"""카드 이미지·지면 이미지 화면에서 공통으로 쓰는 모바일 대응 조각.

이미지를 그리는 코드(크기·글꼴·내용)는 PC와 완전히 같고, '받는 방법'만 기기에 맞춥니다.
- PC: 만들자마자 자동으로 내려받기 (기존과 같음)
- 모바일(터치 기기): 자동 내려받기는 막히는 경우가 많아 하지 않고,
  '사진·파일로 저장/공유' 버튼(기기의 공유 시트 → 사진에 저장)과 이미지 길게 눌러 저장을 안내
"""

SHARE_JS = r"""
const TOUCH = (window.matchMedia && matchMedia('(pointer:coarse)').matches) || /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '');
function showActions(box, items, extras) {
  // items: [{name, blob}] 이미지, extras: [{label, blob, name}] 추가 내려받기(ZIP 등)
  box.innerHTML = '';
  const row = document.createElement('div'); row.className = 'acts';
  const files = items.map(i => new File([i.blob], i.name, {type: 'image/png'}));
  const canShare = !!(navigator.canShare && navigator.share && navigator.canShare({files}));
  if (canShare) {
    const b = document.createElement('button'); b.className = 'primary';
    b.textContent = '📤 사진·파일로 저장 (공유)' + (files.length > 1 ? ' · ' + files.length + '장' : '');
    b.onclick = async () => { try { await navigator.share({files}); } catch (e) { if (!e || e.name !== 'AbortError') alert('공유를 열지 못했습니다. 이미지를 길게 눌러 저장해 주세요.'); } };
    row.appendChild(b);
  }
  (extras || []).forEach(x => {
    const b = document.createElement('button'); b.textContent = x.label; b.onclick = () => download(x.blob, x.name); row.appendChild(b);
  });
  box.appendChild(row);
  if (TOUCH) {
    const h = document.createElement('div'); h.className = 'hint';
    h.textContent = canShare ? '위 버튼을 누르고 "이미지 저장"을 고르거나, 아래 이미지를 길게 눌러 저장하세요.' : '아래 이미지를 길게 눌러 "사진에 저장"을 고르세요.';
    box.appendChild(h);
  }
}
"""

# 버튼·미리보기 스타일 (터치 기기에서는 손가락으로 누르기 편하게 크게)
MOBILE_CSS = """
.acts{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}
.acts button.primary{background:#ff6a00;color:#fff;border:0;border-radius:8px;font-weight:700}
.hint{margin-top:6px;font-size:13px;color:#555}
@media (pointer:coarse),(max-width:640px){
  .bar button,.acts button{min-height:46px;font-size:16px;padding:10px 14px;border-radius:10px}
  .bar{gap:10px}
  #status,#statusp{width:100%;font-size:14px}
}
"""
