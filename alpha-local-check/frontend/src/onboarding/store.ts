import {learningDemo} from '../learning/mockData'
import {examHistory,getAttempt,getLearningData,hasLearningHistory} from '../learning/progress'
import {fresh,match,path,valid,type Draft,type Answers} from './model'

export const profileKey='aa-investment-profile-v1:'+learningDemo.userId
export type Profile=ReturnType<typeof match>&{answers:Answers;free:boolean;courses:string[];final:boolean;created:string;updated:string|null;version:number}
type Notice={checks:boolean[];version:number;completed:string}
type State={profile?:Profile;notice?:Notice;draft?:Draft;retry?:Draft}
function restoreDraft(raw:Draft):Draft{
 const d=fresh(),answers=raw.answers??{}
 for(const q of path(answers))if(valid(answers,q))d.answers[q]=answers[q]
 d.page=raw.page??'K1'
 d.checks=d.checks.map((_,i)=>raw.checks?.[i]===true)
 return d
}
export function read():State{
 const s:State=JSON.parse(localStorage.getItem(profileKey)??'{}')??{}
 if(s.draft)s.draft=restoreDraft(s.draft)
 if(s.retry)s.retry=restoreDraft(s.retry)
 if(s.profile){
  // Preserve stored history if a profile from a different schema cannot be interpreted.
  const p=s.profile
  if(!p.answers||!path(p.answers).every(q=>valid(p.answers,q))||!s.notice?.completed)throw Error('저장된 프로필을 읽을 수 없습니다.')
  s.profile={...match(p.answers),...p,courses:Array.isArray(p.courses)?p.courses:[],free:p.free??p.level==='경험자'}
 }
 return s
}
function write(s:State){localStorage.setItem(profileKey,JSON.stringify(s));window.dispatchEvent(new Event(profileKey))}
export function saveDraft(d:Draft,retry:boolean){const s=read();if(retry!==Boolean(s.profile))throw Error('투자 프로필이 변경되었습니다.');write({...s,[retry?'retry':'draft']:d})}
export function cancelRetry(){const s=read();delete s.retry;write(s)}
export function clearProfile(){localStorage.removeItem(profileKey);window.dispatchEvent(new Event(profileKey))}
function access(p:Profile){
 const data=getLearningData(),allowed=new Set(p.courses),passed=new Set<string>()
 if(data.courses.length)allowed.add(data.courses[0].id)
 if(hasLearningHistory()){
  for(const r of data.records){
   const demo=learningDemo.records.find(d=>d.courseId===r.courseId)
   if(r.userId===data.userId&&r.status!=='not-started'&&(!demo||demo.lastStudiedAt!==r.lastStudiedAt||r.completedPages?.length))allowed.add(r.courseId)
  }
 }
 for(const q of data.quizzes){
  if(!q.courseId)continue
  const history=examHistory(q.id)
  if(history.length||getAttempt(q.id))allowed.add(q.courseId)
  if(history.some(r=>r.passed)){
   passed.add(q.courseId)
   const next=data.courses[data.courses.findIndex(c=>c.id===q.courseId)+1]
   if(next)allowed.add(next.id)
  }
 }
 return {...p,courses:p.free?data.courses.map(c=>c.id):[...allowed],final:p.free||p.final||passed.size===data.courses.length}
}
export function rememberAccess(){const s=read();if(!s.profile)return;const p=access(s.profile);if(p.final!==s.profile.final||p.courses.length!==s.profile.courses.length)write({...s,profile:p})}
export function finish(d:Draft,retry:boolean){
 const s=read(),now=new Date().toISOString(),result=match(d.answers)
 const saved=retry?s.retry:s.draft
 if(!saved||saved.page!==d.page||JSON.stringify(saved.answers)!==JSON.stringify(d.answers)||saved.checks.some((v,i)=>v!==d.checks[i]))throw Error('다른 창에서 진단 내용이 변경되었습니다.')
 if(retry!==Boolean(s.profile)||d.page!==(retry?'result':'notice'))throw Error('진단 단계를 다시 확인해 주세요.')
 if(!retry&&(d.checks.length!==3||!d.checks.every(Boolean)))throw Error('필수 항목을 모두 확인해 주세요.')
 const old=s.profile
 const profile=access({...result,answers:{...d.answers},created:old?.created??now,updated:retry?now:null,version:1,free:!!old?.free||result.level==='경험자',courses:old?.courses??[],final:old?.final??false})
 write({profile,notice:retry?s.notice:{checks:[...d.checks],version:1,completed:now}})
}
