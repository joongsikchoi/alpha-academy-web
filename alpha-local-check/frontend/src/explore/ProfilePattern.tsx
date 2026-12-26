export function ProfilePattern({index}:{index:number}){
 const graphics=[
 <><path d="M9 148h23v-26H9z M49 148h23v-40H49z M89 148h23V87H89z M129 148h23V68h-23z M169 148h23V49h-23z" fill="currentColor" stroke="none"/><path d="M5 105Q91 94 205 22"/></>,
 <><circle cx="107" cy="90" r="69"/><circle cx="107" cy="90" r="44"/><path d="M107 16v148M31 90h151"/></>,
 <><path d="M4 136Q126 133 206 19M4 35Q83 129 206 137"/><path d="M4 148Q124 143 206 49" strokeDasharray="5 7"/></>,
 <><path d="m3 119 35-22 30 8 34-46 30 16 35-36 38 12M3 124Q105 93 206 97"/><circle cx="129" cy="79" r="28"/><path d="m149 99 30 34"/></>,
 <><path d="m4 129 30-22 21 11 27-43 25 19 25-20 19 9 34-49 22-10"/><path d="M4 72h201" strokeDasharray="7 7"/></>,
 <>{[82,145,110,169].map((v,i)=><g key={v}><path d={'M16 '+(37+i*31)+'h'+v} strokeWidth="9"/><path d={'M16 '+(47+i*31)+'h'+(180-v/2)} strokeWidth="3"/></g>)}</>
 ]
 return <svg className="ixPattern" aria-hidden="true" viewBox="0 0 212 180" fill="none" stroke="currentColor" strokeWidth="3">{graphics[index]}</svg>
}
