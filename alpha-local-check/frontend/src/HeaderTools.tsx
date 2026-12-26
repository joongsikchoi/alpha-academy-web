import {useLayoutEffect,useState} from 'react'
import {Moon,Sun} from 'lucide-react'

const labels={connected:'서버 연결됨',checking:'연결 확인 중',offline:'오프라인 모드'}
export function ServerStatus({state}:{state:keyof typeof labels}){
 return <span className={'serverStatus '+state} role="status"><i aria-hidden="true"/>{labels[state]}</span>
}
export function ThemeSwitch(){
 const [dark,setDark]=useState(()=>{try{return localStorage.getItem('alpha-theme')==='dark'}catch{return false}})
 useLayoutEffect(()=>{
  const theme=dark?'dark':'light'
  document.documentElement.dataset.theme=theme
  try{localStorage.setItem('alpha-theme',theme)}catch{}
 },[dark])
 const label=dark?'라이트 모드로 전환':'다크 모드로 전환'
 return <button className="themeSwitch" aria-label={label} title={label} onClick={()=>setDark(!dark)}>{dark?<Sun/>:<Moon/>}</button>
}
