"""검색 서비스 경로의 예외와 오류 코드(결정 024). 향후 API는 code를 그대로 응답 오류 코드로 쓴다."""
from __future__ import annotations


class RagServiceError(Exception):
    code = "RAG_ERROR"

    def __init__(self, message: str, code: str | None = None, **detail):
        super().__init__(message)
        if code:
            self.code = code
        self.detail = detail

    def to_dict(self) -> dict:
        return {"code": self.code, "message": str(self), "detail": self.detail}


class UnknownPersonaError(RagServiceError, KeyError):
    code = "UNKNOWN_PERSONA"

    def __str__(self) -> str:          # KeyError는 메시지를 따옴표로 감싸므로 Exception 방식으로 되돌림
        return Exception.__str__(self)


class PersonaDisabledError(RagServiceError):
    code = "PERSONA_DISABLED"


class InvalidQueryError(RagServiceError, ValueError):
    code = "INVALID_QUERY"           # 세부: EMPTY_QUERY, QUERY_TOO_LONG


class ActiveVersionError(RagServiceError, ValueError):
    code = "ACTIVE_VERSION_ERROR"    # 세부: ACTIVE_CONFIG_MISSING, ACTIVE_VERSION_MISSING, INDEX_NOT_FOUND, INDEX_MISMATCH, MODEL_REVISION_MISMATCH
