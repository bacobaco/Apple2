P=[55633,20800,38164,20868,38208,38160,38168]
C=[14,13,3,12,1,6,9]
E=[0,1,2,3]
T=[0,1,2,3,4,5,6,7,8,9]
R=[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]
X=[0,0,0,0]
Y=[0,0,0,0]
B=8192
def ld(p):
 m=P[p]
 for i in E:
  v=m&15;m=m>>4;X[i]=v>>2;Y[i]=v&3
def ok(x,y):
 for i in E:
  a=x+X[i];b=y+Y[i]
  if a<0 or a>9 or b>18 or R[b]>>a&1:
   return 0
 return 1
def dr(a,b,c):
 color(c)
 for i in E:
  plot((a+X[i])*2+10,(b+Y[i])*2,2,2)
def cl():
 h=0;k=min(y+3,18)
 while k>=y:
  if R[k]==1023:
   h+=1;j=k
   while j>=0:
    R[j]=(j>0)*R[j-1];b=B+j*10
    for a in T:
     v=(j>0)*peek(b+a-10);poke(b+a,v);color(v);plot(a+a+10,j+j,2,2)
    j-=1
  else:
   k-=1
 return h
gr();poke(B,0,200);color(5);plot(9,0,22,40);color(0);plot(10,0,20,38)
print("S0 L1\nAD/FL W:ROT\nBS/SPC:BAS Q")
s=0;l=1;n=0;p=rnd(7);o=rnd(7);x=3;y=0;t=0;z=C[p];ld(o);dr(11,2,C[o]);ld(p);dr(x,y,z)
while 1:
 k=key()
 if k:
  u=k&95
  if u==81:
   break
  dr(x,y,0);h=(u==21 or u==68)-(u==8 or u==65)
  if h and ok(x+h,y):
   x+=h
  elif u==11 or u==87:
   m=2+(p<1)-(p==1)
   for i in E:
    w=X[i];X[i]=m-Y[i];Y[i]=w
   if ok(x,y)<1:
    for i in E:
     w=Y[i];Y[i]=m-X[i];X[i]=w
  elif u==10 or u==83 or u<1:
   while ok(x,y+1):
    y+=1;s+=2
   t=99
  dr(x,y,z)
 t+=1
 if t+l>2:
  t=0
  if ok(x,y+1):
   dr(x,y,0);y+=1;dr(x,y,z)
  else:
   for i in E:
    a=x+X[i];b=y+Y[i];R[b]=R[b]|1<<a;poke(B+b*10+a,z)
   w=cl()
   if w:
    s+=w*w*100*l;n+=w;l=1+n//5;beep()
   vtab(21);htab(1);print("S",s,"L",l)
   color(0);plot(32,4,8,8);p=o;o=rnd(7);z=C[p];ld(o);dr(11,2,C[o]);ld(p);x=3;y=0
   if ok(x,y)<1:
    break
   dr(x,y,z)
vtab(23);htab(1);print("FIN",s)
beep()
while key()<1:
 pass
text()
