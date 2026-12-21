"""Build and check a new polyphonic exercise. No research files needed."""
from pathlib import Path
import json
import mido
from baseline import separate
from evaluation import adjacency, coassign_pairs, prf

ROOT = Path(__file__).resolve().parent
# Each pair is pitch and duration in beats, independently authored for this site.
lines = [
    [(67,1),(69,1),(66,2),(69,3),(67,1),(69,4),(67,4)],
    [(59,2),(62,2),(60,2),(59,2),(62,2),(60,2),(59,2),(62,2)],
    [(55,1),(57,1),(54,2),(57,4),(57,2),(57,2),(55,2),(59,2)],
    [(52,2),(52,2),(52,3),(54,1),(55,2),(54,2),(52,2),(55,2)],
    [(48,2),(50,2),(48,2),(50,2),(52,2),(50,2),(48,2),(50,2)]
]

def exercise():
    notes=[]
    for line in lines:
        start=0
        for pitch,beats in line:
            notes.append(dict(id=len(notes),pitch=pitch,start=start,end=start+480*beats,
                              velocity=84+len(notes)%11,Original=1))
            start+=480*beats
        assert start==7680
    return notes

def export(notes,method):
    mid=mido.MidiFile(type=1,ticks_per_beat=480)
    mid.add_track().append(mido.MetaMessage('set_tempo',tempo=500000))
    for i in sorted({n[method] for n in notes}):
        t=mid.add_track(f'{method} {i}')
        t.append(mido.Message('program_change',channel=i-1,program=60))
        clock=0
        for tick,on,p,v in sorted((n[k],on,n['pitch'],n['velocity']) for n in notes if n[method]==i for k,on in [('start',1),('end',0)]):
            t.append(mido.Message('note_on' if on else 'note_off',channel=i-1,note=p,velocity=v if on else 0,time=tick-clock))
            clock=tick
    mid.save(ROOT/'examples'/f'{method}.mid')

def main():
    notes=exercise()
    for m in ('Greedy','Graph'):
        paths=separate(notes,480,method=m.lower())
        print(m,[[n['pitch'] for n in group] for group in paths])
        assert sorted(n['id'] for path in paths for n in path)==list(range(39))
        for i,path in enumerate(paths,1):
            for n in path:n[m]=i
    for m in ('Original','Greedy','Graph'):export(notes,m)
    ref={n['id']:n['Graph'] for n in notes}
    pred={n['id']:n['Greedy'] for n in notes}
    events=[dict(note_id=n['id'],start_tick=n['start'],pitch=n['pitch']) for n in notes]
    print('Greedy / Graph agreement on exercise only (no ground truth)')
    for fn,inputs in [(adjacency,events),(coassign_pairs,list(ref))]:
        print(fn.__name__,prf(fn(inputs,pred),fn(inputs,ref))['f1'])
    dest=ROOT/'site/passage.json'
    data=json.loads(dest.read_text())
    data.update(notes=notes,source='Original teaching exercise, independent of datasets B and C')
    dest.write_text(json.dumps(data,indent=2)+'\n')

if __name__=='__main__':main()
