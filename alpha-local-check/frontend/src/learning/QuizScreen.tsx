import {useState} from 'react'
import {ArrowLeft} from 'lucide-react'
import type {LearningData,Quiz} from './mockData'
import {courseHref,learningHref,quizHref} from './path'
import {ContentBlocks,num} from './CourseScreen'
import {getAttempt,saveAttempt,type Attempt} from './progress'

export function QuizScreen({quiz:q,data}:{quiz:Quiz;data:LearningData}){
 const c=data.courses.find(c=>c.id===q.courseId),back=learningHref(q.unitId??'final'),next=c&&data.courses.find(v=>v.number===c.number+1)
 const saved=getAttempt(q.id)
 const [index,setIndex]=useState(0),[preview,setPreview]=useState<number>(),[busy,setBusy]=useState(false),[error,report]=useState('')
 const valid=q.questions.length>0&&q.questions.every(v=>v.choices.length&&v.choices.some(o=>o.id===v.answer))
 const current=q.questions[index],answers=saved?.answers??{},result=valid&&saved?.completedAt
 async function persist(a:Attempt){setBusy(true);try{await saveAttempt(q,a);return true}catch{report('퀴즈 기록을 저장하지 못했어요.');return false}finally{setBusy(false)}}
 async function advance(){
  if(!valid||!current||!answers[current.id])return
  if(index+1<q.questions.length){setIndex(index+1);return}
  const missing=q.questions.findIndex(v=>!answers[v.id]);if(missing>=0){setIndex(missing);return}
  await persist({startedAt:saved!.startedAt,answers,completedAt:new Date().toISOString(),total:q.questions.length,correct:q.questions.filter(v=>answers[v.id]===v.answer).length})
 }
 return <main className="learningRoom lcPage"><div className="lcCrumb"><a href={back}><ArrowLeft size={16}/>학습실로 돌아가기</a>{c&&<a href={courseHref(c)}>학습 내용으로 돌아가기</a>}</div><small>{c?'COURSE '+num(c.number):'종합 복습'}</small><h1>{q.title}</h1>
 {result?<section className="lcQuizResult"><h2>퀴즈를 완료했어요!</h2><p>맞힌 문제 {saved?.correct} / {saved?.total}</p>{q.questions.map((v,i)=><details key={v.id}><summary>{i+1}. {v.text} · {answers[v.id]===v.answer?'정답':'오답'}</summary><p>{v.explanation}</p>{c&&v.lessonId&&<a href={courseHref(c,v.lessonId)}>관련 학습 보기</a>}</details>)}<div className="lcActions"><button className="secondary" disabled={busy} onClick={async()=>{if(await persist({startedAt:new Date().toISOString(),answers:{}}))setIndex(0)}}>다시 풀기</button>{c&&<a className="primary" href={next?courseHref(next):quizHref(data.quizzes.find(v=>v.type==='final')!)}>{next?'다음 코스 학습하기':'전체 개념 퀴즈'}</a>}<a href={back}>학습실로 돌아가기</a></div></section>:
 <>{valid?<><small>문제 {index+1} / {q.questions.length}</small><progress aria-label="퀴즈 진행률" value={Object.keys(answers).length} max={q.questions.length}/></>:<p>개념 퀴즈를 준비하고 있어요.</p>}
 <div className="lcQuizLayout" key={index}><section><small>{valid?'문제 '+(index+1):'문제 영역'}</small><h2>{valid?current.text:'문제가 등록되면 여기에 표시돼요.'}</h2>{valid&&current.materials&&<ContentBlocks blocks={current.materials}/>}</section><section><h3>{valid?'선택지':'선택지 미리보기'}</h3>{(valid?current.choices:[1,2,3,4].map(n=>({id:String(n),text:'선택지 예시 '+n}))).map((o,i)=><button key={o.id} className="lcChoice" disabled={busy} aria-pressed={valid?answers[current.id]===o.id:preview===i} onClick={()=>{if(!valid){setPreview(i);return}void persist({startedAt:saved?.startedAt??new Date().toISOString(),answers:{...answers,[current.id]:o.id}})}}><b>{i+1}</b>{o.text}</button>)}{!valid&&<small>디자인 예시 · 선택해도 응시 기록은 저장되지 않아요.</small>}</section></div>
 <div className="lcActions"><button className="secondary" disabled={!valid||index===0||busy} onClick={()=>setIndex(index-1)}>이전 문제</button><button className="primary" disabled={!valid||!answers[current?.id]||busy} onClick={advance}>{valid&&index+1<q.questions.length?'다음 문제':'정답 확인'}</button></div></>}<p role="status">{error}</p></main>
}
