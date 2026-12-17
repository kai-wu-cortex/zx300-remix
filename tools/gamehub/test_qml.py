# SPDX-License-Identifier: MIT
import os,sys,collections
from pathlib import Path
from PyQt5.QtGui import QGuiApplication,QMouseEvent
from PyQt5.QtQuick import QQuickView
from PyQt5.QtCore import Qt,QUrl,QTimer,QMetaObject,Q_ARG,QVariant,QPointF,QEvent,QCoreApplication
from PyQt5.QtTest import QTest
games=Path(sys.argv[1]).resolve()
app=QGuiApplication([])
v=QQuickView();v.setResizeMode(QQuickView.SizeRootObjectToView);v.resize(480,800)
def call(o,m,*args):QMetaObject.invokeMethod(o,m,*[Q_ARG(QVariant,x) for x in args])
def objvalue(o,k):
 x=o.property(k)
 return x.toVariant() if hasattr(x,'toVariant') else x
def descendants(o):
 for c in o.childItems():
  yield c
  yield from descendants(c)
def child(o,n):return next(c for c in descendants(o) if c.objectName()==n)
def drag(start,end):
 for t,pt,b,bs in [(QEvent.MouseButtonPress,start,Qt.LeftButton,Qt.LeftButton),(QEvent.MouseMove,end,Qt.NoButton,Qt.LeftButton),(QEvent.MouseButtonRelease,end,Qt.LeftButton,Qt.NoButton)]:
  QCoreApplication.sendEvent(v,QMouseEvent(t,pt,b,bs,Qt.NoModifier))
  app.processEvents()
def swipe(board,x,y,dx,dy):drag(board.mapToScene(QPointF(x,y)),board.mapToScene(QPointF(x+dx,y+dy)))
v.setSource(QUrl.fromLocalFile(str(games/'Hub.qml')))
if v.errors():
 for e in v.errors():print(e.toString())
 sys.exit(1)
v.show();hub=v.rootObject();hub.setProperty("gameBaseUrl",QUrl.fromLocalFile(str(games)+"/").toString())
def run():
 try:
  loader=child(hub,'ZX300GameLoader')
  def open_game(name):
   call(hub,'openGame',name);app.processEvents()
   assert loader.property('status')==1,name
   return loader.property('item')
  def close():
   call(hub,'leaveGame');app.processEvents();assert loader.property('item') is None
  g=open_game('BlockDrop.qml');b=child(g,'BlockBoard');call(g,'start')
  px=g.property('px');swipe(b,120,180,50,0);assert g.property('px')>px
  px=g.property('px');swipe(b,120,180,-50,0);assert g.property('px')<px
  old=objvalue(g,'piece');swipe(b,120,180,0,-50);assert g.property('running')
  sc=g.property('score');swipe(b,120,180,0,50);assert g.property('score')>=sc+5
  close();print('BLOCK_SWIPES_PASS',flush=True)
  g=open_game('Snake.qml');b=child(g,'SnakeBoard');call(g,'start')
  swipe(b,150,170,0,-50);assert objvalue(g,'turns')==[0],objvalue(g,'turns')
  swipe(b,150,170,-50,0);assert objvalue(g,'turns')==[0,3]
  call(g,'tick');assert g.property('direction')==0
  call(g,'tick');assert g.property('direction')==3
  swipe(b,150,170,0,50);call(g,'tick');assert g.property('direction')==2
  swipe(b,150,170,50,0);call(g,'tick');assert g.property('direction')==1
  close();print('SNAKE_SWIPES_PASS',flush=True)
  g=open_game('SlidePuzzle.qml');b=child(g,'HuarongBoard')
  assert objvalue(g,'positions')==[1,0,3,8,11,9,13,14,16,19]
  swipe(b,50,450,65,0);assert objvalue(g,'positions')[8]==17
  assert g.property('moves')==1
  swipe(b,150,450,-65,0);assert objvalue(g,'positions')[8]==16
  swipe(b,150,50,0,100);assert objvalue(g,'positions')[0]==1 # blocked
  assert g.property('moves')==2
  call(g,'undo');assert objvalue(g,'positions')[8]==17 and g.property('moves')==1
  close();g=open_game('SlidePuzzle.qml');assert objvalue(g,'positions')[8]==17 and g.property('moves')==1
  call(g,'newGame')
  # Canonical BFS under indistinguishable pieces. For every generated state, retain identities.
  dims=[(2,2),(1,2),(1,2),(1,2),(1,2),(2,1),(1,1),(1,1),(1,1),(1,1)]
  initial=tuple(objvalue(g,'positions'))
  def key(a):return (a[0],*sorted(a[1:5]),a[5],*sorted(a[6:]))
  def mask(p,w,h):
   x,y=p%4,p//4
   return sum(1<<(p+dx+4*dy) for dy in range(h) for dx in range(w)) if 0<=x<=4-w and 0<=y<=5-h else 0
  def neighbors(a):
   mm=[mask(p,*d) for p,d in zip(a,dims)]; allm=sum(mm)
   for i,p in enumerate(a):
    x,y=p%4,p//4; w,h=dims[i];other=allm^mm[i]
    for dx,dy in ((-1,0),(1,0),(0,-1),(0,1)):
     for n in range(1,5):
      xx,yy=x+dx*n,y+dy*n
      if not (0<=xx<=4-w and 0<=yy<=5-h):break
      q=yy*4+xx
      if mask(q,w,h)&other:break
      yield a[:i]+(q,)+a[i+1:],(i,dx,dy,n)
  k0=key(initial); parents={k0:None}; q=collections.deque([initial]); sol=None
  while q:
   a=q.popleft();k=key(a)
   if a[0]==13:sol=k;break
   for nxt,mv in neighbors(a):
    kn=key(nxt)
    if kn not in parents:parents[kn]=(k,mv,nxt);q.append(nxt)
  assert sol
  path=[]
  while parents[sol]:
   prev,mv,nxt=parents[sol];path.append((mv,nxt));sol=prev
  for mv,nxt in reversed(path):
   call(g,'move',*mv)
   assert tuple(objvalue(g,'positions'))==nxt,(mv,nxt,objvalue(g,'positions'))
  assert g.property('won') and g.property('moves')==len(path)
  print('HUARONG_SWIPE_COLLISION_UNDO_SESSION_AND_WIN_PASS',len(path),'swipes',len(parents),'visited',flush=True)
  close()
  print('GAMEHUB_V2_PASS',flush=True);app.exit(0)
 except Exception:
  import traceback;traceback.print_exc();app.exit(1)
QTimer.singleShot(50,run)
sys.exit(app.exec_())
