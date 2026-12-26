"""성향 진단 유사도 (AI 아님, 코사인 유사도). 앱도 같은 식으로 계산해 오프라인에서 결과를 보여 준다.

사용자 벡터 = 선택한 보기 vector 들의 합. 유사도 = (cos + 1) / 2 → 0~1.
"""
import math


def user_vector(items: list[dict], answers: list[int]) -> list[float]:
    if len(answers) != len(items):
        raise ValueError(f"문항 {len(items)}개에 답 {len(answers)}개")
    dim = len(items[0]["options"][0]["vector"])
    v = [0.0] * dim
    for it, a in zip(items, answers):
        opts = it["options"]
        if not 0 <= a < len(opts):
            raise ValueError(f"{it.get('id')}번 문항 보기 범위 밖: {a}")
        for i, x in enumerate(opts[a]["vector"]):
            v[i] += x
    return v


def cosine(a: list[float], b: list[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def similarity(items: list[dict], answers: list[int], personas: dict[str, list[float]]) -> dict[str, float]:
    u = user_vector(items, answers)
    return {pid: round((cosine(u, vec) + 1) / 2, 4) for pid, vec in personas.items()}
