from collections import defaultdict
from itertools import combinations

def note_order(n):return (n['start_tick'],n['pitch'],n['note_id'])
def adjacency(notes,labels):
    groups=defaultdict(list)
    for n in notes:
        if labels.get(n['note_id']):groups[labels[n['note_id']]].append(n)
    return {(a['note_id'],b['note_id']) for ns in groups.values()
            for a,b in zip(sorted(ns,key=note_order),sorted(ns,key=note_order)[1:])}

def coassign_pairs(ids,labels):
    groups=defaultdict(list)
    for nid in ids:
        if labels.get(nid):groups[labels[nid]].append(nid)
    return {tuple(sorted((a,b))) for ns in groups.values() for a,b in combinations(ns,2)}

def link_domain(notes,eligible):
    """Conservative barrier policy: no evaluated edge skips any excluded target."""
    ns=sorted(notes,key=note_order);out=set()
    for i,a in enumerate(ns):
        if a['note_id'] not in eligible:continue
        for b in ns[i+1:]:
            if b['note_id'] not in eligible:break
            out.add((a['note_id'],b['note_id']))
    return out

def prf(predicted,reference,available=True):
    p=len(predicted);r=len(reference);tp=len(predicted&reference)
    return prf_counts(tp,p,r,available)

def prf_counts(tp,p,r,available=True):
    precision=tp/p if available and p else None
    recall=tp/r if available and r else None
    # Empty positive reference cannot support recall/F1. A missed nonempty R gives F1=0.
    f1=2*tp/(p+r) if available and r>0 else None
    return dict(tp=tp,predicted_positive=p,reference_positive=r,fp=p-tp,fn=r-tp,
        precision=precision,recall=recall,f1=f1,
        precision_status='defined' if precision is not None else 'no_prediction_denominator' if available else 'no_evaluable_reference',
        recall_status='defined' if recall is not None else 'no_positive_reference' if available else 'no_evaluable_reference',
        f1_status='defined' if f1 is not None else 'no_positive_reference' if available else 'no_evaluable_reference')
