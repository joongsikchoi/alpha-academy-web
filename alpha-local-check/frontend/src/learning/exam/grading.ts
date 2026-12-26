export type Rule =
 | {kind:'text'; expected:string; aliases:string[]}
 | {kind:'number'; expected:number; unit:string; precision:number|null; allowBareNumber:boolean; scaleToWon?:number; expectedWon?:number}
 | {kind:'unorderedSet'; expected:string[]; separators:string[]; aliasesPerItem:Record<string,string[]>}

const compact=(s:string)=>s.normalize('NFKC').toLowerCase().replace(/\s+/gu,'').replace(/[−–—](?=\d)/gu,'-')
const money=new Map(Object.entries({원:1,만원:1e4,백만원:1e6,억:1e8,억원:1e8,조:1e12,조원:1e12}))

export function accepts(rule:Rule, input:string){
 if(rule.kind==='text')return [rule.expected,...rule.aliases].some(s=>compact(s)===compact(input))
 if(rule.kind==='unorderedSet'){
  const delimiters=rule.separators.map(s=>s==='공백'?'\\s+':s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'))
  const parts=input.normalize('NFKC').trim().split(new RegExp(delimiters.join('|'),'u')).filter(Boolean).map(compact)
  return parts.length===rule.expected.length&&rule.expected.every(s=>parts.some(p=>[s,...rule.aliasesPerItem[s]??[]].some(a=>compact(a)===p)))
 }
 const parsed=/^([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)([%가-힣]*)$/u.exec(compact(input))
 if(!parsed)return false
 const [,digits,suffix]=parsed
 if(!suffix&&!rule.allowBareNumber)return false
 let value=Number(digits.replace(/,/g,''))
 if(!Number.isFinite(value))return false
 if(suffix&&suffix!==rule.unit){
  const src=money.get(suffix), dest=rule.scaleToWon??money.get(rule.unit)
  if(!src||!dest)return false
  value=value*src/dest
 }
 if(rule.precision!==null)value=Number(value.toFixed(rule.precision))
 return value===rule.expected
}
