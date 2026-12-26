import {createPortal} from 'react-dom'
import {memo,useCallback,useEffect,useId,useRef,useState,type CSSProperties,type ReactNode} from 'react'
import {DebatePage} from '../market/DebatePage'
import {ChevronDown,ChevronRight,MessageCircle,MessagesSquare} from 'lucide-react'
import {useFoldAnimation} from './useFoldAnimation'
import {approaches,type Investor} from './investors'
import {getExploreData,type ExplorePersona} from './content'
import {researchFor,palette,type Entry,type Research,type StudyCase,type Term} from './research'
import {ProfilePattern} from './ProfilePattern'
import {learningDemo} from '../learning/mockData'
import {courseHref} from '../learning/path'
import {href} from '../Navigation'
import {ChatPanel} from './chat/ChatPanel'
import {getPersona} from '../api/content'
import {useLoggedIn} from '../api/hooks'
import {toPersonaId} from '../api/ids'
import './explore.css'
import './research.css'

const tabs=['투자 철학과 판단 기준','성격과 가치관','투자 전략과 방법','실제 투자 사례','관련 투자 용어']
const tint=(p:Investor)=>({'--accent':p.color,'--pastel':palette[p.order-1]} as CSSProperties)
function Disclosure({label,children}:{label:string;children:ReactNode}){
 const [open,toggle]=useState(false),id=useId(),body=useFoldAnimation(open)
 return <div className="ixDisclosure"><button type="button" aria-expanded={open} aria-controls={id} onClick={()=>toggle(!open)}>{label}<ChevronDown size={15}/></button><div id={id} ref={body} className="ixReveal" aria-hidden={!open}><div ref={el=>{if(el)el.inert=!open}}>{children}</div></div></div>
}
function TermHint({term,label}:{term:Term;label:string}){
 const [open,set]=useState(false),id=useId(),button=useRef<HTMLButtonElement>(null)
 const popup=useRef<HTMLSpanElement>(null)
 useEffect(()=>{
  if(!open)return
  function place(){
   if(!button.current||!popup.current)return
   const anchor=button.current.getBoundingClientRect(),box=popup.current.getBoundingClientRect()
   popup.current.style.left=Math.max(8,Math.min(anchor.left,innerWidth-box.width-8))+'px'
   popup.current.style.top=(anchor.bottom+box.height+8<=innerHeight?anchor.bottom+3:Math.max(8,anchor.top-box.height-3))+'px'
  }
  place();window.addEventListener('resize',place);window.addEventListener('scroll',place,true)
  return ()=>{window.removeEventListener('resize',place);window.removeEventListener('scroll',place,true)}
 },[open])
 return <span className="ixTermHint" onBlur={()=>set(false)} onKeyDown={e=>{if(e.key==='Escape')set(false)}}><button ref={button} aria-controls={id} aria-expanded={open} onClick={()=>set(!open)}>{label}</button>{open&&createPortal(<span ref={popup} id={id} className="ixPopover ixFloatingTerm" role="tooltip">{term.meaning}</span>,document.body)}</span>
}
function Text({value,terms}:{value:string;terms:Term[]}){
 const aliases=new Map<string,Term>()
 for(const term of terms){
  const base=term.name.split(/\s*\(/)[0]
  for(const name of [term.name,base])if(name)aliases.set(name,term)
 }
 const names=[...aliases.keys()].sort((a,b)=>b.length-a.length)
 if(!names.length)return <>{value}</>
 const pattern=names.map(name=>{
  const escaped=name.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')
  return (/^[a-z0-9]/i.test(name)?'(?<![A-Za-z0-9])':'')+escaped+(/[a-z0-9]$/i.test(name)?'(?![A-Za-z0-9])':'')
 }).join('|')
 const parts:ReactNode[]=[]
 let end=0
 for(const hit of value.matchAll(new RegExp(pattern,'g'))){
  parts.push(value.slice(end,hit.index),<TermHint key={hit.index} term={aliases.get(hit[0])!} label={hit[0]}/>)
  end=hit.index!+hit[0].length
 }
 return <>{parts}{value.slice(end)}</>
}
function Cards({items,terms=[]}:{items:Entry[];terms?:Term[]}){
 return items.length?<div className="ixCards">{items.map(item=><section className="ixPaper" key={item.title}><h4>{item.title}</h4><p>{item.text?<Text value={item.text} terms={terms}/>:'등록된 내용이 없습니다.'}</p></section>)}</div>:<Empty/>
}
function Empty(){return <p className="ixPaper ixEmpty">등록된 콘텐츠가 없습니다.</p>}
function Table({headers,rows,terms}:{headers:string[];rows:string[][];terms:Term[]}){
 return rows.length?<div className="ixTable"><table><thead><tr>{headers.map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{rows.map((r,i)=><tr key={i}>{r.map((v,j)=><td key={j}><Text value={v} terms={terms}/></td>)}</tr>)}</tbody></table></div>:<Empty/>
}
function CaseList({cases}:{cases:StudyCase[]}){
 const [filter,set]=useState('전체'),shown=cases.filter(c=>filter==='전체'||filter===c.type)
 return <><div className="ixFilters">{['전체','투자 판단 사례','실패 및 한계 사례'].map(f=><button key={f} aria-pressed={filter===f} onClick={()=>set(f)}>{f}</button>)}</div>{shown.length?<div className="ixCards">{shown.map(c=><section className="ixPaper" key={c.title}><small>{[c.origin,c.type,c.period].filter(Boolean).join(' · ')}</small><h4>{c.title}</h4><p>{c.details.find(d=>/판단 근거|무엇이 틀렸나/.test(d.title))?.text??c.details.find(d=>d.title==='시장 상황')?.text}</p><p>{c.details.find(d=>/^(결과|이후)/.test(d.title))?.text}</p><Disclosure label="자세히 보기">{c.details.map(d=><div key={d.title}><b>{d.title}</b><p>{d.text}</p></div>)}</Disclosure></section>)}</div>:<Empty/>}</>
}
function LessonLinks({reference}:{reference:string}){
 if(reference==='없음')return null
 const parts=[...reference.matchAll(/(\d+)-(\d+)|코스 (\d+)|(\d+)번/g)]
 return <div className="ixLessons"><small>{reference}</small>{parts.map(([label,n,page,course,number])=>{
  const target=learningDemo.courses.find(c=>c.number===Number(n??course??number))
  if(!target)return null
  const lesson=page?target.pages.find(p=>p.number===Number(page)):undefined
  if(page&&!lesson)return null
  return <a key={label} href={courseHref(target,lesson?.id)}>{lesson?lesson.id+' '+lesson.title:'코스 '+target.number+' '+target.title} →</a>
 })}</div>
}
function Terms({items}:{items:Term[]}){
 const render=(terms:Term[])=><div className="ixTerms">{terms.map(t=><section className="ixPaper" key={t.name}><h4>{t.name}</h4><small lang="en">{t.english}</small><p>{t.meaning}</p><LessonLinks reference={t.reference}/></section>)}</div>
 return items.length?<>{render(items.slice(0,2))}{items.length>2&&<Disclosure label="전체 용어 보기">{render(items.slice(2))}</Disclosure>}</>:<Empty/>
}
function Panel({tab,p,data:d}:{tab:number;p:ExplorePersona;data:Research}){
 const table=(t:Research['criteria'])=><>{t.description&&<p>{t.description}</p>}<Table headers={t.headers} rows={t.rows} terms={d.terms}/></>
 switch(tab){
 case 0:return <><div className="ixPaper ixLead"><h3>{p.philosophy}</h3><small>{d.philosophy.title}</small><p><Text value={d.philosophy.text} terms={d.terms}/></p></div><div className="ixSplit"><section className="ixPaper"><h4>어떤 기준으로 분석할까요?</h4><ol>{d.questions.map(q=><li key={q}><Text value={q} terms={d.terms}/></li>)}</ol></section><section className="ixPaper"><h4>주요 판단 기준</h4>{table(d.criteria)}</section></div></>
 case 1:return <Cards items={d.traits} terms={d.terms}/>
 case 2:return <><div className="ixPaper ixLead"><h3>{d.summary.title}</h3><p><Text value={d.summary.text} terms={d.terms}/></p></div>{d.rules&&<section className="ixPaper"><h4>원본 전략과 국내 주식 적용 방식</h4>{table(d.rules)}</section>}<Cards items={d.strategy} terms={d.terms}/></>
 case 3:return <><p>{d.caseIntro}</p><CaseList cases={d.cases}/></>
 default:return <><p>{d.termsIntro}</p><Terms items={d.terms}/></>
 }
}
// 자주 묻는 질문: 백엔드 /personas/{id}의 faq(Gemini 생성·검수 게시분)에서 질문과 답변만 보여 준다
type Qa={q:string;a:string}
const SUFFIX=/\s*\(교육용 해설이며 투자 권유가 아니에요\.\)\s*$/
function Faq({p}:{p:ExplorePersona}){
 const [items,set]=useState<Qa[]|null>(null),[login,setLogin]=useState(false),loggedIn=useLoggedIn()
 useEffect(()=>{
  const id=toPersonaId(p.id);let live=true
  set(null)
  if(id)getPersona(id).then(d=>{if(live){setLogin(!!d.login_required);set(d.faq.map(f=>({q:f.content.question,a:f.content.answer.replace(SUFFIX,'')})))}}).catch(()=>{if(live)set([])})
  else set([])
  return ()=>{live=false}
 },[p.id,loggedIn])
 if(login&&items)return <section className="ixFaq" aria-label="자주 묻는 질문"><h3>자주 묻는 질문</h3><p className="ixFaqA">로그인하면 볼 수 있어요.</p></section>
 if(!items||!items.length)return null
 return <section className="ixFaq" aria-label="자주 묻는 질문"><h3>자주 묻는 질문</h3>{items.map(x=><Disclosure key={x.q} label={'Q. '+x.q}><p className="ixFaqA">{x.a}</p></Disclosure>)}<small>교육용 해설이며 투자 권유가 아니에요.</small></section>
}
const InvestorDetail=memo(function InvestorDetail({p,openChat}:{p:ExplorePersona;openChat:()=>void}){
 const [tab,set]=useState(0),d=researchFor(p),id=useId()
 return <article className="ixDetail" style={tint(p)}><header className="ixHero"><button className="chatLaunch" onClick={openChat}><MessageCircle size={17}/>AI 페르소나와 대화하기</button><div className="ixHeroRow"><div className="ixFigure"><ProfilePattern index={p.order-1}/><img alt={p.name+' 전신 캐릭터'} src={p.figure}/></div><div><small>{p.approach}</small><h2>{p.name}</h2><span lang="en">{p.english}</span><p>{p.description}</p><small>{p.keywords.map(k=>'#'+k).join('　')}</small></div></div>
 <Disclosure label="인물 상세 정보"><Cards items={d.biography}/></Disclosure></header>
 <div className="ixTabs" role="tablist" aria-label="탐구 콘텐츠">{tabs.map((name,i)=><button role="tab" id={id+i} aria-selected={i===tab} aria-controls={id+'panel'} tabIndex={i===tab?0:-1} key={name} onClick={()=>set(i)} onKeyDown={e=>{
 const next=({ArrowRight:(i+1)%5,ArrowLeft:(i+4)%5,Home:0,End:4} as Record<string,number>)[e.key]
 if(next!==undefined){e.preventDefault();set(next);document.getElementById(id+next)?.focus()}
 }}>{name}</button>)}</div>
 <div className="ixPanel" key={tab} role="tabpanel" tabIndex={0} id={id+'panel'} aria-labelledby={id+tab}><small className="ixSample">공개된 투자 철학을 바탕으로 구성한 교육용 AI 페르소나입니다.</small><Panel tab={tab} p={p} data={d}/></div>
 <Faq p={p}/>
 <div className="ixSources"><Disclosure label="자료 출처 및 데이터의 한계"><Cards items={d.sources}/></Disclosure></div></article>
})
function ProfileWithChat({p}:{p:ExplorePersona}){
 const [open,setOpen]=useState(false)
 const launch=useCallback(()=>setOpen(true),[])
 const close=useCallback(()=>{setOpen(false);document.querySelector<HTMLButtonElement>('.chatLaunch')?.focus({preventScroll:true})},[])
 return <><InvestorDetail key={p.id} p={p} openChat={launch}/>{open&&<ChatPanel p={p} close={close}/>}</>
}
export function InvestorExplorePage({name}:{name:string}){
 const debate=name==='대가들의 논쟁'
 const people=getExploreData(),p=people.find(person=>person.name===name)??people[0]
 return <main className="ixPage"><div className="ixLayout"><aside className="ixRail"><h1>투자자 탐구</h1><p>여섯 가지 투자 철학을 만나고, 나만의 판단 기준을 찾아보세요.</p><nav className="ixSelector" aria-label="투자자 선택">{approaches.map(group=><section key={group}><h2>{group}</h2>{people.filter(v=>v.approach===group).map(v=><a key={v.id} href={href('투자자 탐구',v.name)} aria-current={!debate&&p.id===v.id?'page':undefined} style={tint(v)}><img src={v.portrait} alt=""/><span><b>{v.name}</b><small>{v.lens}</small></span>{!debate&&p.id===v.id&&<ChevronRight size={16}/>}</a>)}</section>)}<section><h2>콘텐츠</h2><a className="ixDebateLink" href={href('투자자 탐구','대가들의 논쟁')} aria-current={debate?'page':undefined}><span className="ixDebateIcon"><MessagesSquare size={24}/></span><span><b>대가들의 논쟁</b><small>투자 관점 비교</small></span>{debate&&<ChevronRight size={16}/>}</a></section></nav></aside>{debate?<DebatePage id={new URLSearchParams(location.hash.split('?')[1]).get('debate')}/>:<ProfileWithChat p={p}/>}</div></main>
}
