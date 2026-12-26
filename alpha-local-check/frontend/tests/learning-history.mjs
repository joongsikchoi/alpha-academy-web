import assert from 'node:assert/strict'
import {createServer} from 'vite'

const server=await createServer({server:{middlewareMode:true},appType:'custom'})
try{
 const {historicalExamples}=await server.ssrLoadModule('/src/learning/mockData.ts')
 const {getLearningData,learningSummary}=await server.ssrLoadModule('/src/learning/progress.ts')
 const visit={...historicalExamples[0],legacyCompleted:true,lastStudiedAt:'2026-12-10T00:00:00Z',lastPosition:'1-1',completedPages:['1-1','1-1']}
 const finished={...historicalExamples[1],completedAt:'2026-12-09T00:00:00Z',lastStudiedAt:'2026-12-09T00:00:00Z'}
 const raw=JSON.stringify({records:[...historicalExamples,visit,finished,{...visit,userId:'another'}],attempts:{}})
 // A read-only adapter also verifies that displaying legacy history doesn't rewrite it.
 globalThis.localStorage={getItem:()=>raw}
 const data=getLearningData(),s=learningSummary(data)
 assert.equal(s.total,11)
 assert.equal(s.lessonTotal,69)
 assert.equal(s.done,1)
 assert.equal(s.lessonDone,1)
 assert.equal(s.resume.position,'1-2')
 assert.equal(s.review.courseId,finished.courseId)
 assert.equal(learningSummary(data,['course-1']).review,null)
 globalThis.localStorage={getItem:()=>null}
 assert.equal(getLearningData().records.length,0)
 globalThis.localStorage={getItem:()=>'{'}
 assert.equal(getLearningData().historyUnavailable,true)
 console.log('PASS legacy mixed records, lesson deduplication, course permissions, empty and unreadable storage')
}finally{await server.close()}
