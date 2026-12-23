"""이벤트·공지 이미지를 720×960 카드에 맞춰 주는 도구.

- 이미지를 넣으면 '안 잘리고 전부 보이게' 카드 크기(720×960) 안에 들어가도록 줄여 줍니다.
  (자르기 없음 · 늘리기 없음 · 글자나 그림을 건드리지 않고 비율 그대로 축소/확대만 합니다.
   남는 여백은 같은 이미지를 흐리게 깔아 채웁니다. 여백 색은 바꿀 수 있어요.)
- 만든 카드는 목록에 저장돼 나중에 다시 받을 수 있고, 카드 이미지 ZIP에 함께 넣을 수도 있습니다.
- 홈페이지 링크에서 이미지 후보를 찾아 오는 기능도 있습니다(페이지가 스크립트로 그려지면 못 찾을 수 있어요).
"""

import base64
import hashlib
import threading
import uuid
import io
import json
import os
import re
import tempfile
import time
import zipfile
from urllib.parse import urljoin

import requests
import streamlit as st
from PIL import Image, ImageFilter, ImageOps

CARD_W, CARD_H = 720, 960

LINK_PRESETS = {
    "이벤트 목록": "https://www.mtnw.co.kr/community/event",
    "분기베스트": "https://www.mtnw.co.kr/honor/quarter",
    "반기베스트": "https://www.mtnw.co.kr/honor/half",
    "연간베스트": "https://www.mtnw.co.kr/honor/year",
    "HINT베스트": "https://www.mtnw.co.kr/honor/hint",
    "직접 입력": "",
}

LOCAL_FILE = os.path.join(tempfile.gettempdir(), "mtnw_event_cards.json")
MAX_STORE_BYTES = 700_000  # 저장 한 장 최대 크기(넘으면 JPEG로 저장)
MAX_KEEP = 40


# ---------------------------------------------------------------
# 1. 카드 크기에 맞추기 (안 자르고 전부 보이게)
# ---------------------------------------------------------------

def fit_to_card(data, bg_mode="여백 없이", width=CARD_W, height=CARD_H):
    """이미지 바이트 → (카드 PNG 바이트, 설명 문자열).

    비율을 유지한 채 카드 안에 '전부' 들어가도록 줄이거나 키워 가운데 놓습니다."""

    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img)

    if getattr(img, "is_animated", False):
        img.seek(0)  # GIF 등은 첫 장면만 사용

    img = img.convert("RGBA")
    src_w, src_h = img.size

    scale = min(width / src_w, height / src_h)
    new_w = max(1, min(width, round(src_w * scale)))
    new_h = max(1, min(height, round(src_h * scale)))

    resample = Image.LANCZOS
    resized = img.resize((new_w, new_h), resample)

    NOMARGIN = "여백 없이"

    if bg_mode == NOMARGIN:
        # 카드(캔버스)를 이미지 크기에 딱 맞춥니다. 위·아래·옆 어디에도 여백이 없습니다.
        flat = Image.new("RGB", (new_w, new_h), (255, 255, 255))
        flat.paste(resized, (0, 0), resized)
        out = io.BytesIO()
        flat.save(out, "PNG")
        return out.getvalue(), (
            f"원본 {src_w}×{src_h} → {new_w}×{new_h} "
            f"({scale * 100:.0f}%{' 확대' if scale > 1 else ' 축소' if scale < 1 else ''}), "
            "여백 없음 · 잘린 부분 없음"
        )

    if bg_mode == "흰색":
        canvas = Image.new("RGB", (width, height), (255, 255, 255))
    elif bg_mode == "검정":
        canvas = Image.new("RGB", (width, height), (0, 0, 0))
    else:
        # 같은 이미지를 꽉 채워 깔고 흐리게 + 살짝 어둡게 (본문 이미지는 그대로 위에 얹음)
        base = ImageOps.fit(img.convert("RGB"), (width, height), Image.BILINEAR)
        base = base.resize((width // 6, height // 6), Image.BILINEAR)
        base = base.filter(ImageFilter.GaussianBlur(3)).resize((width, height), Image.BICUBIC)
        canvas = Image.blend(base, Image.new("RGB", (width, height), (0, 0, 0)), 0.35)

    left = (width - new_w) // 2
    top = (height - new_h) // 2
    canvas.paste(resized, (left, top), resized)

    out = io.BytesIO()
    canvas.save(out, "PNG")

    note = (
        f"원본 {src_w}×{src_h} → 카드 안 {new_w}×{new_h} "
        f"({scale * 100:.0f}%{' 확대' if scale > 1 else ' 축소' if scale < 1 else ''}), "
        "잘린 부분 없음"
    )

    return out.getvalue(), note


AI_MODE = "AI로 위아래 이어 그리기 (720×960)"
AI_PROMPT = (
    "This is a 720x960 canvas. The sharp rectangular banner in the middle is an ORIGINAL image; "
    "the flat gray areas around it are empty. Fill ONLY the gray areas by naturally extending the "
    "banner's own artwork: continue the background colors, gradients, lighting and patterns, and "
    "continue any subject that is cut off at the banner edge (for example a person's body or clothes "
    "keep going) in the same style. Do NOT change, redraw, move, resize or crop the banner itself. "
    "Do NOT add any new text, logos, watermarks, numbers or extra objects. "
    "Output the whole 720x960 image with no gray left."
)


RECOMPOSE_MODE = "AI로 세로형 재구성 (720×960)"
RECOMPOSE_PROMPT = (
    "Re-layout this horizontal event banner into a VERTICAL poster with a 3:4 aspect ratio (portrait), "
    "filling the whole frame with no empty margins. Keep EVERY element of the original: every piece of text "
    "exactly as written (same Korean characters, numbers, dates and small legal notice text, nothing added, "
    "nothing removed, nothing misspelled), the same person with the same face and outfit, all badges, icons, "
    "gift box, coins, vouchers, buttons and decorations, and the same colors and visual style. "
    "Rearrange and resize them so they fit a portrait layout (for example title and text on top, person in the "
    "middle, benefit badges at the bottom). Do not invent new text or new objects."
)


def ai_recompose(data, width=CARD_W, height=CARD_H):
    """원본 이미지를 AI가 세로형(3:4)으로 다시 배치해 720×960으로 만듭니다. → (PNG 바이트, 설명)

    ※ 새로 그려지는 방식이라 글자·인물이 원본과 달라질 수 있어 결과를 꼭 확인해야 합니다."""

    key = _secret("GEMINI_API_KEY") or _secret("GOOGLE_API_KEY")

    if not key:
        raise RuntimeError("Secrets에 GEMINI_API_KEY가 없어요.")

    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))

    if getattr(img, "is_animated", False):
        img.seek(0)

    img = img.convert("RGB")

    from google import genai
    from google.genai import types

    model = _secret("GEMINI_IMAGE_MODEL") or "gemini-2.5-flash-image"
    client = genai.Client(api_key=key)
    response = client.models.generate_content(
        model=model,
        contents=[RECOMPOSE_PROMPT, img],
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE", "TEXT"],
            image_config=types.ImageConfig(aspect_ratio="3:4"),
        ),
    )

    generated = None

    for cand in getattr(response, "candidates", None) or []:
        for part in getattr(getattr(cand, "content", None), "parts", None) or []:
            inline = getattr(part, "inline_data", None)

            if inline is not None and getattr(inline, "data", None):
                generated = Image.open(io.BytesIO(inline.data)).convert("RGB")
                break

        if generated is not None:
            break

    if generated is None:
        raise RuntimeError("AI가 이미지를 돌려주지 않았어요. 다시 시도해 주세요.")

    if abs(generated.width / generated.height - width / height) > 0.03:
        raise RuntimeError(f"AI 결과 비율({generated.width}×{generated.height})이 3:4가 아니라 쓰지 않았어요.")

    out = io.BytesIO()
    generated.resize((width, height), Image.LANCZOS).save(out, "PNG")

    return out.getvalue(), f"AI({model})가 세로형으로 다시 배치 · 글자·그림이 원본과 다를 수 있으니 꼭 확인하세요"


def ai_extend(data, width=CARD_W, height=CARD_H):
    """원본은 한 픽셀도 바꾸지 않고, 남는 위아래(또는 좌우)만 AI가 그림을 이어 그려 720×960을 채웁니다.
    → (카드 PNG 바이트, 설명)"""

    key = _secret("GEMINI_API_KEY") or _secret("GOOGLE_API_KEY")

    if not key:
        raise RuntimeError("Secrets에 GEMINI_API_KEY가 없어요. 넣으면 AI 이어 그리기를 쓸 수 있어요.")

    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))

    if getattr(img, "is_animated", False):
        img.seek(0)

    img = img.convert("RGBA")
    src_w, src_h = img.size
    scale = min(width / src_w, height / src_h)
    new_w, new_h = max(1, min(width, round(src_w * scale))), max(1, min(height, round(src_h * scale)))
    left, top = (width - new_w) // 2, (height - new_h) // 2

    flat = Image.new("RGB", (new_w, new_h), (255, 255, 255))
    flat.paste(img.resize((new_w, new_h), Image.LANCZOS), (0, 0), img.resize((new_w, new_h), Image.LANCZOS))

    if new_w == width and new_h == height:
        out = io.BytesIO()
        flat.save(out, "PNG")
        return out.getvalue(), "이미 720×960 비율이라 그대로 썼어요"

    canvas = Image.new("RGB", (width, height), (128, 128, 128))
    canvas.paste(flat, (left, top))

    from google import genai
    from google.genai import types

    model = _secret("GEMINI_IMAGE_MODEL") or "gemini-2.5-flash-image"
    client = genai.Client(api_key=key)
    response = client.models.generate_content(
        model=model,
        contents=[AI_PROMPT, canvas],
        config=types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"]),
    )

    generated = None

    for cand in getattr(response, "candidates", None) or []:
        for part in getattr(getattr(cand, "content", None), "parts", None) or []:
            inline = getattr(part, "inline_data", None)

            if inline is not None and getattr(inline, "data", None):
                generated = Image.open(io.BytesIO(inline.data)).convert("RGB")
                break

        if generated is not None:
            break

    if generated is None:
        raise RuntimeError("AI가 이미지를 돌려주지 않았어요. 잠시 뒤 다시 시도하거나 다른 방식을 써 주세요.")

    if abs(generated.width / generated.height - width / height) > 0.03:
        raise RuntimeError(f"AI 결과 비율({generated.width}×{generated.height})이 카드와 달라 쓰지 않았어요.")

    generated = generated.resize((width, height), Image.LANCZOS)
    generated.paste(flat, (left, top))  # 원본 부분은 원래 픽셀 그대로 되돌려 덮어씀

    out = io.BytesIO()
    generated.save(out, "PNG")

    return out.getvalue(), (
        f"원본 {src_w}×{src_h} → {new_w}×{new_h}로 가운데에 그대로 두고, "
        f"나머지를 AI({model})가 이어 그려 720×960으로 맞춤"
    )


CF_MODE = "무료 AI 이어 그리기 (Cloudflare · 품질 낮을 수 있음)"
CF_PROMPT = (
    "This image is a banner placed on a taller canvas. Fill ONLY the flat gray areas above and below by "
    "naturally extending the banner's own artwork: continue the background colors, gradients and lighting, "
    "and continue the person's body and clothes downward in the same style. Do not change, move or crop the "
    "banner itself. Do not add any text, letters, numbers, logos or new objects. No gray should remain."
)
CF_NEGATIVE = "text, letters, watermark, logo, border, frame, blurry, deformed, extra people, seams"


def cf_extend(data, width=CARD_W, height=CARD_H):
    """Cloudflare Workers AI(무료 한도)의 인페인팅 모델로 남는 위아래를 이어 그립니다.
    원본은 그대로 가운데에 두고, 생성 뒤 원본 픽셀을 다시 덮어씁니다. → (PNG 바이트, 설명)"""

    account = _secret("CLOUDFLARE_ACCOUNT_ID")
    token = _secret("CLOUDFLARE_API_TOKEN")

    missing = [n for n, v in (("CLOUDFLARE_ACCOUNT_ID", account), ("CLOUDFLARE_API_TOKEN", token)) if not v]

    if missing:
        raise RuntimeError(
            "Secrets에서 못 찾은 항목: " + ", ".join(missing) + ". "
            "이름 철자, 값이 \"따옴표\"로 감싸졌는지, [제목] 줄 아래가 아닌 맨 위쪽에 넣었는지, "
            "Save 뒤 앱이 다시 시작됐는지 확인해 주세요."
        )

    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))

    if getattr(img, "is_animated", False):
        img.seek(0)

    img = img.convert("RGBA")
    src_w, src_h = img.size
    scale = min(width / src_w, height / src_h)
    new_w, new_h = max(1, min(width, round(src_w * scale))), max(1, min(height, round(src_h * scale)))
    left, top = (width - new_w) // 2, (height - new_h) // 2

    big = img.resize((new_w, new_h), Image.LANCZOS)
    flat = Image.new("RGB", (new_w, new_h), (255, 255, 255))
    flat.paste(big, (0, 0), big)

    if new_w == width and new_h == height:
        out = io.BytesIO()
        flat.save(out, "PNG")
        return out.getvalue(), "이미 720×960 비율이라 그대로 썼어요"

    # 입력 이미지는 512×512보다 작아야 해서 3:4 작업 캔버스(384×512)에 회색 여백과 함께 넣음
    ww, hh = 384, 512
    k = ww / width
    work = Image.new("RGB", (ww, hh), (128, 128, 128))
    work.paste(flat.resize((max(1, round(new_w * k)), max(1, round(new_h * k))), Image.LANCZOS),
               (round(left * k), round(top * k)))

    buf = io.BytesIO()
    work.save(buf, "PNG")

    model = _secret("CLOUDFLARE_IMAGE_MODEL") or "@cf/black-forest-labs/flux-2-klein-9b"
    response = requests.post(
        f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}",
        headers={"Authorization": f"Bearer {token}"},
        files={"input_image_0": ("input.png", buf.getvalue(), "image/png")},
        data={"prompt": CF_PROMPT, "width": "576", "height": "768"},
        timeout=120,
    )

    if response.status_code != 200:
        raise RuntimeError(f"Cloudflare 응답 오류 {response.status_code}: {response.text[:200]}")

    if response.headers.get("content-type", "").startswith("image"):
        raw = response.content
    else:
        try:
            body = response.json()
            b64 = (body.get("result") or body).get("image")
            raw = base64.b64decode(b64)
        except Exception:
            raise RuntimeError(f"Cloudflare 응답을 해석하지 못했어요: {response.text[:200]}")

    generated = Image.open(io.BytesIO(raw)).convert("RGB")

    if abs(generated.width / generated.height - width / height) > 0.03:
        raise RuntimeError(f"결과 비율({generated.width}×{generated.height})이 카드와 달라 쓰지 않았어요.")

    generated = generated.resize((width, height), Image.LANCZOS)
    generated.paste(flat, (left, top))

    out = io.BytesIO()
    generated.save(out, "PNG")

    return out.getvalue(), (
        f"원본 {src_w}×{src_h} → {new_w}×{new_h}로 가운데에 그대로 두고 나머지를 "
        "Cloudflare 무료 AI(FLUX.2 klein)가 이어 그림 · 이음새·품질은 직접 확인 필요"
    )


CF_RECOMPOSE_MODE = "무료 AI 세로형 재구성 (Cloudflare · 실험)"


def cf_recompose(data, width=CARD_W, height=CARD_H):
    """Cloudflare 무료 AI(FLUX.2 klein)가 가로 배너를 세로 구도로 다시 배치합니다. → (PNG 바이트, 설명)

    ※ 입력 이미지가 512 미만으로 줄어들어 작은 글자는 깨질 수 있어요. 결과를 꼭 확인하세요."""

    account = _secret("CLOUDFLARE_ACCOUNT_ID")
    token = _secret("CLOUDFLARE_API_TOKEN")
    missing = [n for n, v in (("CLOUDFLARE_ACCOUNT_ID", account), ("CLOUDFLARE_API_TOKEN", token)) if not v]

    if missing:
        raise RuntimeError("Secrets에서 못 찾은 항목: " + ", ".join(missing))

    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))

    if getattr(img, "is_animated", False):
        img.seek(0)

    img = img.convert("RGB")
    k = 504 / max(img.size)  # 입력은 512×512보다 작아야 함
    small = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    buf = io.BytesIO()
    small.save(buf, "PNG")

    model = _secret("CLOUDFLARE_IMAGE_MODEL") or "@cf/black-forest-labs/flux-2-klein-9b"
    response = requests.post(
        f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}",
        headers={"Authorization": f"Bearer {token}"},
        files={"input_image_0": ("input.png", buf.getvalue(), "image/png")},
        data={"prompt": RECOMPOSE_PROMPT, "width": "576", "height": "768"},
        timeout=120,
    )

    if response.status_code != 200:
        raise RuntimeError(f"Cloudflare 응답 오류 {response.status_code}: {response.text[:200]}")

    if response.headers.get("content-type", "").startswith("image"):
        raw = response.content
    else:
        try:
            body = response.json()
            raw = base64.b64decode((body.get("result") or body).get("image"))
        except Exception:
            raise RuntimeError(f"Cloudflare 응답을 해석하지 못했어요: {response.text[:200]}")

    generated = Image.open(io.BytesIO(raw)).convert("RGB")

    if abs(generated.width / generated.height - width / height) > 0.03:
        raise RuntimeError(f"결과 비율({generated.width}×{generated.height})이 3:4가 아니라 쓰지 않았어요.")

    out = io.BytesIO()
    generated.resize((width, height), Image.LANCZOS).save(out, "PNG")

    return out.getvalue(), "Cloudflare 무료 AI(FLUX.2 klein)가 세로형으로 다시 배치 · 글자·인물이 원본과 다를 수 있어 꼭 확인하세요"


def stack_items(item_ids, bg_mode="흰색"):
    """저장된 카드 여러 장을 한 장의 720×960에 위아래로 쌓습니다. 원본은 그대로(비율 유지)."""

    items = _items()
    images = []

    for item_id in item_ids:
        im = Image.open(io.BytesIO(_item_bytes(items[item_id]))).convert("RGB")
        images.append(im)

    # 가로 720에 맞추고, 합친 높이가 960을 넘으면 전체를 같은 비율로 줄임
    scaled = [im.resize((CARD_W, max(1, round(im.height * CARD_W / im.width))), Image.LANCZOS) for im in images]
    total = sum(s.height for s in scaled)
    gap_min = 12 * (len(scaled) + 1)

    if total + gap_min > CARD_H:
        k = (CARD_H - gap_min) / total
        scaled = [s.resize((max(1, round(s.width * k)), max(1, round(s.height * k))), Image.LANCZOS) for s in scaled]
        total = sum(s.height for s in scaled)

    if bg_mode == "검정":
        canvas = Image.new("RGB", (CARD_W, CARD_H), (0, 0, 0))
    elif bg_mode == "흐린 배경":
        base = ImageOps.fit(images[0], (CARD_W, CARD_H), Image.BILINEAR)
        base = base.resize((CARD_W // 6, CARD_H // 6), Image.BILINEAR).filter(ImageFilter.GaussianBlur(3)).resize((CARD_W, CARD_H), Image.BICUBIC)
        canvas = Image.blend(base, Image.new("RGB", (CARD_W, CARD_H), (0, 0, 0)), 0.35)
    else:
        canvas = Image.new("RGB", (CARD_W, CARD_H), (255, 255, 255))

    gap = (CARD_H - total) // (len(scaled) + 1)
    y = gap

    for s in scaled:
        canvas.paste(s, ((CARD_W - s.width) // 2, y))
        y += s.height + gap

    out = io.BytesIO()
    canvas.save(out, "PNG")

    return out.getvalue(), f"{len(scaled)}장을 한 카드에 위아래로 쌓음 (각 장 비율 그대로, 간격 {gap}px)"


def add_stack(item_ids, bg_mode):
    png, note = stack_items(item_ids, bg_mode)
    blob, mime = _compact(png)
    items = _items()
    name = "합본_" + "+".join(items[i].get("name", i)[:8] for i in item_ids)
    new_id = hashlib.sha1((",".join(item_ids) + bg_mode).encode()).hexdigest()[:10]

    _save_item(new_id, {
        "name": name, "created": time.time(), "mime": mime, "note": note,
        "b64": base64.b64encode(blob).decode("ascii"),
    })

    return new_id, note


def _compact(png_bytes):
    """저장용: PNG가 너무 크면 고화질 JPEG로. → (바이트, mime)"""

    if len(png_bytes) <= MAX_STORE_BYTES:
        return png_bytes, "image/png"

    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")

    for quality in (95, 92, 88, 82):
        out = io.BytesIO()
        img.save(out, "JPEG", quality=quality, subsampling=0)

        if out.tell() <= MAX_STORE_BYTES:
            break

    return out.getvalue(), "image/jpeg"


# ---------------------------------------------------------------
# 2. 저장 목록 (EVENT_GIST_ID가 있으면 GitHub Gist, 없으면 서버 임시 파일)
# ---------------------------------------------------------------

def _secret(key):
    """Secrets에서 값을 찾습니다. 최상위 → [표 제목] 안쪽 → 대소문자 무시 → 환경변수 순서."""

    def find(mapping, depth=0):
        try:
            for k in list(mapping.keys()):
                if str(k).strip().upper() == key.upper():
                    return mapping[k]
            if depth < 3:
                for k in list(mapping.keys()):
                    v = mapping[k]
                    if hasattr(v, "keys"):
                        got = find(v, depth + 1)
                        if got:
                            return got
        except Exception:
            pass
        return None

    value = None

    try:
        value = find(st.secrets)
    except Exception:
        value = None

    return str(value or os.getenv(key, "")).strip().strip('"').strip("'")


def _gist_ready():
    return bool(_secret("GIST_TOKEN") and _secret("EVENT_GIST_ID"))


def _gist_headers():
    return {
        "Authorization": f"Bearer {_secret('GIST_TOKEN')}",
        "Accept": "application/vnd.github+json",
    }


def _gist_url():
    return f"https://api.github.com/gists/{_secret('EVENT_GIST_ID')}"


def _load_all():
    """{id: {name, created, mime, b64}}"""

    if _gist_ready():
        try:
            response = requests.get(_gist_url(), headers=_gist_headers(), timeout=10)
            response.raise_for_status()
            items = {}

            for fname, file in response.json().get("files", {}).items():
                if not fname.startswith("evt_"):
                    continue

                content = file.get("content", "")

                if file.get("truncated") and file.get("raw_url"):
                    content = requests.get(file["raw_url"], timeout=15).text

                try:
                    items[fname[4:-5]] = json.loads(content)
                except Exception:
                    continue

            return items

        except Exception as error:
            st.session_state["evt_store_error"] = f"Gist 읽기 실패: {error}"

    try:
        with open(LOCAL_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_local(items):
    try:
        with open(LOCAL_FILE, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False)
    except Exception:
        pass


def _save_item(item_id, item):
    items = st.session_state.get("evt_items")

    if items is None:
        items = _load_all()

    items[item_id] = item

    # 오래된 것부터 정리
    for old in sorted(items, key=lambda k: items[k].get("created", 0))[:-MAX_KEEP]:
        items.pop(old, None)

        if _gist_ready():
            try:
                requests.patch(_gist_url(), headers=_gist_headers(),
                               json={"files": {f"evt_{old}.json": None}}, timeout=10)
            except Exception:
                pass

    st.session_state["evt_items"] = items
    _write_local(items)

    if _gist_ready():
        response = requests.patch(
            _gist_url(),
            headers=_gist_headers(),
            json={"files": {f"evt_{item_id}.json": {"content": json.dumps(item, ensure_ascii=False)}}},
            timeout=20,
        )
        response.raise_for_status()


def _delete_item(item_id):
    items = st.session_state.get("evt_items") or _load_all()
    items.pop(item_id, None)
    st.session_state["evt_items"] = items
    _write_local(items)

    if _gist_ready():
        try:
            requests.patch(_gist_url(), headers=_gist_headers(),
                           json={"files": {f"evt_{item_id}.json": None}}, timeout=10)
        except Exception:
            pass


def _items():
    if "evt_items" not in st.session_state:
        st.session_state["evt_items"] = _load_all()

    return st.session_state["evt_items"]


def generate_card(data, bg_mode):
    """이미지를 720×960 카드 PNG로 만듭니다(화면 요소를 쓰지 않아 백그라운드에서 돌릴 수 있어요). → (PNG 바이트, 설명)"""

    if bg_mode == CF_RECOMPOSE_MODE:
        png, note = cf_recompose(data)
    elif bg_mode == CF_MODE:
        png, note = cf_extend(data)
    elif bg_mode in (AI_MODE, RECOMPOSE_MODE):
        try:
            png, note = (ai_recompose if bg_mode == RECOMPOSE_MODE else ai_extend)(data)
        except Exception as error:
            text = str(error)

            if any(w in text for w in ("RESOURCE_EXHAUSTED", "402", "429", "credits", "quota")):
                raise RuntimeError(
                    "Gemini 크레딧(또는 사용 한도)이 다 떨어졌어요. "
                    "AI Studio(aistudio.google.com)에서 결제·충전을 하거나 다른 키를 Secrets의 GEMINI_API_KEY에 넣어 주세요. "
                    "그동안은 '여백 없이'나 '흐린 배경'으로 만들 수 있어요."
                ) from error

            raise
    else:
        png, note = fit_to_card(data, bg_mode)

    return png, note


def store_card(data, name, bg_mode, png, note):
    """만들어진 카드를 저장 목록에 넣습니다. → (id, 설명)"""

    blob, mime = _compact(png)
    item_id = hashlib.sha1(data + bg_mode.encode()).hexdigest()[:10]

    _save_item(item_id, {
        "name": name,
        "created": time.time(),
        "mime": mime,
        "note": note,
        "b64": base64.b64encode(blob).decode("ascii"),
    })

    return item_id, note


def add_image(data, name, bg_mode):
    """이미지를 카드에 맞춰 목록에 저장하고 (id, 설명)을 돌려줍니다."""

    png, note = generate_card(data, bg_mode)
    return store_card(data, name, bg_mode, png, note)


# 오래 걸리는 AI 작업은 백그라운드 스레드에서 돌립니다. (화면이 자동으로 다시 그려져도 끊기지 않게)
_JOBS = {}
_JOB_LOCK = threading.Lock()


def _start_job(data, bg_mode):
    job_id = uuid.uuid4().hex[:10]
    job = {"status": "running", "t0": time.time()}
    _JOBS[job_id] = job

    def run():
        with _JOB_LOCK:  # 한 번에 하나씩 (무료 한도·속도 제한 보호)
            try:
                job["png"], job["note"] = generate_card(data, bg_mode)
                job["status"] = "done"
            except Exception as error:
                job["err"] = str(error)[:200] or error.__class__.__name__
                job["status"] = "error"

    threading.Thread(target=run, daemon=True).start()

    # 오래된 기록 정리
    for old in [k for k, v in _JOBS.items() if time.time() - v["t0"] > 3600]:
        _JOBS.pop(old, None)

    return job_id


def _render_jobs(key):
    """처리 중/완료 상태를 보여 주고, 끝난 카드는 저장합니다. 모두 끝나면 업로드창을 비웁니다."""

    jobs = st.session_state.get(f"{key}_jobs", [])
    msgs = st.session_state.setdefault(f"{key}_msgs", [])
    running = False

    for j in list(jobs):
        job = _JOBS.get(j["id"])

        if job is None:
            msgs.append(("err", f"{j['file']}: 처리 상태를 잃어버렸어요(앱이 재시작됐을 수 있어요). 다시 올려 주세요."))
            jobs.remove(j)
        elif job["status"] == "running":
            running = True
            st.info(f"⏳ {j['file']} — 카드에 맞추는 중... {int(time.time() - job['t0'])}초 (AI 방식은 20~40초 걸릴 수 있어요)")
        elif job["status"] == "done":
            try:
                item_id, note = store_card(j["data"], j["name"], j["mode"], job["png"], job["note"])
                sel = st.session_state.setdefault(f"{key}_sel", [])

                if item_id not in sel:
                    sel.append(item_id)

                st.session_state[f"{key}_use_{item_id}"] = True  # 이미 목록에 있던 카드여도 ZIP 포함 체크를 켭니다

                msgs.append(("ok", f"{j['file']}: 저장했어요 · {note}"))
            except Exception as error:
                msgs.append(("err", f"{j['file']}: 저장 실패 — {str(error)[:150]}"))

            _JOBS.pop(j["id"], None)
            jobs.remove(j)
        else:
            msgs.append(("err", f"{j['file']}: 처리 실패 — {job.get('err', '')}"))
            _JOBS.pop(j["id"], None)
            jobs.remove(j)

    if not running and st.session_state.get(f"{key}_busy"):
        # 모두 끝남 → 업로드창 비우기(새 위젯으로 교체) + 같은 파일 다시 올릴 수 있게 표시 지우기
        st.session_state[f"{key}_busy"] = False
        st.session_state[f"{key}_upn"] = st.session_state.get(f"{key}_upn", 0) + 1

        for m in st.session_state.pop(f"{key}_markers", []):
            st.session_state.pop(m, None)

        st.rerun()

    for kind, text in msgs:
        (st.success if kind == "ok" else st.error)(text)


def _item_bytes(item):
    return base64.b64decode(item["b64"])


def _ext(item):
    return "png" if item.get("mime") == "image/png" else "jpg"


# ---------------------------------------------------------------
# 3. 홈페이지 링크에서 이미지 후보 찾기
# ---------------------------------------------------------------

_IMG_RE = re.compile(
    r"""(?:src|data-src|data-original|content|href|url\()\s*=?\s*["']?\(?([^"'\s)>]+?\.(?:png|jpe?g|webp|gif)(?:\?[^"'\s)>]*)?)""",
    re.IGNORECASE,
)
_SKIP = ("logo", "icon", "ico-", "ico_", "sprite", "favicon", "btn_", "arrow", "blank", "ogimage", "banner_top")


def find_images(url):
    """페이지 HTML에서 이미지 주소 후보를 찾습니다. → (후보 목록, 안내 문구)"""

    try:
        response = requests.get(
            url, timeout=12,
            headers={"User-Agent": "Mozilla/5.0 (compatible; MTNW-card/1.0)", "Accept-Language": "ko"},
        )
        response.raise_for_status()
        response.encoding = response.apparent_encoding or response.encoding
        html_text = response.text
    except Exception as error:
        return [], f"페이지를 열지 못했어요: {str(error)[:150]}"

    found, seen = [], set()

    for match in _IMG_RE.finditer(html_text):
        raw = match.group(1).replace("\\/", "/").replace("&amp;", "&")
        full = urljoin(response.url, raw)
        lowered = full.lower()

        if full in seen or any(word in lowered for word in _SKIP):
            continue

        seen.add(full)
        found.append(full)

    if not found:
        return [], (
            "이 페이지 원본에서는 이미지 주소를 찾지 못했어요. "
            "이벤트 목록이 스크립트로 나중에 그려지는 페이지일 수 있어요. "
            "그럴 땐 이미지를 직접 올려 주세요."
        )

    return found[:30], f"이미지 후보 {len(found[:30])}개를 찾았어요. 맞는 것만 골라 주세요."


@st.cache_data(ttl=600, show_spinner=False)
def _download(url):
    response = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    return response.content


# ---------------------------------------------------------------
# 4. 화면
# ---------------------------------------------------------------

@st.fragment
def _panel_ui(key):
    """패널 화면. 독립된 구역(fragment)이라, 이 안에서 버튼·선택을 눌러도 바깥 화면(시세 갱신 등)을 다시 실행하지 않고 바로 처리돼요."""

    with st.expander("🎟️ 이벤트·공지 카드 추가 (이미지를 넣으면 720×960에 맞춰 줘요)", expanded=False):
        st.caption(
            "여백 없이: 가로 720(세로형은 세로 960)에 맞추고 나머지는 비율대로 정해져 위·아래·옆 여백이 없어요. "
            "무료 AI 이어 그리기: Cloudflare 무료 한도로 원본은 그대로 두고 남는 곳만 이어 그려요(CLOUDFLARE_ACCOUNT_ID·CLOUDFLARE_API_TOKEN 필요, 품질 낮을 수 있음). "
            "AI 세로형 재구성: 이미지를 세로 카드에 맞게 다시 배치해 720×960으로 만들어요(원본과 달라질 수 있어 확인 필요). "
            "AI 이어 그리기: 원본은 그대로 두고 남는 곳만 AI가 그림을 이어 그려 720×960을 꽉 채워요(GEMINI_API_KEY 필요). "
            "흐린 배경·흰색·검정: 720×960 카드 크기를 고정하고 남는 곳만 채웁니다. "
            "어느 쪽이든 내용은 자르거나 바꾸지 않아요."
        )

        bg_mode = st.radio(
            "맞추는 방식",
            ["여백 없이", CF_MODE, RECOMPOSE_MODE, AI_MODE, "흐린 배경", "흰색", "검정"],
            horizontal=True,
            key=f"{key}_bg",
        )

        tab_up, tab_link, tab_list = st.tabs(["이미지 올리기", "홈페이지 링크에서 찾기", "저장 목록"])

        with tab_up:
            files = st.file_uploader(
                "이벤트 이미지 (여러 장 가능)",
                type=["png", "jpg", "jpeg", "webp", "gif"],
                accept_multiple_files=True,
                key=f"{key}_up_{st.session_state.get(f'{key}_upn', 0)}",
            )

            busy = bool(st.session_state.get(f"{key}_busy"))
            n_files = len(files or [])

            go = st.button(
                f"카드 만들기 ({n_files}장)" if n_files else "카드 만들기 (이미지를 먼저 올려 주세요)",
                key=f"{key}_go",
                type="primary",
                disabled=(n_files == 0 or busy),
                help="올린 이미지를 위에서 고른 '맞추는 방식'으로 720×960 카드로 만들어 저장 목록에 넣어요.",
            )

            if go:
                st.session_state[f"{key}_msgs"] = []  # 지난 안내는 지웁니다
                slow = bg_mode in (CF_MODE, CF_RECOMPOSE_MODE, AI_MODE, RECOMPOSE_MODE)
                quick_done = False

                for file in files or []:
                    data = file.getvalue()
                    marker = f"{key}_done_{hashlib.sha1(data).hexdigest()[:8]}_{bg_mode}"

                    if marker in st.session_state:
                        continue

                    if not slow:
                        # 금방 끝나는 방식은 바로 처리합니다.
                        try:
                            item_id, note = add_image(data, os.path.splitext(file.name)[0], bg_mode)
                            sel = st.session_state.setdefault(f"{key}_sel", [])

                            if item_id not in sel:
                                sel.append(item_id)

                            st.session_state[f"{key}_use_{item_id}"] = True
                            st.session_state[f"{key}_msgs"].append(("ok", f"{file.name}: 저장했어요 · {note}"))
                        except Exception as error:
                            st.session_state[f"{key}_msgs"].append(("err", f"{file.name}: 처리 실패 — {str(error)[:150]}"))

                        quick_done = True
                        continue

                    job_id = _start_job(data, bg_mode)
                    st.session_state[marker] = job_id
                    st.session_state.setdefault(f"{key}_markers", []).append(marker)
                    st.session_state.setdefault(f"{key}_jobs", []).append({
                        "id": job_id, "file": file.name, "name": os.path.splitext(file.name)[0],
                        "data": data, "mode": bg_mode,
                    })
                    st.session_state[f"{key}_busy"] = True

                if quick_done and not st.session_state.get(f"{key}_busy"):
                    st.session_state[f"{key}_upn"] = st.session_state.get(f"{key}_upn", 0) + 1  # 업로드창 비우기
                    st.rerun()

            st.caption(
                f"진행 상태: 올린 파일 {n_files}장 · 처리 중 {len(st.session_state.get(f'{key}_jobs', []))}건 · "
                f"저장 목록 {len(_items())}장"
            )

            if st.session_state.get(f"{key}_jobs") or st.session_state.get(f"{key}_msgs"):
                if any(_JOBS.get(j["id"], {}).get("status") == "running" for j in st.session_state.get(f"{key}_jobs", [])):
                    @st.fragment(run_every=2)
                    def _poll_jobs():
                        _render_jobs(key)

                    _poll_jobs()
                else:
                    _render_jobs(key)

        with tab_link:
            preset = st.selectbox("페이지", list(LINK_PRESETS), key=f"{key}_preset")
            url = st.text_input(
                "주소",
                value=LINK_PRESETS[preset],
                key=f"{key}_url_{preset}",
                help="분기·반기·연간 베스트 주소는 시기마다 바뀌니, 필요하면 직접 붙여넣으세요.",
            )

            if st.button("이미지 후보 찾기", key=f"{key}_find") and url.strip():
                with st.spinner("페이지에서 이미지 찾는 중..."):
                    cands, msg = find_images(url.strip())
                st.session_state[f"{key}_cands"] = cands
                st.session_state[f"{key}_cands_msg"] = msg

            if st.session_state.get(f"{key}_cands_msg"):
                st.caption(st.session_state[f"{key}_cands_msg"])

            for idx, cand in enumerate(st.session_state.get(f"{key}_cands", [])):
                c1, c2 = st.columns([1, 3], vertical_alignment="center")

                try:
                    c1.image(_download(cand), use_container_width=True)
                except Exception:
                    c1.caption("미리보기 실패")

                c2.caption(cand)

                if c2.button("이 이미지로 카드 만들기", key=f"{key}_cand_{idx}"):
                    try:
                        item_id, note = add_image(_download(cand), cand.rsplit("/", 1)[-1].split("?")[0].rsplit(".", 1)[0], bg_mode)
                        st.session_state.setdefault(f"{key}_sel", [])
                        if item_id not in st.session_state[f"{key}_sel"]:
                            st.session_state[f"{key}_sel"].append(item_id)
                        st.success(f"저장했어요 · {note}")
                    except Exception as error:
                        st.error(f"실패: {str(error)[:150]}")

        items = _items()

        with tab_list:
            if st.session_state.get("evt_store_error"):
                st.warning(st.session_state["evt_store_error"])

            if not _gist_ready():
                st.caption(
                    "⚠️ 지금은 서버 임시 저장이라 앱이 재시작되면 목록이 사라질 수 있어요. "
                    "계속 보관하려면 Secrets에 EVENT_GIST_ID(이벤트 전용 비공개 Gist)를 넣어 주세요."
                )

            if not items:
                st.caption("저장된 카드가 없어요.")

            order = sorted(items, key=lambda k: items[k].get("created", 0), reverse=True)
            selected = st.session_state.setdefault(f"{key}_sel", [])

            for item_id in order:
                item = items[item_id]
                c1, c2 = st.columns([1, 3], vertical_alignment="center")
                c1.image(_item_bytes(item), use_container_width=True)
                day = time.strftime("%Y-%m-%d", time.localtime(item.get("created", 0)))
                c2.markdown(f"**{item.get('name', '')}** · {day}")
                c2.caption(item.get("note", ""))

                b1, b2, b3 = c2.columns(3)
                b1.download_button(
                    "받기",
                    _item_bytes(item),
                    file_name=f"{item.get('name', 'event')}_카드.{_ext(item)}",
                    mime=item.get("mime", "image/png"),
                    key=f"{key}_dl_{item_id}",
                )

                use = b2.checkbox("ZIP에 포함", value=item_id in selected, key=f"{key}_use_{item_id}")

                if use and item_id not in selected:
                    selected.append(item_id)
                    st.rerun()  # 바깥 카드 이미지 ZIP에도 바로 반영
                elif not use and item_id in selected:
                    selected.remove(item_id)
                    st.rerun()

                if b3.button("삭제", key=f"{key}_del_{item_id}"):
                    _delete_item(item_id)
                    if item_id in selected:
                        selected.remove(item_id)
                    st.rerun()

            if len(order) >= 2:
                st.markdown("**한 카드에 쌓기** (가로형 이벤트 2~3장을 720×960 한 장에)")
                labels = {i: f"{items[i].get('name', i)} ({time.strftime('%m-%d', time.localtime(items[i].get('created', 0)))})" for i in order}
                pick = st.multiselect("합칠 카드 (2~3장)", order, format_func=lambda i: labels[i],
                                      max_selections=3, key=f"{key}_stack_pick")
                stack_bg = st.radio("간격 색", ["흰색", "검정", "흐린 배경"], horizontal=True, key=f"{key}_stack_bg")

                if st.button("합쳐서 저장", key=f"{key}_stack_btn", disabled=len(pick) < 2):
                    try:
                        new_id, note = add_stack(pick, stack_bg)
                        st.session_state.setdefault(f"{key}_sel", []).append(new_id)
                        st.success(f"합본을 저장했어요 · {note}")
                        st.rerun()
                    except Exception as error:
                        st.error(f"합치기 실패: {str(error)[:150]}")

            if len(order) > 1:
                buf = io.BytesIO()

                with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
                    for item_id in order:
                        item = items[item_id]
                        z.writestr(f"{item.get('name', item_id)}_카드.{_ext(item)}", _item_bytes(item))

                st.download_button("📦 저장된 카드 전체 ZIP 받기", buf.getvalue(),
                                   file_name="이벤트카드_전체.zip", key=f"{key}_dlall")

        selected = [s for s in st.session_state.get(f"{key}_sel", []) if s in items]
        st.session_state[f"{key}_sel"] = selected

        if selected:
            st.info(f"카드 이미지 ZIP에 이벤트 카드 {len(selected)}장이 함께 들어가요. (목록 탭에서 바꿀 수 있어요)")



def event_cards_panel(key="evt"):
    """카드 이미지 만들기 위에 놓는 패널. 카드 이미지 ZIP에 함께 넣을 목록을 돌려줍니다.

    돌려주는 값: [{"name": 파일명, "data_url": "data:image/..;base64,.."}, ...]"""

    _panel_ui(key)

    items = _items()
    extras = []

    for n, item_id in enumerate(st.session_state.get(f"{key}_sel", []), start=1):
        item = items.get(item_id)

        if not item:
            continue

        extras.append({
            "name": f"이벤트{n:02d}_{re.sub(r'[^0-9A-Za-z가-힣_-]+', '-', item.get('name', 'event'))[:20]}.{_ext(item)}",
            "data_url": f"data:{item.get('mime', 'image/png')};base64,{item['b64']}",
        })

    return extras
