"""'대가들의 논쟁' 결과(debate.run의 dict)를 파일 하나짜리 HTML 페이지로 만든다. 외부 글꼴·스크립트를 쓰지 않는다."""
from __future__ import annotations

import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from debate import STYLE as STYLE_TAG  # noqa: E402

STANCE_CLASS = {"기회 쪽": "pos", "위험 쪽": "neg", "중립": "mid", "판단 보류": "hold"}

CSS = """
:root{--bg:#f6f5f1;--card:#fff;--ink:#1d1d1f;--sub:#5f5f66;--line:#e4e2dc;--pos:#1f7a4d;--neg:#b3261e;--mid:#5b6b7f;--hold:#8a6d1d;
--pos-bg:#e7f4ec;--neg-bg:#fbe9e7;--mid-bg:#eceff3;--hold-bg:#f6efdc;--accent:#24324a}
@media (prefers-color-scheme:dark){:root{--bg:#141416;--card:#1e1e22;--ink:#ececef;--sub:#a2a2ab;--line:#2f2f35;
--pos-bg:#173326;--neg-bg:#3a1c1a;--mid-bg:#252b33;--hold-bg:#352d18;--pos:#6fd39f;--neg:#ff8a80;--mid:#a9b8cc;--hold:#e3c46e;--accent:#c9d4ea}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.7 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",sans-serif}
main{max-width:860px;margin:0 auto;padding:32px 20px 64px}
.kicker{font-size:13px;letter-spacing:.08em;color:var(--sub);text-transform:uppercase}
h1{font-size:30px;line-height:1.3;margin:6px 0 10px}h2{font-size:20px;margin:40px 0 14px}
.lead{font-size:18px;font-weight:600;color:var(--accent);margin:0 0 10px}.summary{color:var(--sub);margin:0 0 14px}
.q{border-left:4px solid var(--accent);padding:10px 14px;background:var(--card);border-radius:0 10px 10px 0;font-weight:600}
details.news{margin-top:12px;color:var(--sub);font-size:14px}details.news a{color:inherit}
.board{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.col{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px;min-height:84px}
.col h3{margin:0 0 6px;font-size:13px}.chip{display:inline-block;margin:2px 4px 2px 0;padding:2px 10px;border-radius:999px;font-size:14px;font-weight:600}
.pos{color:var(--pos)}.neg{color:var(--neg)}.mid{color:var(--mid)}.hold{color:var(--hold)}
.chip.pos{background:var(--pos-bg)}.chip.neg{background:var(--neg-bg)}.chip.mid{background:var(--mid-bg)}.chip.hold{background:var(--hold-bg)}
.cards{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px}
.who{display:flex;align-items:center;gap:10px;margin-bottom:6px}
.av{width:38px;height:38px;border-radius:50%;display:grid;place-items:center;font-weight:700;background:var(--mid-bg);color:var(--accent)}
.who b{font-size:16px}.who small{display:block;color:var(--sub);font-size:12px;line-height:1.2}
.who .chip{margin-left:auto}.one{font-weight:700;margin:4px 0 6px}.body{color:var(--ink);font-size:15px;margin:0}
.vs{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:6px 18px;margin-bottom:14px}
.turn{padding:12px 0;border-bottom:1px dashed var(--line)}.turn:last-child{border-bottom:0}
.turn .h{font-size:14px;font-weight:700;color:var(--accent)}
.wrap{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}.wrap ul{margin:0;padding-left:18px;font-size:15px}
.wrap .card h3{margin:0 0 6px;font-size:15px}
footer{margin-top:40px;font-size:13px;color:var(--sub);border-top:1px solid var(--line);padding-top:14px}
.warn{background:var(--hold-bg);color:var(--hold);border-radius:10px;padding:8px 12px;font-size:13px;margin:12px 0}
@media (max-width:720px){.cards,.wrap{grid-template-columns:1fr}.board{grid-template-columns:1fr 1fr}h1{font-size:24px}}
"""


def e(s) -> str:
    return html.escape(str(s or ""))


def _paras(s: str) -> str:
    return "<br>".join(e(x) for x in str(s or "").split("\n") if x.strip())


def render(d: dict, dev: bool = False) -> str:
    iss, s = d["issue"], d["summary"]
    op = {o["investor"]: o for o in d["openings"]}
    H = ["<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'>",
         "<meta name='viewport' content='width=device-width,initial-scale=1'>",
         f"<title>대가들의 논쟁 {e(d['week'])} · {e(iss['title'])}</title><style>{CSS}</style></head><body><main>",
         f"<div class='kicker'>대가들의 논쟁 · {e(d['week'])}</div><h1>{e(iss['title'])}</h1>"]
    if s.get("headline"):
        H.append(f"<p class='lead'>{e(s['headline'])}</p>")
    if iss.get("summary"):
        H.append(f"<p class='summary'>{e(iss['summary'])}</p>")
    H.append(f"<div class='q'>논쟁 질문 · {e(iss['question'])}</div>")
    if iss.get("articles"):
        H.append("<details class='news'><summary>이번 주 관련 기사 " + str(len(iss["articles"])) + "건</summary><ul>")
        H += [f"<li>{e(a['date'])} <a href='{e(a['url'])}' target='_blank' rel='noopener'>{e(a['title'])}</a></li>"
              for a in iss["articles"]]
        H.append("</ul></details>")
    if dev and not d.get("all_checks_passed"):
        H.append("<div class='warn'>검사에 걸려 문장을 뺀 발언이 있습니다(개발 확인용 표시).</div>")

    H.append("<h2>한눈에 보는 입장</h2><div class='board'>")
    for st, cls in STANCE_CLASS.items():
        who = [o for o in d["openings"] if o["stance"] == st]
        H.append(f"<div class='col'><h3 class='{cls}'>{e(st)}</h3>"
                 + "".join(f"<span class='chip {cls}'>{e(o['name'])}</span>" for o in who) + "</div>")
    H.append("</div>")

    H.append("<h2>1라운드 · 각자의 해석</h2><div class='cards'>")
    for o in d["openings"]:
        cls = STANCE_CLASS.get(o["stance"], "mid")
        H.append(f"<div class='card'><div class='who'><div class='av'>{e(o['name'][:1])}</div>"
                 f"<div><b>{e(o['name_full'])}의 방식</b><small>{e(STYLE_TAG.get(o['investor'], ''))}</small></div>"
                 f"<span class='chip {cls}'>{e(o['stance'])}</span></div>"
                 f"<p class='one'>{e(o['one_line'])}</p><p class='body'>{_paras(o['body'])}</p></div>")
    H.append("</div>")

    if d.get("rebuttals"):
        H.append("<h2>2라운드 · 맞붙기</h2>")
        for a, b in d["pairs"]:
            turns = [r for r in d["rebuttals"] if {r["investor"], r["target"]} == {a, b}]
            H.append(f"<div class='vs'>")
            for r in turns:
                H.append(f"<div class='turn'><div class='h'>{e(r['name'])} → {e(r['target_name'])}"
                         f" <span class='chip {STANCE_CLASS.get(op[r['investor']]['stance'], 'mid')}'>{e(op[r['investor']]['stance'])}</span></div>"
                         f"<p class='body'>{_paras(r['body'])}</p></div>")
            H.append("</div>")

    H.append("<h2>정리</h2><div class='wrap'>")
    for title, key in (("같이 본 점", "agree"), ("갈린 점", "disagree"), ("판단을 가를 자료", "settle")):
        H.append(f"<div class='card'><h3>{title}</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in s.get(key) or []) + "</ul></div>")
    H.append("</div>")
    H.append(f"<footer>※ {e(d['disclaimer'])}<br>자료 기준일 {e(d['data_as_of'])} · 만든 날 {e(d['generated_at'][:10])}</footer>")
    H.append("</main></body></html>")
    return "\n".join(H)
