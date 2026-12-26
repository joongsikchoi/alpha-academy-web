import assert from 'node:assert/strict'
import {createServer} from 'vite'

const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
try{
 const load=path=>server.ssrLoadModule('/src/'+path+'.ts')
 const {learningDemo:{quizzes,courses}}=await load('learning/mockData')
 const {grade,complete}=await load('learning/exam/model')
 const {accepts}=await load('learning/exam/grading')
 const {submitExam,examEpoch,examHistory,resetLearning}=await load('learning/progress')
 const {profileKey,read,rememberAccess}=await load('onboarding/store')
 const pages=courses.flatMap(c=>c.pages.map(p=>p.id))
 assert.equal(pages.length,69)
 const all=quizzes.flatMap(q=>q.exam.sets.flatMap(s=>s.questions))
 assert.equal(all.length,260)
 assert.equal(new Set(all.map(q=>q.id)).size,260)
 const exam=quizzes.find(q=>q.type==='final').exam
 const questions=exam.sets.flatMap(s=>s.questions)
 assert.deepEqual(['choice','multi','short'].map(type=>questions.filter(q=>q.type===type).length),[24,15,1])
 assert.equal(questions.filter(q=>q.images?.length===3).length,5)
 assert.equal(questions.filter(q=>q.image).length,5)
 const answer=q=>q.answer??Object.fromEntries(q.fields.map(f=>[f.id,f.answer]))
 function attempt(quiz,sequence,count){
  const {sets,passScore,version}=quiz.exam,set=sets[(sequence-1)%sets.length]
  const answers=Object.fromEntries(set.questions.slice(0,count).map(q=>[q.id,answer(q)]))
  return {id:crypto.randomUUID(),quizId:quiz.id,courseId:quiz.courseId,set,passScore,version,sequence,answers}
 }
 const final=quizzes.find(q=>q.type==='final')
 for(const [i,set] of exam.sets.entries()){
  assert.equal(set.questions.length,20)
  for(const n of [0,13,14,15,20]){
   const result=grade(attempt(final,i+1,n))
   assert.equal(result.score,n*5)
   assert.equal(result.passed,n>=14)
  }
  for(const q of set.questions){
   assert(q.explanation&&q.lessons.length&&q.lessons.every(id=>pages.includes(id)))
   if(!q.fields)continue
   const a=answer(q)
   for(const f of q.fields){
    assert(accepts(f.grading,f.answer))
    for(const wrong of [' ','잘못된 답']){
     const partial={...a,[f.id]:wrong}
     assert.equal(!!complete(q,partial),!!wrong.trim())
     assert.equal(grade({set,answers:{[q.id]:partial}}).marks[q.id].points,0)
    }
   }
  }
 }
 const rule=(id,n)=>questions.find(q=>q.id==='final-'+id).fields[n].grading
 assert(accepts(rule('B13',0),'10000억원'))
 assert(accepts(rule('A19',0),'-440'))
 assert(!accepts(rule('A19',0),'440'))
 assert(accepts(rule('A15',1),'17.647'))
 assert(!accepts(rule('A15',1),'17.7'))
 const last=questions.at(-1).grading
 for(const sep of [',','/','·','및','와','과'])assert(accepts(last,'fomo '+sep+' 소문 매매'))
 for(const bad of ['FOMO','소문 매매 FOMO','FOMO, FOMO','소문 매매, 기타'])assert(!accepts(last,bad))

 const store=new Map()
 globalThis.window=new EventTarget()
 Object.defineProperty(globalThis,"navigator",{value:{},configurable:true})
 globalThis.localStorage={getItem:key=>store.get(key)??null,setItem:(key,v)=>store.set(key,v),removeItem:key=>store.delete(key)}
 localStorage.setItem(profileKey,JSON.stringify({profile:{answers:{K1:2,K2:1,K3:2,P1:1,P2:1,P3:1},free:false,final:false,courses:[]},notice:{completed:'2026-01-01'}}))
 const epoch=examEpoch()
 for(const [i,quiz] of quizzes.filter(q=>q.courseId).entries()){
  assert(!read().profile.final)
  await submitExam(attempt(quiz,1,7),epoch)
  rememberAccess()
  assert.equal(read().profile.final,i===10)
 }
 await submitExam(attempt(quizzes[0],2,0),epoch)
 rememberAccess()
 assert(read().profile.final)
 const a=attempt(final,1,14)
 await submitExam(a,epoch)
 await submitExam(a,epoch)
 await assert.rejects(submitExam(attempt(final,1,15),epoch))
 await submitExam(attempt(final,2,13),epoch)
 await submitExam(attempt(final,3,20),epoch)
 assert.deepEqual(examHistory('final').map(r=>[r.set.id,r.score]),[['A',70],['B',65],['A',100]])
 assert.deepEqual(examHistory('final')[0].answers,a.answers)
 assert.equal(examHistory(quizzes[0].id).length,2)
 await resetLearning()
 assert.equal(examHistory('final').length,0)
 await assert.rejects(submitExam(a,epoch))
 console.log('PASS comprehensive quiz: bank, lessons, grading, access, history, reset')
}finally{await server.close()}
