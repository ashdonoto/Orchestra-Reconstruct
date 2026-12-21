import math
import numpy as np
import networkx as nx

PARAMS=dict(birth=2.,max_gap=4.,max_leap=12,overlap=0.)

def link_cost(a,b,ppq,params):
    gap=(b['start']-a['end'])/ppq;leap=abs(b['pitch']-a['pitch'])
    if b['start']<=a['start'] or gap < -params['overlap'] or gap>params['max_gap'] or leap>params['max_leap']:return None
    duration_ratio=(b['end']-b['start'])/(a['end']-a['start'])
    return leap/12+.25*max(0,gap)+.25*abs(math.log2(duration_ratio))+4*max(0,-gap)

def separate(notes,ppq,params=PARAMS,method='graph'):
    ns=sorted(notes,key=lambda n:(n['start'],n['pitch'],n['id']))
    if method=='greedy':
        paths=[]
        for n in ns:
            options=[(c,i) for i,path in enumerate(paths) if (c:=link_cost(path[-1],n,ppq,params)) is not None and c<params['birth']]
            if options:paths[min(options)[1]].append(n)
            else:paths.append([n])
        return paths
    # Minimum-cost DAG path cover: baseline cost B*N; a link saves B-cost.
    graph=nx.Graph()
    for i,a in enumerate(ns):
        for j,b in enumerate(ns):
            c=link_cost(a,b,ppq,params)
            if c is not None and c<params['birth']:
                # Quantized primary objective dominates stable edge preference.
                tie_scale=len(ns)**4+1
                w=round((params['birth']-c)*1000000)*tie_scale+(len(ns)**2-(i*len(ns)+j))
                graph.add_edge(('L',i),('R',j),weight=w)
    matching=nx.max_weight_matching(graph)
    nxt={};prev={}
    for a,b in matching:
        if a[0]=='R':a,b=b,a
        nxt[a[1]]=b[1];prev[b[1]]=a[1]
    paths=[]
    for i in range(len(ns)):
        if i in prev:continue
        path=[];cur=i
        while True:
            path.append(ns[cur])
            if cur not in nxt:break
            cur=nxt[cur]
        paths.append(path)
    return sorted(paths,key=lambda p:(-np.median([n['pitch'] for n in p]),p[0]['start'],p[0]['id']))
