const candles=[
 [40,200,17,-1],[82,179,24,1],[124,197,16,-1],[166,173,20,1],
 [208,157,28,1],[250,170,15,-1],[292,160,21,1],[334,139,27,1],
 [376,153,18,-1],[418,135,23,1],[460,146,14,-1],[502,124,25,1],
 [544,110,20,1],[586,123,18,-1],[628,108,26,1],[670,94,18,1],
 [712,105,22,-1],[754,88,25,1],[796,102,18,-1],[838,87,24,1]
]
export function HeroPattern(){
 return <svg className="heroPattern" viewBox="0 0 880 300" preserveAspectRatio="none" aria-hidden="true" focusable="false">
  <defs><pattern id="hero-grid" width="44" height="40" patternUnits="userSpaceOnUse"><path d="M44 0H0V40" fill="none" stroke="currentColor" strokeWidth="1" opacity=".5"/></pattern></defs>
  <rect width="880" height="300" fill="url(#hero-grid)"/>
  {candles.map(([x,y,height,direction])=><g key={x} fill={direction>0?'var(--gold)':'currentColor'} stroke={direction>0?'var(--gold)':'currentColor'}>
   <path d={`M${x} ${y-10}v${height+20}`}/><rect x={x-5} y={y} width="10" height={height}/>
  </g>)}
  <polyline points="0,244 55,225 96,231 146,201 196,207 240,183 280,192 326,165 373,176 425,154 480,163 530,137 580,145 629,121 686,132 735,106 782,119 835,91 880,99" fill="none" stroke="currentColor" strokeWidth="2.5"/>
 </svg>
}
