export const instruments={horn:['法國號','French Horn',60],violin:['小提琴','Violin',40],cello:['大提琴','Cello',42],flute:['長笛','Flute',73],clarinet:['單簧管','Clarinet',71],piano:['鋼琴','Piano',0],harp:['豎琴','Harp',46]}
function variable(n){
 const bytes=[n&127]
 while(n>>=7)bytes.unshift(128|(n&127))
 return bytes
}
export function midi(notes,rows){
 const text=s=>Array.from(new TextEncoder().encode(s))
 const track=bytes=>[...text('MTrk'),0,0,bytes.length>>8,bytes.length&255,...bytes]
 const out=[...text('MThd'),0,0,0,6,0,1,0,6,1,224,...track([0,255,81,3,7,161,32,0,255,88,4,4,2,24,8,0,255,47,0])]
 rows.forEach((row,c)=>{
  const inst=instruments[row.inst], name=text('Graph P'+(c+1)+' - '+inst[1])
  const body=[0,255,3,name.length,...name,0,192+c,inst[2],0,176+c,7,Math.round(127*row.vol/100)]
  const events=[]
  for (const n of notes.filter(x=>x.Graph===c+1)){
   events.push([n.start,144+c,n.pitch,n.velocity],[n.end,128+c,n.pitch,0])
  }
  let now=0
  for(const [t,...event] of events.sort((a,b)=>a[0]-b[0]||a[1]-b[1])){
   body.push(...variable(t-now),...event);now=t
  }
  out.push(...track([...body,...variable(7680-now),255,47,0]))
 })
 return new Uint8Array(out)
}
export function download(filename,bytes,type){
 const a=document.createElement('a'),url=URL.createObjectURL(new Blob([bytes],{type}))
 a.href=url;a.download=filename;document.body.append(a);a.click();a.remove()
 setTimeout(()=>URL.revokeObjectURL(url),30000)
}
