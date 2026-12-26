"""사용자 응답 변환. AI 결과는 payload(사용자용)만 내보내고 admin_payload는 절대 넣지 않는다."""
import re

from .models import AiContent, Persona
from .policy import DISCLAIMER

_TAG = re.compile(r"\[\s*(사실|추론)[^\[\]]*\]")
_BARE = re.compile(r"(?m)^\s*-\s*(사실|추론)\s*·\s*[^:\n]{1,60}:\s*")  # 대괄호 없이 "- 사실 · W-C1: …" 로 적힌 것


def clean_tags(v):
    """근거 표시의 내부 코드를 지운다: [사실 · W-C1] → [사실]. 원본은 DB와 관리자 검수 화면에 그대로 남는다."""
    if isinstance(v, str):
        return _BARE.sub(r"[\1] ", _TAG.sub(r"[\1]", v))
    if isinstance(v, list):
        return [clean_tags(x) for x in v]
    if isinstance(v, dict):
        return {k: clean_tags(x) for k, x in v.items()}
    return v


def ai_user(c: AiContent) -> dict:
    return {"id": c.id, "kind": c.kind, "persona_id": c.persona_id, "code": c.code, "item_key": c.item_key,
            "as_of": c.as_of.isoformat(), "content": clean_tags(c.payload),
            "published_at": c.published_at.isoformat() + "Z" if c.published_at else None}


def persona_out(p: Persona, full: bool = False) -> dict:
    d = {"id": p.id, "name": p.name, "track": p.track, "org": p.org, "tagline": p.tagline,
         "image_key": p.image_key, "card_image_key": p.card_image_key, "sort_order": p.sort_order}
    if full:
        d |= {"bio": p.bio, "philosophy": p.philosophy, "data_note": p.data_note,
              "profile_vector": p.profile_vector, "learning_path": p.learning_path}
    return d


def with_disclaimer(d: dict) -> dict:
    return {**d, "disclaimer": DISCLAIMER}
