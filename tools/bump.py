import re,os
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
s=open(R+'/index.html').read();v=int(re.search(r'APPV=(\d+)',s).group(1))+1
s=re.sub(r'APPV=\d+',f'APPV={v}',s,count=1);open(R+'/index.html','w').write(s)
w=open(R+'/sw.js').read();w=re.sub(r'english-v\d+',f'english-v{v}',w);open(R+'/sw.js','w').write(w);print(v)
