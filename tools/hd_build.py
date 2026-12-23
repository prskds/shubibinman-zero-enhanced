"""Step 2 of the HD book: every picture at twice the size, following its edges, in its own colours -> hd/everything.patch"""
from hd_smooth import *
import importlib.util,pickle,collections
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace('\\','/')
from shubibinman import hd as H
S=ROOT+'/extracted/hd/'
def cd(a,b):
    r=a[0]-b[0];g=a[1]-b[1];c=a[2]-b[2];m=(a[0]+b[0])/512;return (2+m)*r*r+4*g*g+(3-m)*c*c
def snap(w,h,num,cols,big,bw,ox=0,oy=0):
    """big: RGBA list of the enlarged picture, bw its width; -> pairs, numbers"""
    adj=collections.Counter()
    for y in range(h):
        for x in range(w):
            a=num[y*w+x]
            for X,Y in((x+1,y),(x,y+1)):
                if X<w and Y<h and a and num[Y*w+X] not in(0,a):adj[tuple(sorted((a,num[Y*w+X])))]+=1
    pairs=[list(k) for k,v in adj.most_common(40) if v>=2 and cd(cols[k[0]-1],cols[k[1]-1])<90000]
    pal=[None]+list(cols)+[tuple((a+b)//2 for a,b in zip(cols[i-1],cols[j-1])) for i,j in pairs];memo={};out=bytearray()
    for y in range(2*h):
        for x in range(2*w):
            t=big[(y+oy)*bw+x+ox]
            if t[3]<128:out.append(0);continue
            t=t[:3]
            if t not in memo:memo[t]=min(range(1,len(pal)),key=lambda c:cd(pal[c],t))
            out.append(memo[t])
    return pairs,bytes(out)
def rgba(num,cols):p=[(0,0,0,0)]+[(*c,255) for c in cols];return [p[n] for n in num]
def picture(v):
    w,h,num,cols=v;key,turn,view,order=H.upright(w,h,num);cols=[cols[n-1] for n in order];M=2
    P=[(0,0,0,0)]*((w+2*M)*(h+2*M));q=rgba(view,cols)
    for y in range(h):P[(y+M)*(w+2*M)+M:(y+M)*(w+2*M)+M+w]=q[y*w:y*w+w]
    W,_,big=smooth2((w+2*M,h+2*M,P));pairs,new=snap(w,h,view,cols,big,W,2*M,2*M)
    r=[(key,(w,h,view,pairs,new))]
    if len(cols)>1:                                     # the white flash after a blow
        k,t,vw,_=H.upright(w,h,bytes(bool(n) for n in num));n2=H.turned(2*w,bytes(bool(n) for n in H.turned(2*w,new,turn)),t);r.append((k,(w,h,vw,[],n2)))
    return r
def cells(j):
    """a few cells of one map, each with its surroundings"""
    todo,W,HH,grid,pats=j;out=[];M=4
    im={k:rgba(v[3],v[4]) for k,v in pats.items()}
    for x,y in todo:
        k=grid[x,y];_,w,h,num,cols=pats[k];P=[]
        for py in range(-M,16+M):
            for px in range(-M,16+M):
                X=min(W*16-1,max(0,x*16+px));Y=min(HH*16-1,max(0,y*16+py));P.append(im[grid[X//16,Y//16]][Y%16*16+X%16])
        # holes behind which another layer shows stay as they are
        BW,_,big=smooth2((16+2*M,16+2*M,P));pairs,new=snap(16,16,num,cols,big,BW,2*M,2*M)
        out.append((num,cols,pairs,new))
    r=[]
    for num,cols,pairs,new in out:r.append(turnkey(16,16,num,pairs,new))
    return r
def turnkey(w,h,num,pairs,new):
    key,turn,view,order=H.upright(w,h,num);at={n:i+1 for i,n in enumerate(order)};n=len(order)
    m=bytes([0]+[at.get(i,0) for i in range(1,n+1)]+list(range(n+1,256)))[:256]
    return key,(w,h,view,[[at[a],at[b]] for a,b in pairs],H.turned(2*w,new,turn).translate(m))
def over(_):
    """tiles in front of the characters: the same drawing, less of it"""
    from shubibinman import rom,areas,stages;d=rom.load().data;I={i.map:i for _,i in stages.layer_infos(d)};o=[]
    pygame.init();pygame.display.set_mode((10,10))
    for m in sorted({a.map for a in areas.AREAS if a.level>=3}):
        L=stages.LayerRenderer(stages.load_layer(d,I[m]));seen=set()
        for y in range(L.layer.height):
            for x in range(L.layer.width):
                k=L.layer.cell(x,y)
                if k in seen:continue
                seen.add(k);a=H.pattern(L.metatile(k));b=H.pattern(L.metatile(k,True))
                if any(b[2]) and a[2]!=b[2]:o.append((a,b))
    return o
def mask(a,b,A):
    """drawing of the part b of the tile a"""
    key,turn,_,order=H.upright(16,16,a[2])
    if key not in A:return None
    _,_,_,pairs,new=A[key];new=H.turned(32,new,turn);ca=[a[3][n-1] for n in order];cb={c:i+1 for i,c in enumerate(b[3])};n=len(ca);extra=[];tab={0:0}
    for i,c in enumerate(ca,1):tab[i]=cb.get(c,0)
    for i,(p,q) in enumerate(pairs,n+1):
        p,q=tab[p],tab[q]
        if p and q:extra.append([p,q]);tab[i]=len(b[3])+len(extra)
        else:tab[i]=p or q
    old=H.enlarged(16,16,b[2]);return turnkey(16,16,b[2],extra,bytes((tab[v] or o) if o else 0 for v,o in zip(new,old)))
if __name__=='__main__':
    t=time.time();P,T,F=pickle.load(open(S+'hdc.pkl','rb'));A={}
    pics={}
    for v in P.values():
        for k,q in v.items():
            if q[3]:pics[k]=q
    for _,r in F.values():
        for q in r.values():pics[H.upright(*q[:3])[0]]=q
    with Pool(9) as p:
        for r in p.imap_unordered(picture,sorted(pics.values(),key=lambda v:-v[0]*v[1]),4):
            for k,v in r:A.setdefault(k,v)
        print('pictures',len(A),round(time.time()-t),'s',flush=True);seen=set();J=[]
        for m,(W,HH,grid,pats) in T.items():
            todo=[]
            for at,k in grid.items():
                q=pats[k]
                if q[0] in seen or not q[4]:continue
                seen.add(q[0]);todo.append(at)
            for i in range(0,len(todo),40):
                c=todo[i:i+40];near={grid[min(W-1,max(0,x+a)),min(HH-1,max(0,y+b))] for x,y in c for a in(-1,0,1) for b in(-1,0,1)}
                g={(X,Y):grid[X,Y] for x,y in c for X in range(max(0,x-1),min(W,x+2)) for Y in range(max(0,y-1),min(HH,y+2))}
                J.append((c,W,HH,g,{k:pats[k] for k in near}))
        for r in p.imap_unordered(cells,J,1):A.update(r)
        for a,b in over(0):
            z=mask(a,b,A)
            if z:A.setdefault(*z)
    print('with tiles',len(A),round(time.time()-t),'s')
    if os.path.exists(S+'scenery.pkl'):A.update(pickle.load(open(S+'scenery.pkl','rb')))  # by hd_scenery.py
    if os.path.exists(S+'redrawn.pkl'):A.update(pickle.load(open(S+'redrawn.pkl','rb')))  # by hd_redrawn.py
    b=H.make_book(A);os.makedirs(ROOT+'/hd',exist_ok=True);open(ROOT+'/hd/everything.patch','wb').write(b);print(len(b)//1000,'KB',round(time.time()-t),'s')
