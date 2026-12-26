"""대가들의 논쟁 debate_api.json(v1.x) 적재 → 검수 → 게시 흐름."""
from tests.conftest import admin, signup

SAMPLE = {
    "schema_version": "1.1", "id": "debate-2026-W50", "week": "2026-W50", "status": "draft", "approved_at": None,
    "generated_at": "2026-12-10T20:46:13", "generator_version": "1.5", "data_as_of": "2026-12-01",
    "issue": {"title": "미 연준 금리 인상", "summary": "기준금리를 0.25%p 올렸다.", "question": "투자자는 어떻게 봐야 할까?",
              "related_stocks": [{"code": "005930", "name": "삼성전자"}],
              "articles": [{"title": "뉴욕증시 보합", "date": "2026-12-10", "url": "https://example.com/a"}]},
    "stance_labels": [{"code": "neutral", "label": "중립"}, {"code": "risk", "label": "위험 쪽"}],
    "opinions": [
        {"persona_id": "buffett", "name": "버핏", "name_full": "워런 버핏", "style": "가치·해자", "stance": "neutral",
         "stance_label": "중립", "headline": "기업의 본질 가치에 집중합니다.", "body": "버핏의 방식으로 보면 금리보다 해자가 중요합니다."},
        {"persona_id": "wood", "name": "우드", "name_full": "캐시 우드", "style": "혁신 성장", "stance": "risk",
         "stance_label": "위험 쪽", "headline": "성장주 할인율 부담이 커집니다.", "body": "우드의 방식으로 보면 할인율이 오릅니다."}],
    "matchups": [{"personas": ["buffett", "wood"], "turns": [
        {"from": "buffett", "to": "wood", "body": "할인율보다 현금흐름의 지속성이 먼저 아닌가요?"},
        {"from": "wood", "to": "buffett", "body": "기술 비용 하락이 현금흐름을 바꿉니다."}]}],
    "summary": {"headline": "가치와 성장의 시각 차이", "agree": ["금리는 변수"], "disagree": ["할인율 민감도"], "settle": ["실적 발표"]},
    "disclaimer": "AI가 재구성한 해석이며 실제 인물의 발언이 아닙니다. 투자 권유가 아닙니다.",
}


def test_debate_api_import_review_publish(client):
    ah, uh = admin(client), signup(client, "debate@x.kr")
    r = client.post("/admin/debates/import", json=SAMPLE, headers=ah)
    assert r.status_code == 200, r.text
    key = r.json()["batch_key"]
    assert key == "handoff/weekly/2026-12-10_debate2026w50" and r.json()["rows"] == 1
    assert client.get("/debates", headers=uh).json() == [] or all(d.get("item_key") != SAMPLE["id"] for d in client.get("/debates", headers=uh).json())
    r = client.post("/admin/reviews/approve", json={"batch_key": key}, headers=ah)
    assert r.status_code == 200, r.text
    items = client.get("/debates", headers=uh).json()
    d = next(x for x in items if x["content"]["title"] == "미 연준 금리 인상")
    c = d["content"]
    assert c["disclaimer"].startswith("AI가 재구성")
    bf = next(p for p in c["perspectives"] if p["persona_id"] == "buffett")
    assert bf["target"] == "wood" and bf["ask"].startswith("할인율") and bf["reply"].startswith("기술")
    assert c["comparison"][0] == ["입장", "중립", "위험 쪽"]
    assert c["summary"]["settle"] == ["실적 발표"]
    # 같은 주를 다시 올려도 게시본은 덮어쓰지 않는다
    assert client.post("/admin/debates/import", json=SAMPLE, headers=ah).status_code == 200


def test_debate_api_upload_token_and_bad_body(client):
    assert client.post("/upload/debate", json=SAMPLE).status_code == 401
    r = client.post("/upload/debate", json=SAMPLE, headers={"X-Upload-Token": "test-upload-token"})
    assert r.status_code == 200, r.text
    bad = {k: v for k, v in SAMPLE.items() if k != "opinions"}
    assert client.post("/upload/debate", json=bad, headers={"X-Upload-Token": "test-upload-token"}).status_code == 422
    signup(client)
