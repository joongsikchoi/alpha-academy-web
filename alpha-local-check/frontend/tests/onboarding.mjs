import assert from 'node:assert/strict'
import {createServer} from 'vite'

const server = await createServer({server:{middlewareMode:true},appType:'custom'})
try {
 const {match,traits,path} = await server.ssrLoadModule('/src/onboarding/model.ts')
 const winners = new Set()
 for(let p1=0;p1<4;p1++){
  for(let p2=0;p2<6;p2++){
   for(let p3=0;p3<6;p3++){
    const answers = {K1:0,P1:p1,P2:p2,P3:p3}
    const scores = traits.map((_,i)=>
     Number([[0,1,2],[3],[5],[4]][p1].includes(i))+2*Number(i===p2)+2*Number(i===p3))
    const maximum = Math.max(...scores)
    const winner = scores[p2]===maximum?p2:scores.indexOf(maximum)
    const result = match(answers)
    assert.equal(result.persona,traits[winner][0])
    assert.deepEqual(match(answers),result)
    winners.add(result.persona)
   }
  }
 }
 assert.equal(winners.size,6)
 for(const self of [0,1,2])for(let k2=0;k2<4;k2++)for(let k3=0;k3<4;k3++){
  const answers = {K1:self,K2:k2,K3:k3,P1:0,P2:0,P3:0}
  assert.equal(path(answers).length,self===0?4:6)
  assert.equal(match(answers).level,self!==0&&k2===1&&k3===2?'경험자':'입문자')
 }
 assert.throws(()=>match({K1:1,P1:0,P2:0,P3:0}))
 console.log('PASS 144 matching combinations, 48 knowledge combinations, incomplete input')
} finally {
 await server.close()
}
