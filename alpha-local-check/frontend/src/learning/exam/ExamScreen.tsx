import {useEffect,useRef,useState} from 'react'
import {ArrowLeft} from 'lucide-react'
import type {LearningData,Quiz} from '../mockData'
import {courseHref,learningHref} from '../path'
import {examEpoch,examHistory,submitExam} from '../progress'
import {AnswerField,PromptText,CaseText,Statements,splitPrompt,Modal,typeNames} from './Controls'
import {complete,pairAnswers,type Exam,type Session} from './model'
import {Results} from './Results'
import {QuestionMaterial} from './ImageViewer'
import {ExamLegend,ExamNavigation} from './ExamNavigation'
import './exam.css'
import {newRef} from '../../api/ref'

export function ExamScreen({quiz,exam,data}:{quiz:Quiz;exam:Exam;data:LearningData}){
 const c=data.courses.find(c=>c.id===quiz.courseId),records=examHistory(quiz.id)
 const [reviewId,setReviewId]=useState(()=>quiz.type==='final'?new URLSearchParams(location.hash.split('?')[1]).get('finalAttempt')??'':'')
 const result=records.find(r=>r.id===reviewId)??records.at(-1)
 const key='aa-exam-draft:'+data.userId+':'+quiz.id,epoch=examEpoch()
 const [draft,setDraft]=useState<Session|null>(()=>{
  try{const saved=JSON.parse(sessionStorage.getItem(key)||'null');return saved?.epoch===epoch&&saved.draft.sequence===records.length+1?saved.draft:null}catch{return null}
 })
 useEffect(()=>{
  if(quiz.type!=='final')return
  const url=new URL(location.href)
  const [path,query]=url.hash.split('?')
  const params=new URLSearchParams(query)
  if(!params.has('finalAttempt'))return
  params.delete('finalAttempt')
  history.replaceState(history.state,'',path+'?'+params)
 },[quiz.type])
 const [confirm,setConfirm]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('')
 const saving=useRef(false),lastEpoch=useRef(epoch)
 useEffect(()=>{if(lastEpoch.current!==epoch){lastEpoch.current=epoch;sessionStorage.removeItem(key);setDraft(null);setConfirm(false)}},[key,epoch])
 useEffect(()=>{
  if(!draft)return
  function leave(event:Event){
   if(event.type==='beforeunload'){event.preventDefault();(event as BeforeUnloadEvent).returnValue='';return}
   if(!window.confirm('시험을 나가면 작성한 답변이 사라질 수 있어요. 나갈까요?')){
    event.preventDefault();history.replaceState(history.state,'',(event as CustomEvent<HashChangeEvent>).detail.oldURL)
   }else sessionStorage.removeItem(key)
  }
  window.addEventListener('aa-before-route',leave);window.addEventListener('beforeunload',leave)
  return ()=>{window.removeEventListener('aa-before-route',leave);window.removeEventListener('beforeunload',leave)}
 },[!!draft,key])
 function change(value:Session){
  setDraft(value)
  try{sessionStorage.setItem(key,JSON.stringify({epoch,draft:value}));setError('')}catch{setError('임시 저장 공간이 부족해요. 이 화면에서 시험을 계속 풀 수 있어요.')}
 }
 const set=exam.sets[records.length%exam.sets.length]
 function start(){change({id:newRef(),quizId:quiz.id,courseId:quiz.courseId,sequence:records.length+1,set:structuredClone(set),version:exam.version,passScore:exam.passScore,startedAt:new Date().toISOString(),answers:{},index:0})}
 async function finish(){
  if(!draft||saving.current)return
  saving.current=true;setBusy(true)
  try{await submitExam(draft,epoch);setReviewId('');sessionStorage.removeItem(key);setDraft(null);setConfirm(false);setError('');window.scrollTo(0,0)}catch(e){setError(e instanceof Error?e.message:'시험 기록을 저장하지 못했어요.');setConfirm(false)}finally{saving.current=false;setBusy(false)}
 }
 const questions=draft?.set.questions??set.questions,index=draft?.index??0,q=questions[index],answered=questions.filter(q=>complete(q,draft?.answers[q.id])).length
 function go(index:number){if(draft){change({...draft,index});window.scrollTo(0,0)}}
 const showingResult=!!result&&!draft
 const number=<div className="exQuestionNumber"><b>{String(index+1).padStart(2,'0')}</b><span>{typeNames[q.type]}</span></div>
 const {question,rows}=splitPrompt(q)
 const prompt=draft&&<><h2><PromptText text={question}/></h2>{q.caseText&&<CaseText text={q.caseText}/>}{q.type==='multi'&&!q.image&&!q.sourceNumber&&<p className="exSubparts">{q.text.slice(q.stem?.length).trim()}</p>}{!rows.length&&<p>{q.type==='choice'?'선택지 하나를 골라 주세요.':q.type==='short'?'답을 한 줄로 입력해 주세요.':q.type==='multi'?'모든 빈칸에 답을 입력해 주세요.':q.stem?'각 항목에 해당하는 보기를 골라 주세요.':'각 날짜에 해당하는 보기를 골라 주세요.'}</p>}{q.type==='match'&&<><h3>보기</h3><div className="exOptions">{q.choices!.map(o=><span key={o.id} data-used={Object.values(pairAnswers(draft.answers[q.id])).includes(o.id)}>{o.text}</span>)}</div></>}</>
 const answer=draft&&<AnswerField item={q} showFieldLabels={!!q.image||quiz.type==='final'} value={draft.answers[q.id]} change={a=>change({...draft,answers:{...draft.answers,[q.id]:a}})}/>
 return <main className={'learningRoom lcPage exPage'+(draft?' exSolving':'')}>{!showingResult&&<div className="lcCrumb"><a href={learningHref(quiz.unitId??'final')}><ArrowLeft size={16}/>학습실로 돌아가기</a>{c&&<a href={courseHref(c)}>학습 내용으로 돌아가기</a>}</div>}
 <header className="exHead"><div><small>{c?'COURSE '+String(c.number).padStart(2,'0'):'종합'} · 학습 평가{showingResult?' 결과':''}</small><h1>{c?.title??quiz.title}</h1></div>{draft&&<><ExamLegend/><div className="exProgress"><span>답변 완료 <b>{answered} / {questions.length}</b></span><progress aria-label="답변 완료" value={answered} max={questions.length}/></div></>}</header>
 {draft?<><div className="exQuestionBody" key={q.id}>{number}<div className="lcQuizLayout examColumns"><section>{q.image||q.images?.length?<div className="examStem">{prompt}</div>:prompt}<QuestionMaterial item={q}/></section><section className="examAnswers">{rows.length>0&&<><Statements rows={rows}/><p>선택지 하나를 골라 주세요.</p></>}{answer}</section></div></div>
 <ExamNavigation session={draft} go={go} submit={()=>setConfirm(true)}/>
 {confirm&&<Modal title="시험 제출 확인" close={()=>{if(!busy)setConfirm(false)}}><p>{answered===questions.length?'모든 문제에 답변했어요. 시험을 제출할까요?':'아직 답변하지 않은 문제가 '+(questions.length-answered)+'개 남아 있어요.'}</p><p>시험을 제출하면 이후에는 답변을 수정할 수 없습니다.</p><div className="lcActions"><button className="secondary" disabled={busy} onClick={()=>setConfirm(false)}>계속 풀기</button><button className="primary" disabled={busy} onClick={finish}>최종 제출</button></div></Modal>}</>:
 result?<>{records.length>1&&<label className="attemptSelect">응시 기록 <select value={result.id} onChange={e=>setReviewId(e.target.value)}>{records.map(r=><option key={r.id} value={r.id}>{r.sequence}회 · {r.set.id}세트 · {r.score}점</option>)}</select></label>}<Results final={quiz.type==='final'} data={data} key={result.id} exam={exam} r={result} course={c} next={data.courses.find(v=>c&&v.number===c.number+1)} retry={start}/></>:
 <section className="exStart"><h2>시험 안내</h2><p>총 {questions.length}문제 · {questions.reduce((sum,q)=>sum+q.points,0)}점 만점 · 통과 기준 {exam.passScore}점</p><p>{[...new Set(exam.sets.flatMap(set=>set.questions.map(q=>typeNames[q.type])))].join(' · ')}</p><p>시험 제출 이후 정답과 해설을 확인할 수 있어요.</p><button className="primary" onClick={start}>시험 시작하기</button></section>}
 {error&&<p role="alert">{error}</p>}</main>
}
