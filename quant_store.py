"""퀀트 모의 계좌 저장소: 시황글·대결과 같은 Gist(GIST_TOKEN / GIST_ID)에 별도 파일(mtnw_quant.json)로 보관합니다.
Gist를 쓸 수 없으면 서버 임시 폴더에 저장합니다(앱 재시작 시 사라질 수 있음)."""

import json
import os
import tempfile

import requests

import arena_store as base

QUANT_FILE = "mtnw_quant.json"
LOCAL_FILE = os.path.join(tempfile.gettempdir(), QUANT_FILE)
MAX_TRADES = 400
MAX_EQUITY = 1500


def _norm(data):
    if not isinstance(data, dict) or not isinstance(data.get("accounts"), dict):
        return {"accounts": {}}

    return data


def _read_gist():
    response = requests.get(base._url(), headers=base._headers(), timeout=8)
    response.raise_for_status()
    file = response.json().get("files", {}).get(QUANT_FILE)

    if not file or not file.get("content", "").strip():
        return {}

    return json.loads(file["content"])


def _write_gist(data):
    response = requests.patch(
        base._url(), headers=base._headers(), timeout=8,
        json={"files": {QUANT_FILE: {"content": json.dumps(data, ensure_ascii=False)}}},
    )
    response.raise_for_status()


def _read_local():
    try:
        with open(LOCAL_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _write_local(data):
    temp = LOCAL_FILE + ".tmp"

    try:
        with open(temp, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False))

        os.replace(temp, LOCAL_FILE)
    except Exception:
        pass


def storage_kind():
    return "Gist(영구 저장)" if base._gist_ready() else "서버 임시 폴더(재시작 시 사라질 수 있음)"


def load():
    if base._gist_ready():
        try:
            return _norm(_read_gist())
        except Exception:
            pass

    return _norm(_read_local())


def save(data):
    for account in data["accounts"].values():
        account["trades"] = account.get("trades", [])[-MAX_TRADES:]
        account["equity"] = account.get("equity", [])[-MAX_EQUITY:]

    _write_local(data)

    if base._gist_ready():
        _write_gist(data)


def update(mutator):
    data = load()
    result = mutator(data)
    save(data)

    return result
