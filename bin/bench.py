"""WordPress plugins on several PHP versions. See README.md.  python bin/bench.py setup | run N [workers] | run slug,slug"""
import sys,os,json,re,subprocess,shutil,time,zipfile,hashlib,threading
from concurrent.futures import ThreadPoolExecutor
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace('\\','/'); PHPS=os.path.abspath(os.environ.get('PHP_BUILDS',ROOT+'/../php-upgrade/php')).replace('\\','/')   # one folder per version, unpacked from php.net
VERS=['8.4.29','8.5.14','8.6.1']; CORE=ROOT+'/core'; TMP=ROOT+'/tmp'; CACHE=ROOT+'/cache'; OUT=ROOT+'/out/'+os.environ.get('RESULTS','results')   # RESULTS=again for the second run
MB='C:/Program Files/MariaDB 12.2/bin/'; PORT='33921'
def curl(url,to):
    r=subprocess.run(['curl','-sfL','--ssl-no-revoke','-m','180','-o',to,url]); return r.returncode==0
def sql(q,db=None):
    r=subprocess.run([MB+'mariadb.exe','--no-defaults','-h127.0.0.1','-P'+PORT,'-uroot','-N','-B']+([db] if db else []),input=q,capture_output=True,text=True,encoding='utf-8')
    if r.returncode: raise RuntimeError(r.stderr[:300])
    return r.stdout
def ini(v):
    p=f'{ROOT}/tmp/php-{v}.ini'; ext=['curl','exif','fileinfo','gd','intl','mbstring','mysqli','openssl','zip','sodium','soap']
    ext=[e for e in ext if os.path.exists(f'{PHPS}/{v}/ext/php_{e}.dll')]
    open(p,'w').write('\n'.join([f'extension_dir="{PHPS}/{v}/ext"']+[f'extension={e}' for e in ext]+['error_reporting=-1','display_errors=0','log_errors=1','html_errors=0','log_errors_max_len=0','ignore_repeated_errors=0',
     'memory_limit=768M','max_execution_time=90','date.timezone=UTC','allow_url_fopen=0','SMTP=127.0.0.1','smtp_port=9','cgi.force_redirect=0','cgi.fix_pathinfo=1','variables_order=EGPCS','sys_temp_dir="'+TMP+'/t"','upload_tmp_dir="'+TMP+'/t"',
     'open_basedir="'+CORE+';'+TMP+'"','disable_functions=exec,shell_exec,system,passthru,proc_open,popen,pcntl_exec,dl'])+'\n'); return p
def env(db,content,log,**kw):
    e={k:os.environ[k] for k in ('SystemRoot','windir','COMSPEC') if k in os.environ}
    e.update(TEMP=TMP+'/t',TMP=TMP+'/t',WPT_DB=db,WPT_CONTENT=content,WPT_LOG=log,http_proxy='http://127.0.0.1:9',https_proxy='http://127.0.0.1:9',all_proxy='http://127.0.0.1:9'); e.update(kw); return e
def request(v,script,query,db,content,log,user=True,menu=None,limit=100):
    e=env(db,content,log,GATEWAY_INTERFACE='CGI/1.1',SERVER_PROTOCOL='HTTP/1.1',SERVER_SOFTWARE='Apache',REQUEST_METHOD='GET',REDIRECT_STATUS='200',SCRIPT_FILENAME=CORE+script,SCRIPT_NAME=script,DOCUMENT_ROOT=CORE,
      REQUEST_URI=('/' if script=='/index.php' else script)+('?'+query if query else ''),QUERY_STRING=query,HTTP_HOST='wptest.local',SERVER_NAME='wptest.local',SERVER_PORT='80',REMOTE_ADDR='127.0.0.1',HTTP_USER_AGENT='Mozilla/5.0 (plugin test)',HTTP_ACCEPT='text/html')
    if user: e['WPT_USER']='1'
    if menu: e['WPT_MENU']=menu
    t=time.time()
    try: r=subprocess.run([f'{PHPS}/{v}/php-cgi.exe','-c',f'{TMP}/php-{v}.ini'],env=e,capture_output=True,timeout=limit,cwd=CORE+os.path.dirname(script),creationflags=LOW)
    except subprocess.TimeoutExpired: return dict(status=0,size=0,ms=limit*1000,body='',where='')
    head,_,body=r.stdout.partition(b'\r\n\r\n'); m=re.search(rb'^Status: (\d+)',head,re.M); loc=re.search(rb'^Location: (.*?)\r?$',head,re.M|re.I)
    return dict(status=int(m.group(1)) if m else 200,size=len(body),ms=int((time.time()-t)*1000),body=body.decode('utf-8','replace'),where=loc.group(1).decode('utf-8','replace') if loc else '',code=r.returncode)
KIND=re.compile(r'PHP (Fatal error|Parse error|Warning|Notice|Deprecated|Recoverable fatal error|User \w+|Core \w+|Compile \w+):\s+(.*?)(?= in [A-Za-z]:[\\/]| in Unknown| in [^\s]+\.php)(?: in (.*?)(?: on line |:)(\d+))?',re.S)
def clean(s,content):
    s=s.replace('\\','/')
    for p in (content,CORE,TMP,ROOT,PHPS): s=s.replace(p,'').replace(p.lower(),'')
    return s
def parse(log,content):
    if not os.path.exists(log): return []
    t=open(log,encoding='utf-8',errors='replace').read(); os.remove(log); out=[]
    for entry in re.split(r'(?m)^(?=\[\d\d-\w{3}-\d{4} )',t):
        m=KIND.search(entry)
        if m: out.append((m.group(1),clean(m.group(2),content).strip()[:400],clean(m.group(3) or '',content).lstrip('/'),int(m.group(4) or 0)))
    return out
def restore():
    """Some security and cache plugins change wp-config.php or .htaccess, which all tests share."""
    if open(CORE+'/wp-config.php','rb').read()!=open(ROOT+'/bin/wp-config.php','rb').read(): shutil.copy(ROOT+'/bin/wp-config.php',CORE)
    for f in ('.htaccess','.htaccess.bk'):
        if os.path.exists(CORE+'/'+f): os.remove(CORE+'/'+f)
def newdb(name): 
    q=f'DROP DATABASE IF EXISTS `{name}`; CREATE DATABASE `{name}`;'+''.join(f'CREATE TABLE `{name}`.`{t}` LIKE `wpt_template`.`{t}`; INSERT INTO `{name}`.`{t}` SELECT * FROM `wpt_template`.`{t}`;' for t in TABLES); sql(q)
TABLES=[]; LOW=0x00004000   # below normal priority, so the PC stays usable
PAGES=[('home','/index.php','',False),('post','/index.php','p=1',False),('search','/index.php','s=hello',False),('feed','/index.php','feed=rss2',False),('rest api','/index.php','rest_route=/',False),('login','/wp-login.php','',False),
 ('dashboard','/wp-admin/index.php','',True),('plugins','/wp-admin/plugins.php','',True),('posts','/wp-admin/edit.php','',True),('new post','/wp-admin/post-new.php','',True),('settings','/wp-admin/options-general.php','',True),('users','/wp-admin/users.php','',True),('widgets or menus','/wp-admin/themes.php','',True),('cron','/wp-cron.php','',False)]
def lint(v,folder):
    files=[os.path.join(d,f) for d,_,fs in os.walk(folder) for f in fs if f.endswith('.php')]; found=[]
    for i in range(0,len(files),60):
        r=subprocess.run([f'{PHPS}/{v}/php.exe','-n','-d','display_errors=1','-d','error_reporting=-1','-d','html_errors=0','-l']+files[i:i+60],capture_output=True,cwd=folder,creationflags=LOW)
        for m in re.finditer(r'^(?:PHP )?(Fatal error|Parse error|Warning|Deprecated):\s+(.*?) in (.*?) on line (\d+)',r.stdout.decode('utf-8','replace'),re.M):
            found.append((m.group(1),m.group(2),os.path.relpath(m.group(3),folder).replace('\\','/'),int(m.group(4))))
    return len(files),sorted(set(found))
def fetch(slug,ver=None):
    z=f'{CACHE}/{slug}.zip'
    if not os.path.exists(z) and not curl(f'https://downloads.wordpress.org/plugin/{slug}'+(f'.{ver}' if ver else '')+'.zip',z) and not curl(f'https://downloads.wordpress.org/plugin/{slug}.zip',z): return None
    return z
def test(p,base,deps=()):
    slug=p['slug']; res=dict(slug=slug,name=p.get('name',slug),version=p.get('version',''),installs=p.get('active_installs',0),requires_php=p.get('requires_php') or '',tested_wp=p.get('tested',''),updated=p.get('last_updated',''),needs=list(p.get('requires_plugins') or []),php={},when=time.strftime('%Y-%m-%d'))
    work=f'{TMP}/{slug or "none"}'
    try:
        def version(v):
            db='wpt_'+re.sub(r'\W','_',slug or 'none')[:40]+'_'+v.replace('.','_'); content=f'{work}/{v}'; log=f'{work}/{v}.log'
            shutil.rmtree(content,ignore_errors=True); os.makedirs(content+'/mu-plugins'); os.makedirs(content+'/uploads'); shutil.copytree(CORE+'/wp-content/themes',content+'/themes'); os.makedirs(content+'/plugins'); shutil.copy(ROOT+'/bin/tester.php',content+'/mu-plugins/tester.php')
            newdb(db); r=dict(pages=[],messages=[],lint=[]); msgs={}
            def note(where):
                for m in parse(log,content): msgs.setdefault(m,[]).append(where) if where not in msgs.get(m,[]) else None
            for s in [*res['needs'],slug] if slug else []:
                z=fetch(s)
                if not z: raise RuntimeError('download failed: '+s)
                with zipfile.ZipFile(z) as f: f.extractall(content+'/plugins')
            if slug: r['files'],r['lint']=lint(v,f'{content}/plugins/{slug}')
            for s in res['needs']: request(v,'/wpt-plugin.php',f'do=activate&slug={s}',db,content,log); parse(log,content)
            if slug:
                a=request(v,'/wpt-plugin.php',f'do=activate&slug={slug}',db,content,log); note('activation')
                if 'RESULT:' not in a['body'] and a['status'] in (200,302): a=request(v,'/wpt-plugin.php',f'do=status&slug={slug}',db,content,log); parse(log,content)   # some plugins open a welcome page and stop there
                r['activated']=a['body'].split('RESULT:')[-1][:200] if 'RESULT:' in a['body'] else f"stopped (status {a['status']})"
            menu=f'{work}/{v}.menu.json'; pages=list(PAGES); done=0
            for i,(label,script,q,user) in enumerate(pages):
                x=request(v,script,q,db,content,log,user,menu if label=='dashboard' else None)
                if x['status'] in (301,302) and user: x=request(v,script,q,db,content,log,user,menu if label=='dashboard' else None)   # first visit often opens a welcome page
                if x['status']==0 or x['status']>=500: note(label); time.sleep(2); x=dict(request(v,script,q,db,content,log,user),retried=True)
                note(label); r['pages'].append(dict(page=label,status=x['status'],size=x['size'],ms=x['ms']))
            own=[]
            if os.path.exists(menu): own=[m for m in json.load(open(menu)) if m not in base.get('menu',{}).get(v,[]) and not m.startswith(('http','separator'))]
            if not slug: res.setdefault('menu',{})[v]=json.load(open(menu)) if os.path.exists(menu) else []
            for m in own[:12]:
                m=m.replace('&amp;','&')
                if '.php' in m.split('?')[0] and os.path.exists(f"{CORE}/wp-admin/{m.split('?')[0]}"): s,_,q=m.partition('?'); s='/wp-admin/'+s
                else: s,q='/wp-admin/admin.php','page='+m
                x=request(v,s,q,db,content,log,True); lab='own: '+m[:60]; note(lab)
                if x['status']==0 or x['status']>=500: time.sleep(2); x=request(v,s,q,db,content,log,True); note(lab); r['pages'].append(dict(page=lab,status=x['status'],size=x['size'],ms=x['ms']))
            if slug:
                d=request(v,'/wpt-plugin.php',f'do=deactivate&slug={slug}',db,content,log); note('deactivation'); r['deactivated']='RESULT:ok' in d['body']
            r['messages']=[dict(kind=k,text=t,file=f,line=l,pages=w) for (k,t,f,l),w in msgs.items() if (k,t,f,l) not in base.get('seen',{}).get(v,set())]
            if not slug: res.setdefault('seen',{})[v]=set(msgs)
            sql(f'DROP DATABASE `{db}`'); shutil.rmtree(content,ignore_errors=True); return r
        for s in [*res['needs'],slug] if slug else []:
            if not fetch(s): raise RuntimeError('download failed: '+s)
        with ThreadPoolExecutor(3) as ex: res['php']=dict(zip(VERS,ex.map(version,VERS)))
    except Exception as e: res['error']=f'{type(e).__name__}: {e}'[:300]
    shutil.rmtree(work,ignore_errors=True); restore(); return res
def start_db():
    d=ROOT+'/db'
    if not os.path.exists(d+'/mysql'): os.makedirs(d,exist_ok=True); subprocess.run([MB+'mariadb-install-db.exe','--datadir='+d],check=True,capture_output=True)
    p=subprocess.Popen([MB+'mariadbd.exe','--no-defaults','--datadir='+d,'--port='+PORT,'--bind-address=127.0.0.1','--innodb-flush-log-at-trx-commit=0','--innodb-buffer-pool-size=512M','--max-connections=200','--skip-log-bin','--innodb-doublewrite=0'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(60):
        try: sql('select 1'); return p
        except Exception: time.sleep(.5)
    raise SystemExit('database did not start')
def setup():
    os.makedirs(TMP+'/t',exist_ok=True); [ini(v) for v in VERS]
    if not os.path.exists(CORE+'/wp-load.php'):
        z=CACHE+'/wordpress.zip'; curl('https://downloads.wordpress.org/release/wordpress-7.2.zip',z); curl('https://downloads.wordpress.org/release/wordpress-7.2.zip.sha1',z+'.sha1')
        assert hashlib.sha1(open(z,'rb').read()).hexdigest()==open(z+'.sha1').read().strip(),'checksum'; print('WordPress 7.2, checksum ok')
        with zipfile.ZipFile(z) as f: f.extractall(ROOT+'/x'); shutil.move(ROOT+'/x/wordpress',CORE); shutil.rmtree(ROOT+'/x')
    for f in ('wp-config.php','wpt-install.php','wpt-plugin.php'): shutil.copy(ROOT+'/bin/'+f,CORE)
    restore()
    if 'wpt_template' not in sql('show databases'):
        sql('create database wpt_template'); c=TMP+'/inst'; os.makedirs(c+'/plugins',exist_ok=True); shutil.copytree(CORE+'/wp-content/themes',c+'/themes',dirs_exist_ok=True)
        print(request(VERS[0],'/wpt-install.php','','wpt_template',c,TMP+'/inst.log',False)['body'][-200:]); print(parse(TMP+'/inst.log',c)[:3])
    TABLES[:]=sql('show tables','wpt_template').split(); print(len(TABLES),'tables')
if __name__=='__main__':
    db=start_db()
    try:
        setup(); t0=time.time(); base=test(dict(slug=''),{}); print('without plugins:',base.get('error') or {v:([ (p['page'],p['status']) for p in r['pages'] if p['status']!=200],len(r['messages'])) for v,r in base['php'].items()},round(time.time()-t0),'s')
        if sys.argv[1]=='run':
            os.makedirs(OUT,exist_ok=True); lst=json.load(open(ROOT+'/out/plugins.json',encoding='utf-8')); a=sys.argv[2]; W=int(sys.argv[3]) if len(sys.argv)>3 else 4
            todo=lst[:int(a)] if a.isdigit() else [p for p in lst if p['slug'] in a.split(',')]
            todo=[p for p in todo if not a.isdigit() or not os.path.exists(f"{OUT}/{p['slug']}.json")]
            lock=threading.Lock()
            def one(p):
                s=time.time()
                with lock: fetch(p['slug'],p['version'])          # one download at a time
                r=test(p,base); json.dump(r,open(f"{OUT}/{p['slug']}.json",'w',encoding='utf-8'),ensure_ascii=False,indent=1)
                try: os.remove(f"{CACHE}/{p['slug']}.zip") if p['slug'] not in ('woocommerce','elementor') else None
                except OSError: pass
                print(p['slug'],p['version'],r.get('error') or ' | '.join(f"{v[:3]} {x['activated'][:40]} m{len(x['messages'])} l{len(x['lint'])} bad{[q['page']+' '+str(q['status']) for q in x['pages'] if q['status']>=500 or q['status']==0][:3]}" for v,x in r['php'].items()),round(time.time()-s),'s',flush=True)
            with ThreadPoolExecutor(W) as ex: list(ex.map(one,todo))
            print('done in',round(time.time()-t0),'s')
    finally: db.terminate(); db.wait(20)
