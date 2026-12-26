import {personas} from '../data'
const profile=[
 ['워런 버핏','Warren Buffett','기업의 본질적 가치','기업이 오랫동안 이익을 낼 수 있는 이유를 살펴봐요. 경쟁사가 쉽게 따라 하기 어려운 강점에 주목해요.','가치 투자|장기 투자|경쟁 우위'],
 ['레이 달리오','Ray Dalio','경제 사이클과 균형','금리와 신용이 변할 때 자산들이 어떻게 반응하는지 비교해요. 서로 다른 위험이 한곳에 모여 있는지도 살펴봐요.','거시경제|위험 분산|경제 사이클'],
 ['캐시 우드','Cathie Wood','기술 혁신과 미래 성장','새 기술이 비용을 낮추고 사람들의 선택을 어떻게 바꾸는지 살펴봐요. 기술의 확산 속도와 시장의 변화를 함께 읽어요.','혁신 기술|성장 투자|미래 산업'],
 ['마이클 버리','Michael Burry','가격과 내재가치','시장의 기대가 기업의 가격에 어떻게 반영됐는지 따져봐요. 재무제표에서 그 기대와 어긋나는 단서를 찾아요.','저평가|역발상|시장 분석'],
 ['리처드 데니스','Richard Dennis','규칙 기반 추세 추종','가격이 일정한 범위를 벗어나는 흐름을 관찰해요. 미리 정한 규칙을 서로 다른 시장에 일관되게 적용해요.','추세 추종|매매 규칙|시스템 투자'],
 ['클리프 애스니스','Cliff Asness','데이터 기반 팩터 투자','가치와 모멘텀처럼 여러 종목에서 반복되는 특성을 비교해요. 오랜 기간의 데이터로 그 패턴을 점검해요.','팩터 투자|퀀트 분석|정량적 데이터']
]

const ids=['warren-buffett','ray-dalio','cathie-wood','michael-burry','richard-dennis','cliff-asness']
const lenses=['기업 가치','거시경제','혁신 성장','저평가 분석','추세 추종','팩터 투자']
export const approaches=['기업·시장 분석형','규칙 기반 퀀트형']
const portraits=import.meta.glob<string>('../assets/portraits/*.webp',{eager:true,query:'?url',import:'default'})
const figures=import.meta.glob<string>('../landing/assets/figures/*.webp',{eager:true,query:'?url',import:'default'})
import dennis from '../landing/assets/dennis.webp'
import asness from '../landing/assets/asness.webp'
export const investors=profile.map(([name,english,philosophy,description,tags],i)=>({
 id:ids[i],order:i+1,name,english,philosophy,description,keywords:tags.split('|'),lens:lenses[i],approach:approaches[i<4?0:1],
 color:personas[i]?.color??(i===4?'#7659B5':'#527486'),
 portrait:i<4?portraits['../assets/portraits/'+ids[i]+'.webp']:i===4?dennis:asness,
 figure:figures['../landing/assets/figures/'+i+'.webp']
}))
export type Investor=typeof investors[number]
