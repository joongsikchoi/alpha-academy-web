// 이용약관·개인정보처리방침의 빈칸. 팀이 정한 값을 여기에만 넣으면 두 문서에 같이 들어간다.
// 하나라도 비어 있으면 화면 위에 '검토 중인 초안' 안내가 나온다. 모두 공개되는 정보다.
export const legal={
 operator:'알파팀',   // 운영 주체. 예: 알파 팀
 officer:'최중식',    // 개인정보 보호책임자
 email:'alphaacademy.team2026@gmail.com',      // 문의 이메일
 effective:'2026년 12월 13일'   // 시행일. 예: 2026년 12월 20일
}
export const legalReady=Object.values(legal).every(Boolean)
const blank={operator:'운영 주체',officer:'책임자',email:'문의 이메일',effective:'시행일'}
export const fill=(text:string)=>text.replace(/\{\{(\w+)\}\}/g,(_,k:keyof typeof legal)=>legal[k]||`(정하는 중: ${blank[k]})`)
