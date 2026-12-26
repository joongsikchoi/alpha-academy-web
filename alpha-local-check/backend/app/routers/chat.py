"""투자자 탐구 챗봇 API. 챗봇이 꺼져 있으면 503으로 이유를 알려 준다(app/services/persona_chat.py)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..deps import current_user
from ..models import AppUser
from ..services import persona_chat

router = APIRouter(prefix="/chat", tags=["chat"])


class AskIn(BaseModel):
    persona_id: str
    question: str = Field(min_length=1, max_length=500)
    session_id: str = Field("default", min_length=1, max_length=40)


@router.get("/status")
def chat_status():
    return persona_chat.status()


@router.post("")
def chat_ask(body: AskIn, u: AppUser = Depends(current_user)):
    try:
        return persona_chat.ask(u.id, body.persona_id, body.question.strip(), body.session_id)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except persona_chat.ChatBusy as e:
        raise HTTPException(429, str(e))
    except persona_chat.ChatUnavailable as e:
        raise HTTPException(503, str(e))


@router.delete("/{session_id}", status_code=204)
def chat_reset(session_id: str, u: AppUser = Depends(current_user)):
    persona_chat.reset(u.id, session_id)
