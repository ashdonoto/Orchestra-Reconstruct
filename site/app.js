import {instruments,download,midi} from './midi.js'
import {start,halt,jump,refresh,active,volume} from './sound.js'
const $=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)]
const data=await fetch('./passage.json').then(r=>r.json()), notes=data.notes
const palette=['#65e8ca','#73b5ff','#ffbe73','#ff8498','#d7ed85','#66d5ef']
const paths={
 arrow:'M4 12h16m-6-6 6 6-6 6',down:'M12 4v16m-6-6 6 6 6-6',
 listen:'M3 15v-3a9 9 0 0 1 18 0v3M3 15a2 2 0 0 1 2-2h2v8H5a2 2 0 0 1-2-2zM21 15a2 2 0 0 0-2-2h-2v8h2a2 2 0 0 0 2-2z',
 play:'M6 4L20 12 6 20Z',pause:'M6 5H10V19H6ZM14 5H18V19H14Z',stop:'M5 5H19V19H5Z',
 wave:'M3 10v4m4-9v14m5-17v20m5-16v12m4-8v4',
 video:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M10 8l6 4-6 4z',
 layers:'M2 8l10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5',check:'M4 12l5 5L20 6',
 hint:'M9 21h6M9 17c0-3-4-4-4-9a7 7 0 0 1 14 0c0 5-4 6-4 9z',
 reset:'M3 4v6h6M3 10a9 9 0 1 1 2 8',save:'M12 3v12M7 10l5 5 5-5M4 15v5h16v-5',
 loop:'M3 11V8a3 3 0 0 1 3-3h14l-3-3m3 3-3 3M21 13v3a3 3 0 0 1-3 3H4l3 3m-3-3 3-3',
 menu:'M3 6h18M3 12h18M3 18h18'
}
function icon(k){return '<svg viewBox="0 0 24 24" fill="'+(['play','pause','stop'].includes(k)?'currentColor':'none')+'" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+paths[k]+'"/></svg>'}
all('i[data-i]').forEach(i=>i.innerHTML=icon(i.dataset.i))
let toast
function message(t){clearTimeout(toast);$('#toast').textContent=t;toast=setTimeout(()=>$('#toast').textContent='',2500)}
function menu(open){$('#navlinks').classList.toggle('show',open);$('#menu').setAttribute('aria-expanded',open)}
$('#menu').onclick=()=>menu(!$('#navlinks').classList.contains('show'))
all('nav a').forEach(a=>a.onclick=()=>{menu(false);halt()})
document.addEventListener('keydown',e=>{if(e.key==='Escape'){menu(false);halt()}})
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches
const pitch=p=>['C','C♯','D','D♯','E','F','F♯','G','G♯','A','A♯','B'][p%12]+(Math.floor(p/12)-1)
const counts=m=>Array.from({length:Math.max(...notes.map(n=>n[m]))},(_,i)=>notes.filter(n=>n[m]===i+1).length)
const dot=c=>'<i class="dot" style="--col:'+c+'"></i>'
function setPress(el,v){el.setAttribute('aria-pressed',String(v))}
function mark(group,k,field='m'){all(group+' button').forEach(b=>setPress(b,b.dataset[field]===k))}
function slider(s){s.style.setProperty('--v',100*s.value/s.max+'%')}
function roll(id,interactive=false){
 const root=$('#'+id)
 root.innerHTML='<span class="measure">4/4</span><div class="ruler"><span>1</span><span>2</span><span>3</span><span>4</span></div><div class="pitchkeys" aria-hidden="true"></div><div class="field"></div>'
 const field=root.querySelector('.field'),keys=root.querySelector('.pitchkeys')
 for(let i=70;i>=47;i--){
  const name=pitch(i),black=name.includes('♯')
  keys.insertAdjacentHTML('beforeend','<span class="'+(black?'black':'')+'">'+(i%12===0?name:'')+'</span>')
  field.insertAdjacentHTML('beforeend','<div class="shade '+(black?'dark':'')+'" style="top:'+((70-i)/24*100)+'%"></div>')
 }
 const els=notes.map(n=>{
  const el=document.createElement(interactive?'button':'div')
  el.className='note'
  el.style.cssText='--x:'+n.start/76.8+';--len:'+(n.end-n.start)/76.8+';--y:'+(70-n.pitch)
  const info='第 '+(1+Math.floor(n.start/1920))+' 小節第 '+(n.start%1920/480+1)+' 拍，'+pitch(n.pitch)
  el.title=info;el.dataset.id=n.id
  if(interactive){el.setAttribute('aria-label',info);setPress(el,false);el.onclick=()=>pick(n)}
  field.append(el);return el
 })
 const cursor=document.createElement('div');cursor.className='cursor';cursor.hidden=true;field.append(cursor)
 function paint(m,animate=false){
  els.forEach((el,i)=>{
   el.style.setProperty('--note',m==='Original'?'#a7bdce':palette[notes[i][m]-1])
   el.style.transitionDelay=animate?notes[i].start/8+'ms':'0ms'
   if(animate)setTimeout(()=>el.style.transitionDelay='0ms',1300)
  })
 }
 paint('Original')
 let last=''
 function draw(p){
  cursor.hidden=p.pos===0&&!p.playing
  cursor.style.left='calc('+p.pos*12.5+'% - 1px)'
  const beat=Math.floor(p.pos*2)+'-'+p.playing
  if(beat!==last){
   last=beat
   els.forEach((el,i)=>el.classList.toggle('live',p.playing&&notes[i].start<=p.pos*960&&notes[i].end>p.pos*960&&(!p.hear||p.hear(notes[i]))))
  }
  if(interactive&&p.playing&&root.scrollWidth>root.clientWidth){
   const x=cursor.offsetLeft
   if(x>root.scrollLeft+root.offsetWidth-56||x<root.scrollLeft)root.scrollLeft=Math.max(0,x-110)
  }
 }
 return {root,els,paint,draw}
}
const hero=roll('heroRoll'),mini=roll('miniRoll'),pickView=roll('pickRoll',true),compare=roll('comparisonRoll'),mix=roll('mixRoll')
const basePlan=()=>notes.map(n=>({n,inst:'horn'}))
const perf=(view)=>({pos:0,playing:false,loop:false,plan:basePlan,levels:()=>[1],message,draw(){view.draw(this)}})
function controls(id,view){
 const p=perf(view),bar=$('#'+id)
 bar.innerHTML='<button class="play" aria-label="播放">'+icon('play')+'</button><button class="stop" aria-label="停止">'+icon('stop')+'</button><time>0:00 / 0:08</time><input type="range" min="0" max="8" step="0.01" value="0" aria-label="播放進度"><button class="loop" aria-pressed="false" title="循環播放" aria-label="循環播放">'+icon('loop')+'</button>'+(id==='studioBar'?'':'<span class="tempo">120 BPM</span>')
 const play=bar.querySelector('.play'),seek=bar.querySelector('input'),loop=bar.querySelector('.loop')
 play.onclick=()=>p.playing?halt(false):start(p,p.pos)
 bar.querySelector('.stop').onclick=()=>{halt();p.pos=0;p.draw()}
 loop.onclick=()=>{p.loop=!p.loop;setPress(loop,p.loop);refresh(p)}
 seek.oninput=()=>jump(p,Number(seek.value))
 p.draw=function(){
  view.draw(p)
  if(play.dataset.playing!==String(p.playing)){
   play.dataset.playing=p.playing
   play.innerHTML=icon(p.playing?'pause':'play')
   play.setAttribute('aria-label',p.playing?'暫停':'播放')
  }
  bar.querySelector('time').textContent='0:0'+Math.floor(p.pos)+' / 0:08'
  seek.value=p.pos;slider(seek);setPress(loop,p.loop)
 }
 p.draw();return p
}
const topPlayer=controls('heroBar',hero),cmp=controls('compareBar',compare),daw=controls('studioBar',mix)
function legend(el,m,short=false){
 const a=counts(m)
 $(el).innerHTML=a.map((count,i)=>'<span>'+dot(m==='Original'?'#a7bdce':palette[i])+(m==='Original'?'原軌':'P'+(i+1))+(short?'':' · '+count+' 音')+'</span>').join('')+(short?'<small>39 個音符 · 4 小節</small>':'')
}
let colorTimer
function heroMode(m,animate=false){
 clearTimeout(colorTimer);mark('#heroModes',m);hero.paint(m,animate);legend('#heroLegend',m,true)
}
heroMode('Original')
if(reduced)heroMode('Graph')
else colorTimer=setTimeout(()=>heroMode('Graph',true),650)
all('#heroModes button').forEach(b=>b.onclick=()=>heroMode(b.dataset.m))
let separated=false,tinted=false
function analogy(){
 $('#land').classList.toggle('split',separated);$('#land').classList.toggle('tinted',tinted)
 $('#artName').textContent=separated?'獨立圖層':'合併圖片';$('#musicName').textContent=separated?'五條候選旋律':'混合 MIDI'
 $('#split').innerHTML=icon('layers')+(separated?'合併圖層':'拆開圖層')
 $('#tint').textContent=tinted?'還原顏色':separated?'只換天空和 P1 的顏色':'替整體換色'
 mini.paint(separated?'Graph':'Original')
 mini.els.forEach((el,i)=>{if(tinted&&(!separated||notes[i].Graph===1))el.style.setProperty('--note','#ff9468')})
 $('#layerText').textContent=separated?'現在可以只選天空，也可以只選第一條旋律。':'試著換色，然後拆開圖層再試一次。'
}
$('#split').onclick=()=>{separated=!separated;tinted=false;analogy()}
$('#tint').onclick=()=>{tinted=!tinted;analogy()}
const game=perf(pickView),selected=new Set(),target=notes.filter(n=>n.Graph===1)
let moves=0,began=0,solved=false,mode='',hinted=-1
const feedback=t=>$('#feedback').textContent=t
function timeGame(){
 if(!began||solved)return
 const s=Math.floor((performance.now()-began)/1000)
 $('#timer').textContent=[Math.floor(s/60),s%60].map(i=>String(i).padStart(2,'0')).join(':')
}
setInterval(timeGame,500)
function action(){if(!began)began=performance.now();moves++;$('#moves').textContent=moves+' 次操作'}
function paintPicks(){
 pickView.els.forEach((el,i)=>{el.classList.toggle('selected',selected.has(i));setPress(el,selected.has(i));el.classList.toggle('tip',hinted===i)})
 $('#chosen').textContent=selected.size+' / '+target.length
 $('#listenPick').disabled=$('#changeSome').disabled=!selected.size
}
function pick(n){
 halt();action();hinted=-1
 if(selected.has(n.id))selected.delete(n.id);else selected.add(n.id)
 paintPicks()
 const right=target.filter(n=>selected.has(n.id)).length
 solved=right===target.length&&selected.size===target.length
 feedback(solved?'找到示範旋律的全部 7 個音！試著只替這些音換上大提琴。':selected.size>=7?'你選的音有 '+right+' 個符合指定旋律。按提示找出下一個線索。':'已選 '+selected.size+' 個音。可先聽選取的音，再和目標比較。')
}
function clearPicks(reset){
 halt();selected.clear();hinted=-1;solved=false
 if(reset){began=0;moves=0;$('#moves').textContent='0 次操作';$('#timer').textContent='00:00';pickView.root.scrollLeft=0}
 else action()
 paintPicks();feedback('指定目標為 Graph P1 的 7 個音，並非人工標準答案。')
}
$('#clear').onclick=()=>clearPicks(false);$('#restart').onclick=()=>clearPicks(true)
$('#hint').onclick=()=>{
 halt();action()
 const miss=target.find(n=>!selected.has(n.id)),extra=notes.find(n=>selected.has(n.id)&&n.Graph!==1),n=miss||extra
 if(!n){feedback('你已經找齊了！');return}
 hinted=n.id;paintPicks();const el=pickView.els[hinted]
 el.scrollIntoView({block:'nearest',inline:'center',behavior:reduced?'instant':'smooth'})
 feedback(el.title+'。'+(miss?'試試點選虛線框裡的音。':'這個音不屬於示範旋律，試著取消選取。'))
}
const gameActions={
 listenTarget:['目標是第一聲部，先記住開頭先升再降的三個音。',n=>n.Graph===1,()=>false],
 listenAll:['原始法國號，四小節共 39 個音。',()=>true,()=>false],
 listenPick:['只播放你選取的音。',n=>selected.has(n.id),()=>false],
 changeSome:['選取的音改用大提琴，其他音維持法國號。',()=>true,n=>selected.has(n.id)],
 changeAll:['整軌都變成大提琴了，連其他旋律的音色也一起改了。',()=>true,()=>true]
}
const gameDraw=game.draw.bind(game)
game.draw=()=>{gameDraw();Object.keys(gameActions).forEach(id=>setPress($('#'+id),game.playing&&mode===id))}
for(const [id,[text,filter,cello]] of Object.entries(gameActions)){
 $('#'+id).onclick=()=>{
  if(game.playing&&mode===id){halt();return}
  halt();mode=id;action();feedback(text)
  const chosen=notes.filter(filter)
  game.plan=()=>chosen.map(n=>({n,inst:cello(n)?'cello':'horn'}))
  game.hear=id==='listenTarget'?()=>false:filter
  start(game,Math.min(...chosen.map(n=>n.start))/960)
 }
}
$('#stopPick').onclick=()=>halt()
let revealTimer
function method(m,animate=false){
 clearTimeout(revealTimer);mark('#methods',m);compare.paint(m,animate);legend('#compareLegend',m)
 $('#counts').textContent=m==='Original'?'1 條原始軌':counts(m).length+' 個候選聲部'
}
method('Original')
all('#methods button').forEach(b=>b.onclick=()=>method(b.dataset.m))
$('#reveal').onclick=()=>{
 halt();method('Original');location.hash='compare'
 revealTimer=setTimeout(()=>method('Graph',!reduced),reduced?0:620)
}
$('#skipGame').onclick=()=>{halt();method('Original')}
const fresh=()=>counts('Graph').map(()=>({inst:'horn',vol:80,solo:false,mute:false}))
let rows=fresh(),side='B',focus=-1
const lanes=$('#lanes')
mix.paint('Graph')
function levels(){
 const some=rows.some(r=>r.solo)
 return rows.map(r=>side==='A'?.8:r.mute||some&&!r.solo?0:r.vol/100)
}
daw.plan=()=>notes.map(n=>({n,channel:n.Graph-1,inst:side==='A'?'horn':rows[n.Graph-1].inst}))
daw.levels=levels;daw.hear=n=>levels()[n.Graph-1]>0
const help=t=>$('#mixHelp').textContent=t
function updateMix(revoice=false){
 mark('#ab',side,'ab')
 const lv=levels()
 rows.forEach((r,i)=>{
  const line=lanes.children[i]
  line.classList.toggle('focused',focus===i)
  setPress(line.querySelector('.lane-name'),focus===i)
  for(const k of ['solo','mute'])setPress(line.querySelector('.'+k),r[k])
  line.querySelector('select').value=r.inst
  const level=line.querySelector('input')
  level.value=r.vol;slider(level);line.querySelector('output').textContent=r.vol+'%'
 })
 mix.els.forEach((el,i)=>{
  const ch=notes[i].Graph-1
  el.classList.toggle('dim',focus>=0&&focus!==ch)
  el.classList.toggle('off',!lv[ch]);el.classList.toggle('bold',focus===ch)
 })
 if(revoice)refresh(daw);else if(active(daw))volume()
}
counts('Graph').forEach((count,i)=>{
 const line=document.createElement('div'),part='P'+(i+1)
 line.className='lane';line.style.setProperty('--col',palette[i])
 line.innerHTML='<button class="lane-name" aria-label="高亮 '+part+'">'+dot(palette[i])+part+'<small>'+count+' 音</small></button><button class="solo" aria-label="'+part+' Solo">Solo</button><button class="mute" aria-label="'+part+' Mute">Mute</button><select aria-label="'+part+' 樂器">'+Object.entries(instruments).map(([k,[cn,en]])=>'<option value="'+k+'">'+cn+' · '+en+'</option>').join('')+'</select><input type="range" min="0" max="100" aria-label="'+part+' 音量"><output class="db"></output>'
 lanes.append(line)
 line.querySelector('.lane-name').onclick=()=>{focus=focus===i?-1:i;updateMix()}
 for(const k of ['solo','mute'])line.querySelector('.'+k).onclick=()=>{
  const revoice=side==='A';side='B'
  rows[i][k]=!rows[i][k]
  if(rows[i][k])rows[i][k==='solo'?'mute':'solo']=false
  updateMix(revoice);help('正在編輯 B。Solo 可同時獨聽多個聲部，Mute 可關閉個別聲部。')
 }
 line.querySelector('select').onchange=e=>{
  side='B';rows[i].inst=e.target.value;updateMix(true)
  help(part+' 已換成'+instruments[rows[i].inst][0]+'。其他聲部的樂器設定不變。')
 }
 line.querySelector('input').oninput=e=>{
  const old=side;side='B';rows[i].vol=Number(e.target.value);updateMix(old==='A');help(part+' 音量 '+rows[i].vol+'%，目前為 B 修改版。')
 }
})
all('#ab button').forEach(b=>b.onclick=()=>{
 side=b.dataset.ab;updateMix(true)
 help(side==='A'?'正在試聽 A，全軌原始法國號。下方保留 B 設定，調整控制項會回到 B。':'正在試聽 B，套用你設定的樂器和音量。')
})
function preset(key){
 halt();side='B';rows=fresh();focus=-1
 const voices={horn:[],cello:['cello'],flute:['flute'],ensemble:['flute','violin','clarinet','harp','cello']}[key]
 voices.forEach((v,i)=>rows[i].inst=v)
 updateMix()
 help({horn:'五個聲部都用法國號。',cello:'P1 的 7 個音換成大提琴，其餘 32 個音仍是法國號。',flute:'平均音高最高的 P1 改用長笛，其他聲部維持法國號。',ensemble:'P1 至 P5 依序使用長笛、小提琴、單簧管、豎琴、大提琴。'}[key])
 start(daw,0)
}
all('[data-preset]').forEach(b=>b.onclick=()=>preset(b.dataset.preset))
$('#quick').onclick=()=>preset('cello')
$('#resetMix').onclick=()=>{halt();daw.pos=0;daw.loop=false;rows=fresh();focus=-1;side='B';daw.draw();updateMix();help('已重置所有設定。五個聲部都使用法國號。')}
$('#saveMix').onclick=()=>{
 download('Orchestra_Graph_B.mid',midi(notes,rows),'audio/midi')
 help('已匯出 B 的 5 軌 MIDI，包含樂器與音量。Solo、Mute 僅供試聽。')
}
updateMix()
const titles=['Link F1','Pairwise F1'],defs=['下一個音有沒有接對？','任兩個音是否分到同一聲部？']
$('#metrics').innerHTML=titles.map((title,i)=>'<div class="metric"><h3>'+title+'<span>'+defs[i]+'</span></h3>'+Object.entries(data.metrics).map(([name,v])=>'<div class="mrow"><span>'+name+'</span><div><i style="--size:'+100*v[i]+'%"></i></div><em>'+v[i].toFixed(4)+'</em></div>').join('')+'</div>').join('')
const observer=new IntersectionObserver(([e])=>{if(e.isIntersecting){e.target.classList.add('animate');observer.disconnect()}})
observer.observe($('#metrics'))
$('#counterData').innerHTML=Object.entries(data.counter).map(([m,r])=>'<span>'+(m==='graph'?'Graph':'Greedy')+'　成本 '+r.cost+'　接對 '+r.hits+' / '+r.links+'</span>').join('')
$('#downloadData').onclick=()=>download('Orchestra_Demo.json',JSON.stringify({ppq:480,bpm:120,firstBar:1,metricOrder:titles,scope:'Dataset C, 8 passages, primary micro. B uses container links.',...data},null,2),'application/json')
