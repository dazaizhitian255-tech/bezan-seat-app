import os, json, secrets, hmac, hashlib
import psycopg
from flask import Flask, request, jsonify, send_from_directory, send_file
import io, qrcode
app=Flask(__name__)
PASSWORD=os.environ.get('ADMIN_PASSWORD','')
DATABASE_URL=os.environ.get('DATABASE_URL','')
EVENT_TOKEN=os.environ.get('EVENT_TOKEN','')
if len(EVENT_TOKEN)<24: raise RuntimeError('EVENT_TOKEN must contain at least 24 characters')
if not PASSWORD or not DATABASE_URL: raise RuntimeError('ADMIN_PASSWORD and DATABASE_URL are required')
class Connection:
 def __init__(self): self.c=psycopg.connect(DATABASE_URL,sslmode='require',connect_timeout=10)
 def execute(self,sql,args=()): return self.c.execute(sql.replace('?', '%s'),args)
 def executemany(self,sql,args): return self.c.cursor().executemany(sql.replace('?', '%s'),args)
 def commit(self): self.c.commit()
 def close(self): self.c.close()
def connect():
 c=Connection()
 try:
  c.execute('SELECT pg_advisory_xact_lock(78123045)')
  c.execute('CREATE TABLE IF NOT EXISTS bezan_people(name TEXT PRIMARY KEY, seat TEXT UNIQUE)')
  c.execute('CREATE TABLE IF NOT EXISTS bezan_seats(code TEXT PRIMARY KEY)')
  c.execute('CREATE TABLE IF NOT EXISTS bezan_config(id INTEGER PRIMARY KEY, layout TEXT)')
  c.commit()
  c.execute('SELECT pg_advisory_xact_lock(78123045)')
  return c
 except Exception:
  c.close(); raise
def get_layout(c):
 row=c.execute('SELECT layout FROM bezan_config WHERE id=1').fetchone(); return json.loads(row[0]) if row else None
@app.get('/')
def home():
 if 'admin' in request.args: return admin()
 if not hmac.compare_digest(request.args.get('join',''),EVENT_TOKEN): return '参加URLを確認してください',403
 return send_from_directory('.', 'index.html')
def join_url():
 return (os.environ.get('PUBLIC_URL') or request.url_root).rstrip('/')+'/?join='+EVENT_TOKEN
@app.get('/qr')
def qr():
 if not hmac.compare_digest(request.args.get('join',''),EVENT_TOKEN): return '',403
 url=join_url()
 buf=io.BytesIO(); qrcode.make(url).save(buf,format='PNG'); buf.seek(0); return send_file(buf,mimetype='image/png')
@app.get('/admin')
def admin(): return send_from_directory('.', 'admin.html')
@app.get('/stage.jpeg')
def stage(): return send_from_directory('.', 'stage.jpeg')
@app.post('/api/<action>')
def api(action):
 d=request.get_json(silent=True) or {}
 if not isinstance(d,dict): return jsonify(error='入力が不正です'),400
 if action!='draw' and not hmac.compare_digest(str(d.get('password','')),PASSWORD): return jsonify(error='管理者パスワードが違います'),403
 if action=='draw' and not hmac.compare_digest(str(d.get('join','')),EVENT_TOKEN): return jsonify(error='参加URLを確認してください'),403
 c=None
 try:
  c=connect()
  if action!='draw' and (not PASSWORD or not hmac.compare_digest(str(d.get('password','')),PASSWORD)): return jsonify(error='管理者パスワードが違います'),403
  if action=='setup':
   counts=[int(x.strip()) for x in d['counts'].split(',')]; limit=int(d['peopleCount']); fixed={}
   layout=d.get('layout',{}); tables=layout.get('tables',[])
   if len(tables)!=len(counts) or any(t.get('n')!=n or t.get('shape') not in ('round','long') or not all(isinstance(t.get(k),(int,float)) and 0<=t[k]<=100 for k in ('x','y')) or t.get('rotation') not in (0,90,180,270) for t,n in zip(tables,counts)): raise ValueError('配置を確認してください')
   if not 1<=len(counts)<=26 or any(not 1<=x<=999 for x in counts): raise ValueError('卓数・席数を確認してください')
   seats=[f'{chr(65+i)}-{j:02d}' for i,n in enumerate(counts) for j in range(1,n+1)]
   if not 1<=limit<=len(seats): raise ValueError('参加人数または席数を確認してください')
   layout['peopleCount']=limit
   for line in d.get('fixed','').splitlines():
    if not line.strip(): continue
    n,s=map(str.strip,line.split('=')); s=s.upper()
    if not n or len(n)>60 or s not in seats or n in fixed or s in fixed.values(): raise ValueError('固定席の指定が不正です')
    fixed[n]=s
   if len(fixed)>limit: raise ValueError('固定席が参加人数を超えています')
   c.execute('DELETE FROM bezan_people'); c.execute('DELETE FROM bezan_seats'); c.executemany('INSERT INTO bezan_seats VALUES (?)',[(s,) for s in seats]); c.executemany('INSERT INTO bezan_people VALUES (?,?)',list(fixed.items())); c.execute('INSERT INTO bezan_config VALUES (1,?) ON CONFLICT (id) DO UPDATE SET layout=EXCLUDED.layout',(json.dumps(layout),)); c.commit(); return jsonify(ok=True)
  if action=='results': return jsonify(layout=get_layout(c),rows=[dict(name=n,seat=s) for n,s in c.execute('SELECT name,seat FROM bezan_people ORDER BY name')],joinUrl=join_url())
  if action=='draw':
   n=str(d.get('name','')).strip(); row=c.execute('SELECT seat FROM bezan_people WHERE name=?',(n,)).fetchone()
   layout=get_layout(c)
   if not layout or 'peopleCount' not in layout: return jsonify(error='管理者が新規設定を保存してください'),409
   if not n or len(n)>60: return jsonify(error='名前を入力してください'),400
   if row is None:
    if c.execute('SELECT COUNT(*) FROM bezan_people').fetchone()[0]>=layout['peopleCount']: return jsonify(error='受付人数に達しました'),409
    c.execute('INSERT INTO bezan_people VALUES (?,NULL)',(n,))
   s=row[0] if row else None
   if not s:
    free=[x[0] for x in c.execute('SELECT code FROM bezan_seats WHERE code NOT IN (SELECT seat FROM bezan_people WHERE seat IS NOT NULL)')]
    if not free: return jsonify(error='空席がありません'),409
    s=secrets.choice(free); c.execute('UPDATE bezan_people SET seat=? WHERE name=?',(s,n))
   c.commit(); return jsonify(seat=s,layout=layout)
  return jsonify(error='不明な操作'),404
 except (ValueError,KeyError,TypeError) as e: return jsonify(error='設定または入力を確認してください'),400
 except psycopg.Error: return jsonify(error='データベース接続エラー。再試行してください'),503
 finally:
  if c is not None: c.close()
if __name__=='__main__': app.run(host='0.0.0.0',port=int(os.environ.get('PORT',8000)))
