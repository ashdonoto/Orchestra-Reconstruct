// One audio clock. Every performance has a cancellable generation and a gain bus.
const length=8, tick=960, cache=new Map()
let ctx, generation=0, owner=null, bus=null, origin=0, nextCycle=0, sources=new Set(), gains=[]
let clock=0, pending=false
function sample(key){
 if(!cache.has(key)){
  cache.set(key,fetch('./audio/'+key+'.mp3').then(r=>{
   if(!r.ok)throw Error(key)
   return r.arrayBuffer()
  }).then(bytes=>new Promise((ok,no)=>ctx.decodeAudioData(bytes,ok,no))).catch(e=>{cache.delete(key);throw e}))
 }
 return cache.get(key)
}
export function cancel(){
 generation++
 clearInterval(clock)
 pending=false
 if(bus){
  const old=bus,t=ctx.currentTime
  old.gain.cancelScheduledValues(t)
  old.gain.setValueAtTime(old.gain.value,t)
  old.gain.linearRampToValueAtTime(0,t+.012)
  for(const src of sources)try{src.stop(t+.014)}catch{}
  setTimeout(()=>old.disconnect(),65)
 }
 bus=null;gains=[];sources=new Set()
}
function locate(){
 if(!pending&&bus&&owner)owner.pos=(Math.max(0,ctx.currentTime-origin))%length
}
function silence(){
 cancel()
 const prev=owner;owner=null
 if(prev){prev.playing=false;prev.draw()}
}
export function halt(reset=true){
 locate()
 if(owner&&reset)owner.pos=0
 silence()
}
export function volume(){
 if(!bus||!owner)return
 owner.levels().forEach((v,i)=>{
  const g=gains[i].gain
  g.setTargetAtTime(v,ctx.currentTime,.008)
 })
}
export function active(p){return p===owner}
export async function start(p,from=0){
 const updating=owner===p
 if(!updating)halt()
 const id=++generation
 if(!updating||!bus){pending=true;p.pos=from??p.pos}
 owner=p;p.playing=true;p.draw()
 try{
  ctx??=new (window.AudioContext||window.webkitAudioContext)()
  const resume=ctx.resume()
  const entries=p.plan()
  if(!entries.length){halt();return}
  const wait=setTimeout(()=>{if(generation===id)p.message('載入樂器音源中…')},500)
  let buffers
  try{
   buffers=await Promise.all(entries.map(({n,inst})=>sample(inst+'-'+n.pitch)))
   await resume
  }finally{clearTimeout(wait)}
  if(id!==generation)return
  if(updating&&from===null)locate()
  const pos=from??p.pos
  cancel()
  p.pos=pos;owner=p
  bus=ctx.createGain();bus.connect(ctx.destination)
  gains=p.levels().map(level=>{const g=ctx.createGain();g.gain.value=level;g.connect(bus);return g})
  const now=ctx.currentTime+.024
  origin=now-pos
  function schedule(base,offset){
   entries.forEach(({n,channel=0},i)=>{
    const a=n.start/tick,b=n.end/tick
    if(b<=offset)return
    const t=base+Math.max(offset,a),end=base+b
    const src=ctx.createBufferSource(),env=ctx.createGain()
    src.buffer=buffers[i];src.connect(env);env.connect(gains[channel])
    const amp=.91*n.velocity/100
    env.gain.setValueAtTime(0,t)
    env.gain.linearRampToValueAtTime(amp,Math.min(t+.012,(t+end)/2))
    env.gain.setValueAtTime(amp,Math.max(end-.028,(t+end)/2))
    env.gain.linearRampToValueAtTime(0,end)
    src.start(t,Math.max(0,offset-a));src.stop(end+.002)
    const owned=sources;owned.add(src)
    src.onended=()=>{owned.delete(src);src.disconnect();env.disconnect()}
   })
  }
  schedule(origin,pos);nextCycle=origin+length
  function update(){
   if(!p.loop&&ctx.currentTime>=origin+length){halt();return}
   if(p.loop&&ctx.currentTime>=nextCycle-.18){
    schedule(nextCycle,0);nextCycle+=length
   }
  }
  update();clock=setInterval(update,40)
 }catch(e){
  if(id!==generation)return
  halt();p.message('音源無法播放，請檢查連線後再按播放。');console.error(e)
 }
}
export function refresh(p){if(active(p))start(p,null)}
export function jump(p,time){
 p.pos=Math.max(0,Math.min(length-.001,time))
 if(active(p))start(p,p.pos)
 p.draw()
}
function animate(){
 if(owner&&bus){locate();owner.draw()}
 requestAnimationFrame(animate)
}
requestAnimationFrame(animate)
document.addEventListener('visibilitychange',()=>{if(document.hidden)halt(false)})
window.addEventListener('pagehide',()=>halt())
