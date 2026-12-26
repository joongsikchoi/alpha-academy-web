import {accepts,type Rule} from './grading'
export type Option={id:string;text:string}
export type Item={
 id:string;order:number;text:string;type:'choice'|'short'|'match'|'multi';choices?:Option[]
 answer?:string;accepted?:string[];pairs?:{label:string;answer:string}[]
 sourceNumber?:number;caseText?:string
 images?:{src:string;title:string;width:number;height:number}[]
 stem?:string;grading?:Rule;explanationOrigin?:string
 fields?:{id:string;sourcePart:number;label:string;answer:string;grading:Rule}[]
 lessons:string[];explanation?:string;points:number;image?:string
}
export type ExamSet={id:string;questions:Item[]}
export type Exam={version:string;passScore:number;sets:ExamSet[]}
export type Answer=string|Record<string,string>
export type Session={id:string;quizId:string;courseId:string|null;sequence:number;set:ExamSet;version:string;passScore:number;startedAt:string;answers:Record<string,Answer>;index:number}
export type Result=Session & {completedAt:string;marks:Record<string,{correct:boolean;points:number}>;score:number;passed:boolean}
export function pairAnswers(value?:Answer){return typeof value==='object'?value:{}}
export function complete(q:Item,value?:Answer){
 if(q.type==='multi')return !!q.fields?.every(f=>pairAnswers(value)[f.id]?.trim())
 return q.type==='match'?!!q.pairs?.every(p=>pairAnswers(value)[p.label]):typeof value==='string'&&!!value.trim()
}
const normalize=(s:string)=>s.normalize('NFKC').replace(/\s+/gu,'').toLowerCase()
export function grade(session:Session):Result{
 let score=0
 const marks=Object.fromEntries(session.set.questions.map(q=>{
  const a=session.answers[q.id]
  const correct=complete(q,a)&&(q.type==='multi'?q.fields!.every(f=>accepts(f.grading,pairAnswers(a)[f.id])):
   q.grading?accepts(q.grading,String(a)):q.type==='match'?q.pairs!.every(p=>pairAnswers(a)[p.label]===p.answer):
   q.type==='choice'?a===q.answer:[q.answer!,...q.accepted??[]].some(v=>normalize(v)===normalize(String(a))))
  const points=correct?q.points:0
  score+=points
  return [q.id,{correct,points}]
 }))
 return {...session,marks,score,passed:score>=session.passScore,completedAt:new Date().toISOString()}
}
