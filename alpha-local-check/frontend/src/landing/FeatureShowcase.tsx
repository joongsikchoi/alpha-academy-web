import {useRef,useState,type CSSProperties} from 'react'
import {learningEntries} from '../learning/path'
import {syllabus} from '../learning/syllabus'
import {investors} from '../explore/investors'
import {ProfilePattern} from '../explore/ProfilePattern'
import {personaBackground} from '../sim/palette'
import './featureShowcase.css'

function Learning(){
 return <><div className="fd-path">{learningEntries.map(({id,name,Icon})=><div key={id} className={id==='company'?'chosen':''}><i><Icon size={18}/></i><span>{name}</span></div>)}</div>
 <div className="fd-pair">{[4,5].map(n=><div key={n} className="fd-card"><small>COURSE 0{n}</small><b>{syllabus[n-1].title}</b><div className="fd-course"><span>세부 학습 {syllabus[n-1].lessons.length}개</span><span className="fd-action">학습하기</span></div></div>)}</div></>
}
const profileTabs=['투자 철학과 판단 기준','성격과 가치관','투자 전략과 방법','실제 투자 사례','관련 투자 용어']
function Research(){
 const p=investors[0]
 return <><div className="fd-profile" style={{'--tint':personaBackground[p.id],'--ink':p.color} as CSSProperties}><div className="fd-figure"><ProfilePattern index={0}/><img src={p.figure} alt="워런 버핏 전신 캐릭터" loading="lazy"/></div><div><small>{p.approach}</small><b>{p.name} <span lang="en">{p.english}</span></b><p>{p.description.split('요.')[0]}요.</p><small>{p.keywords.map(k=>'#'+k.replaceAll(' ','')).join('　')}</small></div></div><div className="fd-profile-tabs">{profileTabs.map(t=><span key={t}>{t}</span>)}</div></>
}
const views=['기업의 수익성과 경쟁력에 주목해요.','금리와 자금 조달 환경을 살펴봐요.','기술 혁신과 성장 가능성을 봐요.','시장 기대와 재무 위험을 살펴봐요.']
function Market(){
 return <><div className="fd-summary"><b>오늘의 시장 한눈에 보기</b><p>그날 장 마감 자료와 DART 공시를 바탕으로 시장 흐름을 사실 위주로 요약해요.</p></div><div className="fd-views">{investors.slice(0,4).map((p,i)=><div key={p.id} style={{'--tint':personaBackground[p.id],'--ink':p.color} as CSSProperties}><b>{p.name}</b><p>{views[i]}</p></div>)}</div><span className="fd-notice">투자 철학을 바탕으로 구성한 교육용 AI 견해입니다.</span></>
}
const boards=[['코스피','지수 · 등락률',''],['코스닥','지수 · 등락률',''],['거래대금','시장 전체','']]
function DailyBriefing(){
 return <><div className="fd-summary"><b>오늘의 브리핑</b><p>지수·업종 움직임과 거래가 많았던 종목을 한 화면에서 확인해요.</p></div><div className="fd-views">{boards.map(([k,v,c])=><div key={k}><b>{k}</b><p>{v} <small>{c}</small></p></div>)}<div><b>강한 업종</b><p>반도체 · 2차전지</p></div></div><span className="fd-notice">평일 15:50 장 마감 자료로 자동 갱신 · 화면은 가상 예시</span></>
}
// Two independent price examples. The simulation ends at the decision.
const simulation=[70,66,69,65,60,63,56,58,53,49,56,51,47,52,43,46,42,44,37]
const trade=[69,65,68,63,59,62,57,55,60,53,48,54,49,46,51,44,46,41,43]
function PriceChart({note=false}:{note?:boolean}){
 const values=note?trade:simulation,decision=note?9:values.length-1,x=(i:number)=>8+i*(note?224:205)/(values.length-1)
 const line=(from:number,to:number)=>values.slice(from,to+1).map((v,i)=>x(from+i)+','+v).join(' ')
 return <div className="fd-chart"><svg viewBox="0 25 240 62" preserveAspectRatio="none" role="img" aria-label={note?'매수 전후 가격 흐름':'판단 시점까지의 가상 가격 흐름'}>
 {[38,55,72].map(y=><line key={y} x1="0" x2="240" y1={y} y2={y} stroke="var(--rule)"/>)}<polyline points={line(0,decision)} fill="none" stroke={note?'#96929c':'var(--brand)'} strokeWidth="2"/>{note&&<polyline points={line(decision,values.length-1)} fill="none" stroke="var(--brand)" strokeWidth="2"/>}<line x1={x(decision)} x2={x(decision)} y1="27" y2="82" stroke="var(--secondary-text)" strokeDasharray="3 3"/><circle cx={x(decision)} cy={values[decision]} r="3" fill={note?'#bf464c':'var(--brand)'}/></svg><span>{note?'매수 시점':'판단 시점 · 2024.06.03'}</span></div>
}
function Simulation(){
 return <div className="fd-pair"><div className="fd-card"><small>과거 시점 · 가상 가격</small><b>삼성전자</b><PriceChart/></div><div className="fd-card"><b>나의 투자 판단</b><div className="fd-choices"><span>매수</span><span>관망</span><span>매도</span></div><div className="fd-field">판단 근거를 입력하세요.</div><span className="fd-action">결과 확인하기</span></div></div>
}
const assets={initial:10000000,cash:6500000,stock:3740000}
const won=(v:number)=>v.toLocaleString('ko-KR')+'원'
function Practice(){
 const total=assets.cash+assets.stock,gain=total-assets.initial,share=100*assets.stock/total
 return <div className="fd-pair"><div className="fd-card"><b>나의 포트폴리오</b><span>총 평가 자산</span><strong>{won(total)}</strong><span className="fd-gain">+{won(gain)} (+{(gain/assets.initial*100).toFixed(2)}%)</span><div className="fd-allocation"><svg viewBox="0 0 48 48" role="img" aria-label={'주식 비중 '+share.toFixed(1)+'%'}><circle cx="24" cy="24" r="19" stroke="#b3b1b8"/><circle cx="24" cy="24" r="19" stroke="var(--brand)" pathLength="100" strokeDasharray={share+' '+(100-share)} transform="rotate(-90 24 24)"/></svg><span>현금 {won(assets.cash)}<br/>주식 {won(assets.stock)}</span></div></div>
 <div className="fd-card"><b>가상 매매</b><span>삼성전자</span><div className="fd-choices trade"><span>매수</span><span>매도</span></div><div className="fd-field">매매 수량　1주</div><span className="fd-action buy">가상 매수하기</span></div></div>
}
function Notes(){
 return <div className="fd-journal"><b>새로운 투자 기록</b><div className="fd-jfields">{[['거래일','2026.12.04'],['종목명','삼성전자'],['구분','매수'],['체결 가격','75,850원'],['수량','16주'],['거래 금액','1,213,600원']].map(([label,value])=><div key={label}><small>{label}</small><b>{value}</b></div>)}</div><div className="fd-jpaper">{[['01. 매매 이유','기업의 장기적인 성장 가능성을 고려했다.'],['02. 판단 근거','기업 실적과 산업 성장 전망을 참고했다.'],['03. 향후 계획','다음 분기 실적을 확인하고 판단을 재검토할 계획이다.']].map(([label,text])=><div key={label}><b>{label}</b><span>{text}</span></div>)}</div><div className="fd-jactions"><span>취소</span><span className="fd-action">투자 기록 저장하기</span></div></div>
}
const features=[
 {name:'학습실',desc:'주식의 기본 개념부터 다양한 투자 전략까지 배워요.',Demo:Learning},
 {name:'투자자 탐구',desc:'여섯 대가의 투자 철학과 판단 기준을 살펴봐요.',Demo:Research},
 {name:'오늘의 시장 이슈',desc:'그날의 시장 요약과 주요 공시를 네 투자자의 관점으로 살펴봐요.',Demo:Market},
 {name:'오늘의 브리핑',desc:'지수·업종·종목 움직임을 장 마감 자료로 매일 정리해 보여 줘요.',Demo:DailyBriefing},
 {name:'과거 시뮬레이션',desc:'과거의 시장으로 돌아가 직접 투자 판단을 내려봐요.',Demo:Simulation},
 {name:'가상 매매',desc:'종목을 분석하고 가상 매매를 통해 배운 지식을 적용해요.',Demo:Practice},
 {name:'투자 노트',desc:'실제 주식 매매 경험과 당시의 판단을 기록하고, 자신만의 투자 기준을 만들어 보세요.',Demo:Notes}
]
export function FeatureShowcase(){
 const [current,setCurrent]=useState(0),tabs=useRef<(HTMLButtonElement|null)[]>([])
 const {name,desc,Demo}=features[current]
 return <section id="features" className="lpFeatures"><div className="fd-frame"><div className="lpFrame"><h2>배우고, 분석하고, <em>경험하다.</em></h2>
 <div className="lpShowcase"><article key={name} id="feature-panel" role="tabpanel" aria-labelledby={'feature-tab-'+current} className="isActive"><div className="fd-copy"><small>서비스 데모</small><h3>{name}</h3><p>{desc}</p></div><div className="fd-demo"><div className="fd-demo-label">읽기 전용 · 가상 예시</div><Demo/></div></article></div>
 <div className="lpFeatureIndex" role="tablist" aria-label="주요 기능 선택">{features.map((f,i)=><button type="button" role="tab" id={'feature-tab-'+i} aria-selected={i===current} aria-controls="feature-panel" tabIndex={i===current?0:-1} ref={el=>{tabs.current[i]=el}} className={current===i?'on':''} key={f.name} onClick={()=>setCurrent(i)} onKeyDown={e=>{const next=({ArrowRight:(i+1)%features.length,ArrowLeft:(i+features.length-1)%features.length,Home:0,End:features.length-1} as Record<string,number>)[e.key];if(next!==undefined){e.preventDefault();setCurrent(next);tabs.current[next]?.focus({preventScroll:true})}}}>{f.name}</button>)}</div></div></div></section>
}
