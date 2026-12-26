"""등록부 재생성(build_registry)이 사람이 채운 값과 팀 목록 밖 직접 등록 자료를 보존하는지."""
import json
import unittest

from knowledge.build_registry import build
from knowledge.schema import REGISTRY_PATH
from tests._devdata import needs  # noqa: E402


@needs('data/manifest/secondary_sources.json', 'data/raw/team_research')   # 팀 조사 원문(docx)은 저장소에 없음
class RegistryKeepTest(unittest.TestCase):
    def test_rebuild_is_lossless(self):
        cur = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        new = build(cur)
        self.assertEqual(new["sources"], cur["sources"])

    def test_manual_entry_kept(self):
        cur = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        cur["sources"]["burry_sec_test"] = {"persona_ids": ["burry"], "source_type": "regulatory_filing",
                                            "content_kind": "regulatory_filing", "cited_as": None}
        cur["sources"]["burry_ref07"] = dict(cur["sources"]["burry_ref07"], file="x.html", filing={"filed": "2020-04-10"})
        new = build(cur)["sources"]
        self.assertIn("burry_sec_test", new)
        self.assertEqual(new["burry_ref07"]["file"], "x.html")
        self.assertEqual(new["burry_ref07"]["filing"], {"filed": "2020-04-10"})


if __name__ == "__main__":
    unittest.main()
