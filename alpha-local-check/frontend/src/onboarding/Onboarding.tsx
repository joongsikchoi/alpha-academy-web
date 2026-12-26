import {useEffect,useLayoutEffect,useState,type CSSProperties,type ReactNode} from 'react'
import {BookOpen,Check,ClipboardCheck,RefreshCw} from 'lucide-react'
import logo from '../assets/brand-violet.svg'
import {investors} from '../explore/investors'
import {learningChanged} from '../learning/progress'
import {questions,notices} from './questions'
import {fresh,match,path,traits,valid,type Draft,type Page,type QuestionId} from './model'
import {read,finish,saveDraft,cancelRetry,rememberAccess,profileKey,type Profile} from './store'
import './onboarding.css'

const stages=['지식 수준 진단','투자 성향 진단','진단 결과','이용 안내']
type Display=ReturnType<typeof match>&{free:boolean}
function Cards({profile:p,compact=false}:{profile:Display;compact?:boolean}){
 const investor=investors.find(i=>i.id===p.persona)!,trait=traits.find(t=>t[0]===p.persona)!
 return <><section className={'obMatch'+(compact?' compact':'')} style={{'--tone':investor.color,'--tint':trait[3]} as CSSProperties}>
 <div className="obFigure"><small>나와 유사한 투자 페르소나</small><img src={compact?investor.portrait:investor.figure} alt={investor.name}/><strong>{investor.name}</strong>{!compact&&<span>{investor.english}</span>}</div>
 <div className="obTraits"><small>나의 투자 성향</small><h3>{trait[1]}</h3><p>{investor.description}</p><div className="obTags">{trait[2].split(', ').map(x=><span key={x}>{x}</span>)}</div><b>이 페르소나와 매칭된 이유</b><p>{p.reason}</p></div></section>
 <section className="obMode"><BookOpen size={20}/><div><b>나의 투자 지식 수준 · {p.level}</b><p>현재 학습 방식 · {p.free?'자유 학습':'순차 학습'}</p>
 {!compact&&<><p>{p.free?'자신에게 필요한 투자 지식을 선택하여 자유롭게 학습할 수 있습니다.':'투자의 기초부터 차근차근 배울 수 있도록 순차 학습 방식이 제공됩니다.'}</p><ul>{(p.free?['전체 11개 코스 자유 선택','코스별 시험 자유 응시','종합 평가 응시 가능']:['코스 1. 투자의 기본 마음가짐부터 학습','11개 코스 순차 학습','코스 시험 70점 이상 획득 시 다음 코스 해제']).map(x=><li key={x}>{x}</li>)}</ul></>}
 {p.free&&p.level==='입문자'&&<p>기초 코스부터 복습하는 것을 추천합니다. 기존에 개방된 학습 콘텐츠는 계속 이용할 수 있습니다.</p>}</div></section></>
}
export function SettingsProfile(){
 const p=read().profile!
 const [error,report]=useState('')
 return <><p>나의 투자 관점과 학습 유형을 확인해 보세요.</p><Cards profile={p} compact/><div className="obRetry"><h3>투자 프로필 재진단</h3><p>투자 지식이나 성향이 달라졌다면 투자 프로필을 다시 진단해 보세요.</p><button className="secondary" onClick={()=>{try{saveDraft(fresh(),true)}catch{report('재진단을 시작하지 못했어요. 저장 공간을 확인해 주세요.')}}}><RefreshCw size={16}/> 재진단하기</button><p>재진단하더라도 기존 학습 기록은 유지됩니다.</p></div>{error&&<p role="alert">{error}</p>}</>
}
function Survey({draft:d,previous}:{draft:Draft;previous?:Profile}){
 const [error,report]=useState('')
 const retry=!!previous
 const pages:Page[]=[...path(d.answers),'result',...(!retry?['notice' as const]:[])]
 const missing=path(d.answers).find(q=>!valid(d.answers,q))
 const wanted=pages.indexOf(d.page)
 const page=pages[Math.max(0,missing?Math.min(wanted,pages.indexOf(missing)):wanted)]
 const index=pages.indexOf(page),stage=page.startsWith('K')?0:page.startsWith('P')?1:page==='result'?2:3
 const id=page as QuestionId,question=questions[id],number=Number(page[1])
 const ready=stage<2?valid(d.answers,id):stage===2||d.checks.filter(Boolean).length===3
 const result=stage>=2?match(d.answers):null
 function perform(action:()=>void){try{action();report('')}catch{report('저장하지 못했어요. 브라우저 저장 공간을 확인하고 다시 시도해 주세요.')}}
 function update(next:Draft){perform(()=>saveDraft(next,retry))}
 function move(n:number){update({...d,page:pages[index+n]})}
 useEffect(()=>{window.scrollTo(0,0)},[page])
 return <div className="obShell"><header className="obHeader"><span><img src={logo} alt="알파 아카데미"/> ALPHA ACADEMY</span><small>맞춤형 학습 설정</small></header>
 <ol className="obSteps" aria-label="진단 진행 단계">{stages.slice(0,retry?3:4).map((s,i)=><li key={s} data-active={i<=stage} aria-current={i===stage?'step':undefined}><i>{i<stage?<Check size={15}/>:i+1}</i>{s}</li>)}</ol>
 <main className={'obMain'+(stage===2?' wide':'')} key={page}>
 {question?<><div className="obCount"><b>{stages[stage]}</b><span>{number}{id==='K1'?'번째 문항':' / 3'}</span></div><progress aria-label="진단 문항 진행" max={3} value={id==='K1'?undefined:number}/><h1>{question.title}</h1>
 {id==='K1'?<p>알파 아카데미에 오신 것을 환영합니다. 나에게 맞는 학습 방법을 찾아보세요.</p>:stage===1?<p>정답이 없는 질문입니다. 투자 경험이 없더라도 자신의 생각과 가장 가까운 답변을 선택해 주세요.</p>:null}
 <fieldset aria-label={question.title}>{question.options.map((text,i)=><label key={text}><input type="radio" name={page} checked={d.answers[id]===i} onChange={()=>{const answers={...d.answers,[id]:i};if(id==='K1'&&i===0){delete answers.K2;delete answers.K3}update({...d,page,answers})}}/>{text}</label>)}</fieldset></>:stage===2&&result?<><h1>나의 투자 프로필</h1><p>진단을 통해 나와 가까운 투자 관점과 학습 방법을 찾았어요.</p><Cards profile={{...result,free:!!previous?.free||result.level==='경험자'}}/>{!retry&&<small>온보딩을 완료한 후 학습실을 이용할 수 있습니다.</small>}</>:<><ClipboardCheck/><h1>시작하기 전에 확인해 주세요</h1><p>올바른 학습을 위해 서비스 이용 안내를 확인해 주세요.</p>{notices.map(([title,text],i)=><section className="obNotice" key={title}><BookOpen size={18}/><div><strong>{title}</strong><p>{text}</p><label><input type="checkbox" checked={!!d.checks[i]} onChange={e=>update({...d,checks:d.checks.map((v,n)=>n===i?e.target.checked:v)})}/>위 내용을 확인하고 이해했습니다.</label></div></section>)}<small>필수 확인 항목 {d.checks.filter(Boolean).length} / 3 완료</small></>}
 {error&&<p role="alert">{error}</p>}
 <div className="obActions"><button className="secondary" disabled={!index} onClick={()=>move(-1)}>이전</button>{retry&&<button onClick={()=>perform(cancelRetry)}>재진단 취소</button>}<button className="primary" disabled={!ready} onClick={()=>{if(index<pages.length-1)move(1);else perform(()=>{finish(d,retry);if(!retry)history.replaceState(null,'',location.pathname+'#/')})}}>{page==='P3'?'진단 결과 확인':page==='notice'?'알파 아카데미 시작하기':page==='result'&&retry?'결과 적용하기':'다음'}</button></div>
 </main></div>
}
export function OnboardingGate({children}:{children:(returnToSettings:boolean)=>ReactNode}){
 const [,refresh]=useState(0),[settings,setSettings]=useState(false)
 useLayoutEffect(()=>{
  const rerender=()=>refresh(i=>i+1)
  function sync(e:StorageEvent){if(e.key===profileKey||e.key===null)rerender()}
  window.addEventListener(profileKey,rerender);window.addEventListener('storage',sync)
  window.addEventListener(learningChanged,rememberAccess)
  try{const initial=read();if(!initial.profile&&!initial.draft)saveDraft(fresh(),false);if(localStorage.getItem('alpha-theme')==='dark')document.documentElement.dataset.theme='dark';rememberAccess()}catch{}
  return ()=>{window.removeEventListener(profileKey,rerender);window.removeEventListener('storage',sync);window.removeEventListener(learningChanged,rememberAccess)}
 },[])
 let state:ReturnType<typeof read>={}
 let unreadable=false
 try{state=read()}catch{unreadable=true}
 const retry=!!state.profile&&!!state.retry
 useEffect(()=>{if(retry)setSettings(true);else if(!state.profile)setSettings(false)},[retry,!!state.profile])
 if(unreadable)return <main role="alert">투자 프로필을 불러오지 못했어요. 브라우저 저장소를 확인한 뒤 새로고침해 주세요.</main>
 if(!state.profile||retry)return <Survey draft={(retry?state.retry:state.draft)??fresh()} previous={state.profile}/>
 return <>{children(settings)}</>
}
