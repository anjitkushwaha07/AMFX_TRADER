import os, sqlite3, json, secrets, hmac, html, re, math
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit, parse_qs
from pathlib import Path
from email.parser import BytesParser
from email.policy import default
ROOT=Path(__file__).parent; DATA=Path(os.getenv('DATA_DIR',str(ROOT/'data'))); DATA.mkdir(exist_ok=True,parents=True)
PASSWORD=os.getenv('ADMIN_PASSWORD',''); EA=os.getenv('EA_SECRET',''); sessions=set()
def db():
 c=sqlite3.connect(DATA/'site.db'); c.row_factory=sqlite3.Row; return c
with db() as c:
 c.executescript('CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY, value TEXT); CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY,name TEXT,rating INTEGER,review TEXT,approved INTEGER DEFAULT 0); CREATE TABLE IF NOT EXISTS accounts(account TEXT PRIMARY KEY,name TEXT,profit REAL DEFAULT 0,status TEXT DEFAULT "pending"); CREATE TABLE IF NOT EXISTS uploads(id TEXT PRIMARY KEY,name TEXT,body BLOB);')
 c.execute('INSERT OR IGNORE INTO config VALUES(1,?)',(json.dumps({'brand':'AMFX TRADER','robots':[],'videos':[]}),))
def esc(s): return html.escape(str(s),quote=True)
class H(BaseHTTPRequestHandler):
 def send(self,body,status=200,typ='text/html; charset=utf-8',headers={}):
  if isinstance(body,str): body=body.encode()
  self.send_response(status); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(body))); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Cache-Control','no-store'); self.send_header('X-Frame-Options','DENY')
  for k,v in headers.items(): self.send_header(k,v)
  self.end_headers(); self.wfile.write(body)
 def js(self,x,status=200): self.send(json.dumps(x),status,'application/json')
 def token(self): return next((x.strip()[4:] for x in self.headers.get('Cookie','').split(';') if x.strip().startswith('sid=')), '')
 def auth(self): return self.token() in sessions
 def page(self,s): self.send('<meta charset=utf-8><meta name=viewport content="width=device-width"><title>AMFX Admin</title><style>body{background:#101827;color:#eee;font:16px system-ui;max-width:900px;margin:30px auto;padding:15px}input,textarea,button,select{padding:10px;margin:5px;background:#243149;color:white;border:1px solid #65748a;border-radius:6px}textarea{width:95%;height:300px}a{color:gold}section{border:1px solid #45536a;padding:15px;margin:15px 0}</style>'+s)
 def do_GET(self):
  u=urlsplit(self.path); q=parse_qs(u.query); p=u.path
  with db() as c:
   if p=='/': return self.send((ROOT/'index.html').read_bytes())
   if p=='/health': return self.js({'ok':True})
   if p=='/api.php':
    f=q.get('fetch',[''])[0]
    if f=='config': return self.js(json.loads(c.execute('SELECT value FROM config').fetchone()[0]))
    if f=='reviews':
     rows=[dict(r) for r in c.execute('SELECT name,rating,review FROM reviews WHERE approved=1 ORDER BY id DESC')]; return self.js({'rows':rows,'count':len(rows),'average':round(sum(r['rating'] for r in rows)/len(rows),1) if rows else 0})
    if f=='leaderboard': return self.js([{'name':r['name'],'profit':f"[USD] +${r['profit']:.2f}"} for r in c.execute('SELECT name,profit FROM accounts WHERE status="approved" AND profit>0 ORDER BY profit DESC LIMIT 20')])
   if p.startswith('/file/'):
    r=c.execute('SELECT * FROM uploads WHERE id=?',(p[6:],)).fetchone()
    if r:
     ext=Path(r['name']).suffix.lower(); typ={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.mp4':'video/mp4'}.get(ext,'application/octet-stream'); return self.send(r['body'],typ=typ,headers={'Content-Disposition':('inline' if typ.startswith(('image/','video/')) else 'attachment')+'; filename="'+r['name']+'"'})
   if p=='/admin':
    if not self.auth(): return self.page('<h1>AMFX Private Admin</h1><form method=post><input type=hidden name=action value=login><input type=password name=password required><button>Login</button></form>')
    t=esc(self.token()); hidden=f'<input type=hidden name=csrf value="{t}">'; cfg=esc(json.dumps(json.loads(c.execute('SELECT value FROM config').fetchone()[0]),indent=2)); s='<h1>AMFX Admin</h1><a href="/">Customer website</a><section><h2>Website settings</h2><form method=post>'+hidden+'<input type=hidden name=action value=config><textarea name=config>'+cfg+'</textarea><button>Save & Publish</button></form></section><section><h2>Upload photo / robot / video</h2><form method=post enctype=multipart/form-data>'+hidden+'<input type=hidden name=action value=upload><input type=file name=file required><select name=kind><option>robot</option><option>photo</option><option>video</option></select><button>Upload</button></form>'
    for r in c.execute('SELECT id,name FROM uploads'): s+=f'<p><a href="/file/{r[0]}">{esc(r[1])}</a></p>'
    s+='</section><section><h2>Reviews</h2>'
    for r in c.execute('SELECT * FROM reviews ORDER BY id DESC'): s+=f'<p>{esc(r[1])} | {r[2]} stars | {esc(r[3])} | approved={r[4]}</p><form method=post>{hidden}<input type=hidden name=id value={r[0]}><button name=action value=approve>Approve</button><button name=action value=reject>Reject</button><button name=action value=delete>Delete</button></form>'
    s+='</section><section><h2>Licenses</h2><form method=post>'+hidden+'<input name=account placeholder="Account ID" required><input name=name placeholder="Display name"><select name=status><option>pending</option><option>approved</option><option>revoked</option></select><button name=action value=license>Save</button></form>'
    for r in c.execute('SELECT * FROM accounts'): s+=f'<p>{esc(r[0])} | {esc(r[1])} | {r[2]} | {esc(r[3])}</p>'
    return self.page(s+'</section><form method=post>'+hidden+'<button name=action value=logout>Logout</button></form>')
  self.send('Not found',404)
 def do_POST(self):
  try:
   n=int(self.headers.get('Content-Length','0')); assert 0<n<=30*1024*1024
   raw=self.rfile.read(n); ct=self.headers.get('Content-Type',''); files={}
   if ct.startswith('multipart/'):
    msg=BytesParser(policy=default).parsebytes(('Content-Type: '+ct+'\r\n\r\n').encode()+raw); d={}
    for part in msg.iter_parts():
     k=part.get_param('name',header='content-disposition'); b=part.get_payload(decode=True)
     if part.get_filename(): files[k]=(part.get_filename(),b)
     else: d[k]=b.decode()
   elif ct.startswith('application/json'): d=json.loads(raw)
   else: d={k:v[0] for k,v in parse_qs(raw.decode()).items()}
   a=d.get('action'); p=urlsplit(self.path).path
   with db() as c:
    if p=='/admin':
     if a=='login':
      if not PASSWORD or not hmac.compare_digest(str(d.get('password','')),PASSWORD): return self.send('Invalid login or password not configured',403)
      t=secrets.token_urlsafe(32); sessions.add(t); return self.send('',303,headers={'Location':'/admin','Set-Cookie':f'sid={t}; HttpOnly; SameSite=Strict; Path=/'+('; Secure' if os.getenv('HTTPS')=='1' else '')})
     if not self.auth() or d.get('csrf')!=self.token(): return self.send('Forbidden',403)
     if a=='logout': sessions.discard(self.token())
     elif a=='config':
      v=json.loads(d['config']); assert isinstance(v,dict); c.execute('UPDATE config SET value=?',(json.dumps(v),))
     elif a=='upload':
      name,b=files['file']; name=re.sub(r'[^a-zA-Z0-9._ -]','_',Path(name).name)[:120]; ext=Path(name).suffix.lower(); kind=d['kind']; assert ext in {'robot':['.ex5','.mq5','.zip'],'photo':['.png','.jpg','.jpeg','.webp'],'video':['.mp4']}[kind]; i=secrets.token_hex(16); c.execute('INSERT INTO uploads VALUES(?,?,?)',(i,name,b)); v=json.loads(c.execute('SELECT value FROM config').fetchone()[0]); url='/file/'+i
      if kind=='photo': v['photo']=url
      elif kind=='robot': v.setdefault('robots',[]).append({'name':name,'file':url})
      else: v.setdefault('uploadedVideos',[]).append(url)
      c.execute('UPDATE config SET value=?',(json.dumps(v),))
     elif a in ('approve','reject'): c.execute('UPDATE reviews SET approved=? WHERE id=?',(int(a=='approve'),int(d['id'])))
     elif a=='delete': c.execute('DELETE FROM reviews WHERE id=?',(int(d['id']),))
     elif a=='license':
      assert d['status'] in ('pending','approved','revoked'); c.execute('INSERT INTO accounts(account,name,status) VALUES(?,?,?) ON CONFLICT(account) DO UPDATE SET name=excluded.name,status=excluded.status',(d['account'],d.get('name',''),d['status']))
     c.commit(); return self.send('',303,headers={'Location':'/admin'})
    if p=='/api.php':
     if a=='review':
      name=d['name'].strip(); review=d['review'].strip(); rating=int(d['rating']); assert 0<len(name)<=80 and 0<len(review)<=1000 and 1<=rating<=5; c.execute('INSERT INTO reviews(name,rating,review) VALUES(?,?,?)',(name,rating,review)); c.commit(); return self.js({'ok':True})
     if not EA or not hmac.compare_digest(str(d.get('secret','')),EA): return self.js({'error':'Forbidden'},403)
     account=str(d['account']); c.execute('INSERT OR IGNORE INTO accounts(account,name) VALUES(?,?)',(account,str(d.get('name','Trader'))[:80])); r=c.execute('SELECT status FROM accounts WHERE account=?',(account,)).fetchone(); status=r[0]
     if a=='report' and status=='approved':
      profit=float(d['profit']); assert math.isfinite(profit); c.execute('UPDATE accounts SET profit=? WHERE account=?',(profit,account))
     c.commit(); return self.js({'status':status,'approved':status=='approved'})
  except (ValueError,KeyError,AssertionError,TypeError): return self.js({'error':'Invalid request'},400)
  self.send('Not found',404)
if __name__=='__main__': ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8000'))),H).serve_forever()
