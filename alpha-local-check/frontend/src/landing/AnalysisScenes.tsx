import type {CSSProperties} from 'react'
import './analysis.css'

type Investor = {name:string; portrait:string; color:string}
const tracks = [
 {label:'기업·시장 분석형', title:'기업과 시장을 이해하는 투자', description:'기업의 가치, 경제 환경, 미래 성장성, 재무 상태 등 다양한 요소를 종합적으로 분석하는 방법을 학습합니다.', topics:['기업 가치','거시경제','미래 성장성','재무적 위험'], first:0, criteria:['고점보다 가격이 낮아졌지만, 기업의 장기적인 경쟁력과 수익성이 유지되는지 먼저 확인해야 합니다.','최근의 주가 조정이 반도체 산업의 경기 사이클과 관련되어 있는지 살펴볼 필요가 있습니다.','단기적인 주가 조정보다 AI 반도체 시장에서의 장기적인 성장 가능성이 중요합니다.','고점 대비 하락했다는 이유만으로 저평가라고 판단할 수는 없습니다. 내재가치와 비교해야 합니다.']},
 {label:'규칙 기반 퀀트형', title:'데이터와 규칙으로 판단하는 투자', description:'가격 추세, 정량적 지표, 통계적 분석과 사전에 설정된 투자 규칙을 활용하는 방법을 학습합니다.', topics:['추세 추종','정량적 분석','팩터 투자','시스템 투자'], first:4, criteria:['반등이 나타났지만 이전 고점을 돌파하지 않았습니다. 추세 추종 규칙에 따른 신호를 확인해야 합니다.','최근 반등만으로 모멘텀이 개선됐다고 판단하기 어렵습니다. 다른 종목의 모멘텀과 가치평가 지표를 함께 비교해야 합니다.']}
]
function Face({person}:{person:Investor}){
 return <img className="analysisFace" style={{'--persona':person.color} as CSSProperties} src={person.portrait} loading="lazy" width="42" height="46" alt=""/>
}
export function AnalysisScenes({investors}:{investors:Investor[]}){
 return <>
 <section className="approachScene lpFrame" aria-labelledby="approachHeading">
  <header><h2 id="approachHeading">하나의 시장을 배우는 <em>두 가지 방법.</em></h2><p>기업과 시장을 깊이 읽는 방법부터, 데이터와 규칙으로 판단하는 방식까지.</p></header>
  <div className="approachPair">{tracks.map(track=><article key={track.label}>
   <strong>{track.label}</strong><h3>{track.title}</h3><p>{track.description}</p>
   <ul className="approachPeople">{investors.slice(track.first,track.first+track.criteria.length).map(person=><li key={person.name}><Face person={person}/>{person.name}</li>)}</ul>
   <h4>이런 내용을 배워요</h4><ul className="approachTopics" aria-label="핵심 학습 요소">{track.topics.map(topic=><li key={topic}>{topic}</li>)}</ul>
  </article>)}</div>
  <footer className="approachMessage"><strong>서로 다른 분석 방법, 하나의 학습 목표.</strong><p>나만의 투자 판단 기준을 만들어 보세요.</p></footer>
 </section>
 <section className="stockScene lpFrame" aria-labelledby="stockHeading">
  <header><h2 id="stockHeading">같은 종목, <em>서로 다른 판단.</em></h2><p>같은 주가 흐름을 여섯 명의 페르소나는 어떻게 바라볼까요?</p></header>
  <div className="stockLayout"><figure className="stockFigure"><h3>삼성전자</h3>
   <svg viewBox="0 0 620 312" role="img" aria-label="상승과 하락을 반복하는 교육용 예시 그래프"><path d="M8 48H612M8 120H612M8 192H612M8 264H612" fill="none" stroke="var(--rule)"/>
   <path className="stockLine" d="M8 243 13 238 15 248 17 239 23 235 28 238 33 236 39 247 42 243 47 244 52 239 58 239 64 230 68 224 74 226 77 220 78 217 84 212 88 221 95 215 101 217 103 227 104 222 108 224 115 210 120 219 123 216 128 204 131 209 137 210 141 202 145 196 147 198 154 188 156 184 160 186 163 187 170 196 172 195 175 198 181 186 187 185 189 191 196 186 199 183 204 166 208 160 210 159 212 153 214 145 217 140 222 145 227 142 233 151 238 156 239 150 246 148 251 136 255 134 257 137 264 136 271 138 275 143 278 138 283 133 287 119 291 111 298 117 300 113 307 116 310 114 315 108 321 92 328 77 329 75 336 77 340 84 343 83 350 62 353 51 356 52 358 44 360 47 367 57 370 66 372 62 379 80 383 71 390 83 393 86 399 89 406 98 413 115 415 112 416 120 418 113 421 112 423 120 427 113 429 123 431 116 438 135 442 155 444 153 446 162 450 163 457 149 459 151 461 160 464 165 469 160 473 176 478 179 481 178 486 176 488 178 490 177 496 168 498 169 503 174 505 185 511 186 513 197 515 193 518 186 520 188 525 185 529 180 536 162 542 162 543 159 545 162 547 156 553 167 557 171 563 166 564 168 566 160 569 163 574 152 581 145 587 134 591 129 596 136 601 139 604 141 606 147 610 141 612 143" fill="none" stroke="var(--brand)" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" pathLength="1" strokeDasharray="1"/></svg>
   <figcaption>교육용 예시 그래프이며 실제 삼성전자 주가 데이터가 아닙니다.</figcaption></figure>
   <div className="stockPerspectives">{tracks.map(track=><div key={track.label}><h3>{track.label}</h3><ul>{track.criteria.map((criterion,i)=>{const person=investors[track.first+i];return <li key={person.name}><b style={{color:person.color}}>{person.name}</b><span>{criterion}</span></li>})}</ul></div>)}
   <small>각 인물의 투자 철학을 바탕으로 구성한 AI 교육용 예시입니다. 실제 투자자가 삼성전자를 분석한 결과가 아닙니다.</small></div>
  </div>
 </section></>
}
