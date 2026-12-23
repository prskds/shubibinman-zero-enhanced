"""Doubles a picture along its edges (used by hd_build.py)."""
import os,sys,time,zlib
os.environ['SDL_VIDEODRIVER']='dummy';os.environ['SDL_AUDIODRIVER']='dummy'
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__)))+'/src')
import pygame
from multiprocessing import Pool
def dist(a,b):
    if a==b:return 0
    if (a[3]<128)!=(b[3]<128):return 400
    if a[3]<128:return 0
    r=a[0]-b[0];g=a[1]-b[1];c=a[2]-b[2]
    return abs(.299*r+.587*g+.114*c)*3+abs(-.169*r-.331*g+.5*c)*1.5+abs(.5*r-.419*g-.081*c)*1.5
def mix(a,b,t):   # t of b
    al=a[3]*(1-t)+b[3]*t
    if al<1:return (0,0,0,0)
    return tuple(int((a[i]*a[3]*(1-t)+b[i]*b[3]*t)/al+.5) for i in range(3))+(int(al+.5),)
def smooth2(im):
    """edge-following doubling (the published xBR idea), written fresh"""
    w,h,p=im;P=[p[0:1]*0]*0
    def at(x,y):return p[min(h-1,max(0,y))*w+min(w-1,max(0,x))]
    out=[None]*(4*w*h);memo={}
    def d(a,b):
        k=(a,b)
        if k not in memo:memo[k]=dist(a,b)
        return memo[k]
    R=(((1,0),(0,1)),((0,1),(-1,0)),((-1,0),(0,-1)),((0,-1),(1,0)))   # right, down for each corner turn
    pos=((1,1),(0,1),(0,0),(1,0))
    for y in range(h):
        for x in range(w):
            E=p[y*w+x];o=[E]*4
            for r in range(4):
                (rx,ry),(dx,dy)=R[r];g=lambda a,b:at(x+a*rx+b*dx,y+a*ry+b*dy)
                F=g(1,0);H=g(0,1)
                if E==F or E==H:continue
                I=g(1,1);C=g(1,-1);G=g(-1,1);B=g(0,-1);D=g(-1,0)
                e=d(E,C)+d(E,G)+d(I,g(2,0))+d(I,g(0,2))+4*d(H,F)
                i=d(H,D)+d(H,g(1,2))+d(F,g(2,1))+d(F,B)+4*d(E,I)
                if e>=i:continue
                n=F if d(E,F)<=d(E,H) else H;ke=d(F,G);ki=d(H,C);a=r;b=(r+1)%4;c=(r+3)%4
                left=2*ke<=ki and E!=G and D!=G;up=ke>=2*ki and E!=C and B!=C
                o[a]=mix(o[a],n,.875 if left and up else .75 if left or up else .5)
                if left:o[b]=mix(o[b],n,.25)
                if up:o[c]=mix(o[c],n,.25)
            for r in range(4):
                a,b=pos[r];out[(2*y+b)*2*w+2*x+a]=o[r]
    return 2*w,2*h,out
def load(s):
    w,h=s.get_size();b=pygame.image.tobytes(s,'RGBA');return w,h,[tuple(b[i:i+4]) for i in range(0,len(b),4)]
def save(im):
    w,h,p=im;return pygame.image.frombuffer(b''.join(map(bytes,p)),(w,h),'RGBA')
