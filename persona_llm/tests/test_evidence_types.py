"""결정 026: 근거 구조화 필드(info_type·source·date_info·attribution_info·verification·evidence_kind) 단위 테스트."""
import json
import unittest

from retrieval import evidence_types as ET
from retrieval.context import Evidence, build_context


from tests._devdata import needs  # noqa: E402

def _row(doc_id="d1", speaker="buffett", doc_type="shareholder_letter"):
    return {"chunk_id": f"{doc_id}:c1", "doc_id": doc_id, "title": "T", "doc_type": doc_type, "fiscal_year": 2000,
            "speaker": speaker, "text": f"{doc_id} 본문 내용은 서로 다릅니다", "char_start": 0, "char_end": 2, "extract_hash": "h"}


def _pkg(rows, meta, persona="buffett"):
    return build_context("질문", {"results": [{"row": r, "rank": i, "rerank_score": 0.5} for i, r in enumerate(rows, 1)]},
                         persona, doc_meta=meta)


class InfoTypeTest(unittest.TestCase):
    def test_rule_table(self):
        self.assertEqual(ET.info_type("self", "essay"), "investor_statement")
        self.assertEqual(ET.info_type("institution", "report"), "institutional_view")
        self.assertEqual(ET.info_type("other_person", "shareholder_letter"), "other_person_statement")
        self.assertEqual(ET.info_type("self", "regulatory_filing"), "regulatory_filing")      # 문서 형식 우선
        self.assertEqual(ET.info_type(None, None), "unknown")
        self.assertEqual(set(ET.INFO_TYPE_BY_ATTRIBUTION.values()) | set(ET.INFO_TYPE_BY_DOC_TYPE.values()),
                         set(ET.INFO_TYPES))
        self.assertEqual(ET.EVIDENCE_KINDS[0], "primary")


class DateInfoTest(unittest.TestCase):
    def test_available_and_period_separated_verified_only(self):
        dm = {"dates": [
            {"value": "2021-03-01", "kind": "original_published", "source": "official_web", "status": "verified"},
            {"value": "1999", "kind": "covers_period", "source": "body_text", "status": "verified"},
            {"value": "2020-01-01", "kind": "written", "source": "body_text", "status": "verified"},
            {"value": "2026-02-18", "kind": "platform_posted", "source": "substack", "status": "verified",
             "of": "substack_copy", "content_match": "pending"},                 # 사본 날짜(내용 일치 미확인) 제외
            {"value": "2019-05-01", "kind": "filed", "source": "sec", "status": "unverified"}]}   # 미확인 제외
        d = ET.date_info(dm, "2021-03-01", "verified")
        self.assertEqual([x["value"] for x in d["available"]], ["2021-03-01"])
        self.assertEqual([x["value"] for x in d["covers_period"]], ["1999"])      # 공개일 목록에 섞이지 않음
        self.assertEqual([x["kind"] for x in d["document"]], ["written"])


class PackageFieldsTest(unittest.TestCase):
    def test_fields_added_existing_kept(self):
        meta = {"d1": {"doc_type": "shareholder_letter", "source_url": "https://x", "author": "A"}}
        p = _pkg([_row(), _row("d2", speaker="munger")], {**meta, "d2": {}})
        e1, e2 = p.evidence
        self.assertEqual(p.schema, "context_package/1.1")
        self.assertEqual((e1.evidence_kind, e1.info_type, e2.info_type), ("primary", "investor_statement", "other_person_statement"))
        self.assertEqual(e1.source["url"], "https://x")
        self.assertEqual(e1.attribution_info, {"speaker": "buffett", "attribution": "self", "on_behalf_of": None,
                                               "author_role": None})
        self.assertEqual(e1.verification["usage_internal_rag"], ET.USAGE_NOT_RECORDED)     # 가짜 doc_id → 기록 없음
        self.assertEqual((e1.attribution, e1.source_type, e1.title), ("self", "shareholder_letter", "T"))   # 기존 필드 유지
        json.dumps(p.to_dict(), ensure_ascii=False)
        self.assertTrue({"info_type", "source", "date_info", "attribution_info", "verification", "evidence_kind"}
                        <= set(Evidence.__dataclass_fields__))

    @needs('data/manifest/usage_terms.json')
    def test_usage_terms_from_file(self):
        u = ET.usage_terms()
        pid, docs = next((p, d) for p, d in u["documents"].items() if d)
        doc_id, entry = next(iter(docs.items()))
        p = _pkg([_row(doc_id, speaker=None)], {doc_id: {}}, persona=pid)
        self.assertEqual(p.evidence[0].verification["usage_internal_rag"], entry["internal_rag"]["status"])
        self.assertEqual(p.evidence[0].source["publisher_key"], entry["source"])
        self.assertEqual(p.evidence[0].verification["usage_scope"],                       # 2026-12-05 use_scope 4항목
                         {k: entry["use_scope"][k]["status"] for k in ET.USE_SCOPE_KEYS})


if __name__ == "__main__":
    unittest.main()
