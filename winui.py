from pathlib import Path
import argparse, time, hashlib, struct, re, traceback, tempfile
import ctypes as c,sys
u=c.WinDLL("user32",use_last_error=True)
def caption(h,cls=False):
 s=c.create_unicode_buffer(512)
 (u.GetClassNameW if cls else u.GetWindowTextW)(h,s,512)
 return s.value
def pid(h):
 p=c.c_ulong();u.GetWindowThreadProcessId(h,c.byref(p));return p.value
def enum(parent=0):
 a=[]
 cb=c.WINFUNCTYPE(c.c_int,c.c_void_p,c.c_ssize_t)(lambda h,l:a.append(h) or 1)
 if parent:u.EnumChildWindows(parent,cb,0)
 else:u.EnumWindows(cb,0)
 return a
def menu(h):
 m=u.GetMenu(h)
 def walk(m,p):
  for i in range(u.GetMenuItemCount(m)):
   s=c.create_unicode_buffer(256);u.GetMenuStringW(m,i,s,256,1024)
   n=u.GetSubMenu(m,i)
   if n:yield from walk(n,p+s.value+'/')
   elif s.value:yield u.GetMenuItemID(m,i),p+s.value
 return list(walk(m,''))

def log(*args):
 line=" ".join(map(str,args))
 print(line,file=sys.stderr,flush=True)
 with (folder/'run.log').open('a',encoding='utf8') as fp:print(line,file=fp)

def require(cond,msg):
 if not cond:raise RuntimeError(msg)

def visible(w):return u.IsWindowVisible(w) and pid(w)==process
def top():return [w for w in enum() if visible(w)]
def children(w):return [k for k in enum(w) if visible(k)]
def wait(test,msg,seconds=15):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  result=test()
  if result:return result
  time.sleep(.2)
 raise TimeoutError(msg)
def post(w,msg,x=0):
 require(visible(w) and u.IsWindowEnabled(w),'Target disabled or gone')
 c.set_last_error(0)
 if not u.PostMessageW(w,msg,x,0):
  raise c.WinError(c.get_last_error())
def command(w,regex):
 matches=[(i,n) for i,n in menu(w) if re.search(regex,n.replace('&','').split('\t')[0],re.I)]
 require(len(matches)==1,'Menu missing/ambiguous: '+regex+' '+str(matches))
 i,n=matches[0];log('Command',n,i)
 require(any(a[1]==i and a[3] and a[4] for a in actions(w)), "Command disabled")
 post(w,273,i)
def button(w):

 b=[k for k in children(w) if caption(k,1).lower() in ('button','tbutton','tbitbtn','tapbitbtn') and caption(k).replace('&','').strip().lower() in ('ok','确定','open','打开','保存','save','打开(o)','保存(s)','确定(o)')]
 
 require(len(b)==1,'No unique OK button')
 log('Confirm',caption(w),caption(b[0],1),caption(b[0]))
 post(b[0],245)
def dialog_for(pattern):
 return next((w for w in top() if w!=editor and re.search(pattern,caption(w),re.I) and u.IsWindowEnabled(w)),0)
def filebox(path,save=False):
 w=wait(lambda:dialog_for(r'save|export|as text|另存|保存|导出' if save else r'open|打开'),'No file dialog')
 time.sleep(.4)
 require(visible(w) and u.GetForegroundWindow()==w and u.IsWindowEnabled(w),'File dialog lost focus')
 edits=[k for k in children(w) if caption(k,1).lower()=='edit']
 preferred=[k for k in edits if u.GetDlgCtrlID(k)==1148 or u.GetDlgCtrlID(u.GetParent(k))==1148]
 if preferred:edits=preferred
 require(len(edits)==1,'No unique filename field')
 e=edits[0]
 def send(m,n,p):
  result=c.c_size_t()
  if not u.SendMessageTimeoutW(e,m,n,p,2,3000,c.byref(result)):raise c.WinError(c.get_last_error())
 require(enabled(e,w) and u.GetForegroundWindow()==w and visible(e),'File field unavailable')
 if save:require(not Path(path).exists(),'Destination exists. Do not overwrite.')
 send(12,0,c.c_wchar_p(str(path)))
 s=c.create_unicode_buffer(1024);send(13,len(s),s)
 require(s.value==str(path),'Filename readback failed')
 log('File',s.value)
 require(visible(w) and u.GetForegroundWindow()==w and enabled(e,w),'File dialog changed')
 if save:require(not Path(path).exists(),'Destination appeared. Do not overwrite.')
 button(w)
 wait(lambda:not u.IsWindowVisible(w),'File dialog still open')
def chart(w):
 return caption(w,1)=='TDFWindow' and re.search(r'AC (Bode|Ampli|Phase)',caption(w),re.I) and u.GetMenu(w)
def sweep(tag):
 log('Sweep target',caption(editor))
 before={w:caption(w) for w in top() if chart(w)}
 def ac_dialog():
  return next((hw for hw in top() if caption(hw,1)=='TACTransferDlg' and u.IsWindowEnabled(hw)),0)
 w=ac_dialog()
 if w:
  require(tag=='current','Close the AC dialog before A/B testing')
  log('Resuming existing AC settings dialog')
 else:
  command(editor,r'^Analysis/AC Analysis/AC Transfer Characteristic')
  w=wait(ac_dialog,'No AC settings dialog')
 time.sleep(.4)
 log('AC dialog ready')
 button(w)
 wait(lambda:not u.IsWindowVisible(w),'AC settings not accepted')
 log('AC dialog closed; waiting for a new chart')
 g=wait(lambda:next((k for k in top() if chart(k) and before.get(k)!=caption(k)),0),'No new AC diagram',60)
 time.sleep(.8)
 return export_chart(g,tag,g not in before and tag!='current')
def export_chart(g,tag,close=False):

 log('Diagram',caption(g),[(i,n) for i,n in menu(g) if 'Export' in n])
 out=folder/(tag+'.txt')
 command(g,r'^File/(?:Export.*/.*(?:text|ascii|txt)|Export.*(?:text|ascii|txt)|Save as text)')
 filebox(out,True)
 wait(lambda:out.exists() and out.stat().st_size>0,'No output file')
 time.sleep(.6)
 data=out.read_bytes()
 text=data.decode('utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'latin1').replace('\x00','')
 rows=[l for l in text.splitlines() if re.match(r'^\s*[+\-]?\d',l) and len(re.findall(r'\d+(?:[.,]\d+)?(?:E[+-]?\d+)?',l,re.I))>=2]
 log('Export',out,len(data),'bytes',len(rows),'numeric lines')
 require(len(rows)>=2,'Check export format')
 if close:
  post(g,16)
  wait(lambda:not u.IsWindowVisible(g),'Close result window manually')
 return data

import csv,ast
from collections import Counter
def clean(s):
 return re.sub(r'\([A-Za-z]\)$','',s.replace('&&','\0').replace('&','').replace('\0','&')).strip()
push={'button','tbutton','tbitbtn','tapbitbtn','tgroupbutton','tcheckbox','tradiobutton','tbtn','tspeedbutton'}
def actions(w):
 def walk(h,p,enabled):
  for idx in range(u.GetMenuItemCount(h)):
   buf=c.create_unicode_buffer(1024)
   u.GetMenuStringW(h,idx,buf,len(buf),1024)
   title,_,key=buf.value.partition('\t')
   name=clean(title)
   state=u.GetMenuState(h,idx,1024)
   active=enabled and state!=-1 and not state&3
   sub=u.GetSubMenu(h,idx)
   recent=bool(re.match(r'^&\d+\s+',title))
   path=p+('Recent '+name.split()[0] if recent else name)
   if sub:yield from walk(sub,path+'/',active)
   elif name:
    ident=u.GetMenuItemID(h,idx)
    allowed=not recent and 'authorization/' not in path.lower() and 0<ident<65536
    yield path,ident,key,bool(active),allowed
 yield from walk(u.GetMenu(w),'',True)
def enabled(k,w):
 while k:
  if not u.IsWindowEnabled(k):return False
  if k==w:return True
  k=u.GetParent(k)
 return False
def inspect_window(w):
 cls=caption(w,1)
 for path,i,key,on,allowed in actions(w):
  yield ('menu',cls,path,key,i,'',int(bool(visible(w))),int(on and bool(u.IsWindowEnabled(w))),int(allowed))
 for k in enum(w):
  t=caption(k,1)
  click=t.lower() in push
  name=clean(caption(k)) if click or t in ('TTabSheet','TGroupBox','TRadioGroup','TStaticText') else ''
  yield ('button' if click else 'control',cls,name,'',u.GetDlgCtrlID(k),t,int(bool(visible(k))),int(enabled(k,w)),int(click and bool(name)))
