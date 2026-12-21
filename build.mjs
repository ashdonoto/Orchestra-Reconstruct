import {mkdir,copyFile,readFile} from 'node:fs/promises'
import assert from 'node:assert/strict'
const {notes}=JSON.parse(await readFile('site/passage.json'))
assert.equal(notes.length,39)
for(const [key,counts] of Object.entries({Original:[39],Greedy:[8,8,9,7,7],Graph:[7,8,8,8,8]})){
 counts.forEach((n,i)=>assert.equal(notes.filter(x=>x[key]===i+1).length,n))
}
await mkdir('dist/audio',{recursive:true})
const files=['index.html','app.js','style.css','mark.svg','instrument.woff2','font-license.txt','licenses.txt','midi.js','sound.js','passage.json']
for(const i of ['horn','cello','flute','violin','clarinet','harp','piano']){
 for(const p of new Set(notes.map(x=>x.pitch))) files.push('audio/'+i+'-'+p+'.mp3')
}
for(const f of files)await copyFile('site/'+f,'dist/'+f)
console.log(files.length,'files built')
