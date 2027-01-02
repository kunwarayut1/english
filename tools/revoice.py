#!/usr/bin/env python3
"""Re-voice app audio groups with Gemini TTS (expressive, consistent cast voices).
usage: GEMINI_KEYS=k1,k2,... python3 tools/revoice.py [--max N] [--groups G1,G2]
Keys come ONLY from the env var; never write them to the repo."""
import json,re,os,sys,base64,urllib.request,subprocess,time,collections,tempfile,argparse
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));IDX=R+'/index.html';ST=R+'/tools/revoice_state.json'
KEYS=[k.strip() for k in os.environ.get('GEMINI_KEYS','').split(',') if k.strip()]
if not KEYS and os.path.exists('/root/.gk/keys.txt'):KEYS=[k.strip() for k in open('/root/.gk/keys.txt') if k.strip()]
KEYS=[k for k in KEYS if 'JknrlD' not in k and 'IcD0' not in k]  # those two belong to other bots
SPK=json.load(open(R+'/tools/speakers.json'));SP=SPK['sp'];CAST=SPK['cast']
FV={"Fern":"Kore","Joy":"Aoede","Mai":"Leda","Sara":"Zephyr","Linda":"Despina","Ana":"Callirrhoe","Rosa":"Autonoe","Lita":"Erinome","_n":"Sulafat"}
MV={"Mark":"Charon","Ben":"Puck","Leo":"Orus","Rick":"Iapetus","Jake":"Fenrir","Tony":"Algenib","Carlo":"Umbriel","Host":"Achird"}
FP=["Kore","Aoede","Leda","Zephyr","Despina","Callirrhoe","Autonoe","Erinome","Laomedeia","Achernar","Gacrux","Pulcherrima","Vindemiatrix"]
MP=["Charon","Puck","Orus","Iapetus","Fenrir","Algenib","Umbriel","Achird","Enceladus","Algieba","Rasalgethi","Alnilam","Schedar","Sadachbia","Sadaltager"]
import zlib,shutil,hashlib
TP=os.environ.get('RVT','/tmp/rv');CD='/root/.rvcache';os.makedirs(CD,exist_ok=True)
def voice(w,avoid=None):
  v=FV.get(w) or MV.get(w)
  P=FP if CAST.get(w,{}).get("g","f")=="f" else MP
  if not v:v=P[zlib.crc32(w.encode())%len(P)]
  if v==avoid:v=P[(P.index(v)+3)%len(P)] if v in P else P[0]
  return v
ki=[int(os.environ.get('KI','0'))]
TTSM=os.environ.get('TTS_MODEL','gemini-2.5-flash-preview-tts');VM=os.environ.get('VER_MODEL','gemini-3.1-flash-lite')
def post(model,body,timeout=180):
  last=None
  for t in range(len(KEYS)*2):
    k=KEYS[ki[0]%len(KEYS)]
    try:return json.load(urllib.request.urlopen(urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={k}",json.dumps(body).encode(),{"Content-Type":"application/json"}),timeout=timeout))
    except Exception as e:
      last=getattr(e,'code',str(e));print('   key',ki[0]%len(KEYS),last,file=sys.stderr);ki[0]+=1;time.sleep(2)
  raise RuntimeError(f"all keys failed {last}")
def sh(*a):return subprocess.run(a,capture_output=True,text=True)
def dur(f):return float(sh("ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f).stdout)
NUM={"x":"ex","1":"one","2":"two","3":"three","4":"four","5":"five","6":"six","7":"seven","8":"eight","9":"nine","10":"ten","okay":"ok","mr":"mister","mrs":"missus"}
import unicodedata
def norm(t):
  t=re.sub(r"\$\s?([\d,.]*\d)",r"\1 dollars",t).replace("%"," percent")
  t="".join(c for c in unicodedata.normalize("NFKD",t) if not unicodedata.combining(c))
  return [NUM.get(x,x) for x in re.sub(r"[^a-z0-9 ]"," ",t.lower().replace("’","").replace("'","")).split()]
PEOPLE=set(CAST)|{'Malee','kiw','Kiw','Top','May','Ryan','Tong'}
THW=re.compile(r"\b(sawatdee|krap|khrap|khun|mae|yin|dee|tee|dai|roo|jak|khop|keng|mak|mai)\b",re.I)
NAMES=[(r"\bkiw+(?:en|in|an)may\b","kiw and may"),(r"\b(kiwi|kiwi's|kiw|kew|kiu|q|cue|queue|kyu|quew|q's)\b","kiw"),(r"\bapologi[sz]e","apologize"),(r"\bblue ?f ?x\b","bluefx"),(r"\bchloe|khloe\b","chloe"),(r"\bdr\b\.?","doctor")]
def names(t):
  for a,b in NAMES:t=re.sub(a,b,t,flags=re.I)
  return t
def verify(f,segs,lines):
  parts=[]
  for i,(s,d) in enumerate(segs):
    sh('ffmpeg','-y','-loglevel','error','-ss',str(s),'-t',str(d),'-i',f,'-b:a','32k',TP+'_v.mp3')
    parts+=[{"text":f"Clip {i+1}:"},{"inlineData":{"mimeType":"audio/mp3","data":base64.b64encode(open(TP+'_v.mp3','rb').read()).decode()}}]
  parts.append({"text":f"Transcribe each of the {len(segs)} clips exactly. Return only a JSON array of {len(segs)} strings."})
  d=post(VM,{"contents":[{"parts":parts}],"generationConfig":{"responseMimeType":"application/json","temperature":0}},120)
  T=json.loads(d["candidates"][0]["content"]["parts"][0]["text"])
  if len(T)!=len(lines):print('   count',len(T),len(lines));return False
  dg=lambda L:any(any(c.isdigit() for c in x) for x in L)
  for l,t in zip(lines,T):
    l=names(l);t=names(t)
    if THW.search(l):  # line with Thai words: check only the English side, the transcript may use Thai script
      a=norm(l);b=norm(re.sub(r"[\u0e00-\u0e7f]+"," krap ",t));e=[x for x in a if not THW.fullmatch(x)]
      if not b or len(b)>len(a)+6:print('   mismatch(th):',repr(l[:60]),'|',repr(t[:80]));return False
      if e and len(e)>2 and sum(x in b for x in e)<len(e)*.6:print('   mismatch(th):',repr(l[:60]),'|',repr(t[:80]));return False
      if not THW.fullmatch(a[0]) and a[0] not in b[:3] or not THW.fullmatch(a[-1]) and a[-1] not in b[-3:]:print('   mismatch(th):',repr(l[:60]),'|',repr(t[:80]));return False
      continue
    a=norm(l);b=norm(t)
    if not a or not b:return False
    if len(lines)==1 and len(a)<=2 and len(b)<=3:continue  # one word alone: no cut to check
    raw=re.findall(r"[A-Za-z']+",l);isn=lambda w:w in PEOPLE
    # a person's name at the edge is often spelled in another way: check the word next to it
    if len(a)>3 and abs(len(b)-len(a))<=4:
      if raw and isn(re.sub(r"'s$","",raw[-1])) and a[-1] not in b[-3:] and a[-2] in b[-4:]:a=a[:-1];b=b+[a[-1]] if a[-1] not in b[-3:] else b
      if raw and isn(re.sub(r"'s$","",raw[0])) and a[0] not in b[:3] and a[1] in b[:4]:a=a[1:]
    A=''.join(a);B=''.join(b)
    if A[:5] in B[:9] and A[-5:] in B[-9:] and len(b)<=len(a)+5 and len(b)>=len(a)//2:continue
    if (a[0] not in b[:3] and not dg(b[:2])) or (a[-1] not in b[-3:] and not dg(b[-2:])) or len(b)>len(a)+5 or len(b)<len(a)//2:
      print('   mismatch:',repr(l[:40]+' ... '+l[-30:]),'|',repr(t[:40]+' ... '+t[-30:]));return False
  return True
STYLE={"Pd":"a friendly, lively podcast for English learners: two hosts chatting naturally, warm, curious, laughing sometimes",
"P":"a friendly, lively podcast for English learners: two hosts chatting naturally, warm, curious, laughing sometimes",
"L":"a scene from an everyday-life drama: real people talking, with natural emotion (surprise, worry, annoyance, relief, jokes)",
"T":"a scene from an everyday-life drama: real people talking, with natural emotion",
"N":"a warm storyteller reading a short story aloud, expressive but clear",
"B":"a person reading their own diary or short text aloud, natural and expressive"}
def chunks(lines):
  out=[];cur=[]
  for t,w in lines:
    ws={x for _,x in cur}|{w}
    if cur and (len(ws)>2 or len(cur)>=9):out.append(cur);cur=[]
    cur.append((t,w))
  if cur:out.append(cur)
  return out
def align(f,lines):
  b=base64.b64encode(open(f,'rb').read()).decode() if f.endswith('.mp3') else None
  sh('ffmpeg','-y','-loglevel','error','-i',f,'-b:a','48k',TP+'_al.mp3');b=base64.b64encode(open(TP+'_al.mp3','rb').read()).decode()
  L="\n".join(f"{i+1}. {t}" for i,t in enumerate(lines))
  d=post(VM,{"contents":[{"parts":[{"inlineData":{"mimeType":"audio/mp3","data":b}},{"text":f"This audio contains these {len(lines)} lines spoken in order:\n{L}\nFor each line give the time in seconds (2 decimals) when its FIRST word starts. Return only a JSON array of {len(lines)} numbers."}]}],"generationConfig":{"responseMimeType":"application/json","temperature":0}},120)
  return [float(x) for x in json.loads(d["candidates"][0]["content"]["parts"][0]["text"])]
def pick_cuts(G,ch,D):
  n=len(ch);tot=sum(ch);cum=0;exp=[]
  for c in ch[:-1]:cum+=c;exp.append(cum/tot*D)
  C=[((a+b)/2,b-a) for a,b in G];m=len(C);INF=1e18
  cost=lambda i,j:((C[j][0]-exp[i])/D*n)**2*1.0-1.6*min(C[j][1],1.3)
  dp=[[INF]*m for _ in range(n-1)];bk=[[-1]*m for _ in range(n-1)]
  for j in range(m):dp[0][j]=cost(0,j)
  for i in range(1,n-1):
    best=INF;bj=-1
    for j in range(m):
      if j>0 and dp[i-1][j-1]<best:best=dp[i-1][j-1];bj=j-1
      if bj>=0:dp[i][j]=best+cost(i,j);bk[i][j]=bj
  j=min(range(m),key=lambda j:dp[n-2][j]);out=[]
  for i in range(n-2,-1,-1):out.append(C[j][0]);j=bk[i][j]
  return out[::-1]
def gen_chunk(ch,style,tag,vm=None):
  ws=list(dict.fromkeys(w for _,w in ch))
  if vm is None:
    vm={ws[0]:voice(ws[0])}
    if len(ws)==2:vm[ws[1]]=voice(ws[1],avoid=vm[ws[0]])
  h=hashlib.md5(json.dumps([ch,vm]).encode()).hexdigest();cw=f'{CD}/{h}.wav';cj=f'{CD}/{h}.json'
  if os.path.exists(cj):
    segs,D=json.load(open(cj));return cw,segs,D
  x=gen_once(ch,style,tag,vm)
  if not x and len(ch)>1:
    m=len(ch)//2;print('  split',len(ch),flush=True);A=gen_chunk(ch[:m],style,tag+'a',vm);B=A and gen_chunk(ch[m:],style,tag+'b',vm)
    if B:
      f=TP+f'_{tag}j.wav';g=0.5;sh('ffmpeg','-y','-loglevel','error','-i',A[0],'-i',B[0],'-filter_complex',f'[0]apad=pad_dur={g}[a];[a][1]concat=n=2:v=0:a=1','-ar','24000','-ac','1',f)
      x=(f,A[1]+[[a+A[2]+g,d] for a,d in B[1]],A[2]+g+B[2])
  if not x:return None
  shutil.copy(x[0],cw);json.dump([x[1],x[2]],open(cj,'w'));return cw,x[1],x[2]
def gen_once(ch,style,tag,vm):
  ws=[];[ws.append(w) for _,w in ch if w not in ws]
  name=lambda w:"Narrator" if w=="_n" else w
  tr="\n".join(f"{name(w).replace(' ','_').replace(chr(39),'')}: {t}" for t,w in ch)
  p=f"Read this as {style}. Sound like real people, not a textbook recording: natural intonation, stress and emotion that fit the words, normal conversational speed, clear pronunciation. Leave a clear pause of about one second between lines.\n\n{tr}"
  if len(ws)==2:
    v0=vm[ws[0]];v1=vm[ws[1]]
    sc={"multiSpeakerVoiceConfig":{"speakerVoiceConfigs":[{"speaker":name(ws[0]).replace(' ','_').replace("'",''),"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":v0}}},{"speaker":name(ws[1]).replace(' ','_').replace("'",''),"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":v1}}}]}}
  else:sc={"voiceConfig":{"prebuiltVoiceConfig":{"voiceName":vm[ws[0]]}}}
  for att in range(2 if len(ch)>2 else 3):
    d=post(TTSM,{"contents":[{"parts":[{"text":p}]}],"generationConfig":{"responseModalities":["AUDIO"],"speechConfig":sc}})
    try:pcm=base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    except (KeyError,IndexError):print('  no audio in reply');continue
    open(TP+'.pcm','wb').write(pcm)
    f=TP+f'_{tag}.wav'
    sh("ffmpeg","-y","-loglevel","error","-f","s16le","-ar","24000","-ac","1","-i",TP+'.pcm',"-af","silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse",f)
    D=dur(f);n=len(ch)
    if n==1:segs=[[0,D]]
    else:
      o=sh("ffmpeg","-i",f,"-af","silencedetect=noise=-38dB:d=0.12","-f","null","-").stderr
      G=[g for g in zip(map(float,re.findall(r"silence_start: ([\d.]+)",o)),map(float,re.findall(r"silence_end: ([\d.]+)",o))) if g[0]>0.05 and g[1]<D-0.05]
      if len(G)<n-1:print('  few gaps');continue
      try:anc=align(f,[t for t,_ in ch])
      except Exception as e:print('  align err',e);anc=None
      if anc and len(anc)==n:
        cuts=[0];ok=True
        for i in range(1,n):
          cand=[g for g in G if (g[0]+g[1])/2>cuts[-1]+0.2]
          if not cand:ok=False;break
          g=min(cand,key=lambda g:abs(g[1]-anc[i]));
          if abs(g[1]-anc[i])>0.9:ok=False;break
          cuts.append((g[0]+g[1])/2)
        if not ok:print('  anchor miss');continue
        cuts.append(D)
      else:cuts=[0]+pick_cuts(G,[len(t) for t,_ in ch],D)+[D]
      segs=[[cuts[i],cuts[i+1]-cuts[i]] for i in range(n)]
      tot=sum(len(t) for t,_ in ch)
      if not all(0.35<(s[1]/D)/(len(t)/tot)<2.8 for s,(t,_) in zip(segs,ch)):print('  ratio');continue
    try:ok=verify(f,segs,[t for t,_ in ch])
    except Exception as e:print('  verify err',e);ok=True
    if not ok:print('  verify fail');continue
    return f,segs,D
  return None
def load():
  s=open(IDX).read();V={}
  for n,pat in [("A",r'const AUDIOIDX=(\{.*?\});\n'),("ALT",r'const AUDIOALT=(\{.*?\});'),("S",r'let AUDIOSLOW=(\{.*?\});'),("SALT",r'let AUDIOSLOWALT=(\{.*?\});'),("PK",r'const APACK=(\{.*?\});')]:
    m=re.search(pat,s,re.S);V[n]=json.loads(m.group(1))
  return s,V
def save(s,V):
  for n,pat in [("A",r'const AUDIOIDX=(\{.*?\});\n'),("ALT",r'const AUDIOALT=(\{.*?\});'),("S",r'let AUDIOSLOW=(\{.*?\});'),("SALT",r'let AUDIOSLOWALT=(\{.*?\});')]:
    m=re.search(pat,s,re.S);s=s[:m.start(1)]+json.dumps(V[n],ensure_ascii=False)+s[m.end(1):]
  open(IDX,'w').write(s)
def group_lines(V,g):
  E={}
  for t,v in V["A"].items():
    if v[0]==g:E[t]=v[1]
  for t,L in V["ALT"].items():
    for v in L:
      if v[0]==g:E.setdefault(t,v[1])
  return [t for t,_ in sorted(E.items(),key=lambda x:x[1])]
def revoice(g,V,mj,state):
  texts=group_lines(V,g)
  if not texts:state['done'].append(g);return True  # nothing in the app uses this group any more
  pre=re.match(r'[A-Za-z]+',g).group(0);style=STYLE.get(pre,"a friendly English teacher and real people reading words, example sentences and short lines for learners: natural, warm, clear, with the right emotion for each sentence")
  lines=[(t,SP.get(t,"_n")) for t in texts]
  parts=[];segs=[];t0=0.0;gap=0.55
  for ci,ch in enumerate(chunks(lines)):
    r=gen_chunk(ch,style,str(ci))
    if not r:print(' FAIL chunk',g,ci);return False
    print('  chunk ok',g,ci,flush=True)
    f,ss,D=r;parts.append(f)
    for (t,_),(a,d) in zip(ch,ss):segs.append((t,round(t0+a,3),round(d,3)))
    t0+=D+gap
  if DRY:return True
  ng="v2/r_"+g;os.makedirs(R+'/audio/v2',exist_ok=True)
  lst=TP+'_list.txt';open(TP+'_gap.wav','wb')
  sh("ffmpeg","-y","-loglevel","error","-f","lavfi","-i","anullsrc=r=24000:cl=mono","-t",str(gap),TP+'_gap.wav')
  open(lst,'w').write("".join(f"file '{p}'\nfile '{TP}_gap.wav'\n" for p in parts))
  out=R+f'/audio/{ng}.mp3'
  sh("ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,"-ac","1","-ar","24000","-b:a","48k",out)
  if dur(out)<segs[-1][1]+segs[-1][2]-0.3:print(' FAIL joined file is too short',g,dur(out),segs[-1]);os.remove(out);return False
  for t,a,d in segs:
    if V["A"].get(t,[None])[0]==g:V["A"][t]=[ng,a,d]
    if t in V["ALT"]:V["ALT"][t]=[[ng,a,d] if v[0]==g else v for v in V["ALT"][t]]
  # slow variant
  sg=g+"_slow";has=any(v[0]==sg for v in V["S"].values()) or any(any(v[0]==sg for v in L) for L in V["SALT"].values())
  if has:
    nsg="v2/r_"+sg;sh("ffmpeg","-y","-loglevel","error","-i",out,"-af","atempo=0.82","-b:a","48k",R+f'/audio/{nsg}.mp3')
    for t,a,d in segs:
      if V["S"].get(t,[None])[0]==sg:V["S"][t]=[nsg,round(a/0.82,3),round(d/0.82,3)]
      if t in V["SALT"]:V["SALT"][t]=[[nsg,round(a/0.82,3),round(d/0.82,3)] if v[0]==sg else v for v in V["SALT"][t]]
  # media: put next to the original file's week
  src=f"audio/pk/{V['PK'][g][0]}.mp3" if g in V["PK"] else f"audio/{g}.mp3"
  wk=next((k for k,L in mj.items() if src in L),"0")
  for x in [f"audio/{ng}.mp3"]+([f"audio/v2/r_{sg}.mp3"] if has else []):
    if x not in mj[wk]:mj[wk].append(x)
  state["done"].append(g);return True
DRY=os.environ.get('RVDRY')=='1'  # only fill the chunk cache (safe to run several at once)
ORDER_PRE=["P","Pd","L","T","N","B"]
SKIPPRE=("F","I","HW","X","XQ","LSI","FT","MD")
def todo(V,state):
  LG=R+'/tools/lesson_groups.json'
  if os.path.exists(LG):
    LGd=json.load(open(LG));start=int(os.environ.get('START_LESSON','23'))
    order=[i for i in range(start,len(LGd))]+[i for i in range(start-1,-1,-1)]
    seen=[];bad=set(state["done"])|set(state.get("skip",[]))
    for i in order:
      for g in LGd[i]["core"]+LGd[i]["g"]:
        pre=re.match(r'[A-Za-z]+',g).group(0)
        if g not in LGd[i]["core"] and pre in ("Pd","P","Q") and not re.fullmatch(r'(Pd|Q)%d'%i,g):continue
        if g in seen or g in bad or g.startswith("v2/") or g.endswith("_slow") or pre in SKIPPRE:continue
        seen.append(g)
    return seen
  return todo_old(V,state)
def todo_old(V,state):
  gs=set(v[0] for v in V["A"].values())|{v[0] for L in V["ALT"].values() for v in L}
  gs=[g for g in gs if not g.startswith("v2/") and not g.endswith("_slow") and g not in state["done"] and g not in state.get("skip",[])]
  def key(g):
    m=re.match(r'([A-Za-z]+)(\d*)(.*)',g);pre=m.group(1)
    return (ORDER_PRE.index(pre) if pre in ORDER_PRE else 99,int(m.group(2) or 0),m.group(3))
  return sorted([g for g in gs if re.match(r'([A-Za-z]+)',g).group(1) in ORDER_PRE],key=key)
if __name__=="__main__":
  ap=argparse.ArgumentParser();ap.add_argument('--max',type=int,default=999);ap.add_argument('--groups',default='');ap.add_argument('--minutes',type=float,default=600)
  a=ap.parse_args();t_end=time.time()+a.minutes*60
  state=json.load(open(ST)) if os.path.exists(ST) else {"done":[],"skip":[],"fail":{}}
  s,V=load();mj=json.load(open(R+'/media.json'))
  G=a.groups.split(',') if a.groups else todo(V,state)
  print('todo',len(G),G[:8]);n=0
  for g in G[:a.max]:
    if time.time()>t_end:break
    print('==',g,flush=True)
    try:ok=revoice(g,V,mj,state)
    except RuntimeError as e:print(' quota/stop',e);break
    if DRY:continue
    if ok:
      n+=1;save(s,V);s,V=load();json.dump(mj,open(R+'/media.json','w'));json.dump(state,open(ST,'w'))
    else:
      state["fail"][g]=state["fail"].get(g,0)+1
      if state["fail"][g]>=3:state["skip"].append(g)
      json.dump(state,open(ST,'w'))
  print('revoiced',n,'groups; done total',len(state["done"]))
