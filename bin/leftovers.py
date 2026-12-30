"""What a WordPress plugin leaves behind when it is deleted in wp-admin, and what it adds to a front page.
python bin/leftovers.py run N [workers] | run slug,slug [workers]      results: out/leftovers/*.json
Each plugin gets a new site: activate, open pages, deactivate, delete, open pages again. A plugin that does nothing (wpt-control)
goes through the same steps; whatever is there after it as well comes from WordPress and isn't counted."""
import sys,os,json,re,shutil,time,zipfile,multiprocessing as mp
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import bench as B
V='8.5.14'; OUT=B.ROOT+'/out/leftovers'; REAL=B.ROOT+'/core'
CONTROL='<?php\n/* Plugin Name: Control */\nregister_uninstall_hook(__FILE__, "wpt_control_gone"); function wpt_control_gone() {}\n'
def rows(q,db): return [l.split('\t') for l in B.sql(q,db).splitlines()]
def snap(db,content):
    s={}
    s['tables']={t:[int(float(z or 0)),int(n or 0)] for t,z,n in rows(f"select table_name,coalesce(data_length+index_length,0),coalesce(table_rows,0) from information_schema.tables where table_schema='{db}'",db)}
    s['options']={o:[int(n),a] for o,n,a in rows('select option_name,length(option_value),autoload from wp_options',db)}
    for k,q in dict(usermeta='select distinct meta_key,1 from wp_usermeta',postmeta='select distinct meta_key,1 from wp_postmeta',posts="select post_type,count(*) from wp_posts where post_status<>'auto-draft' group by 1",terms='select taxonomy,count(*) from wp_term_taxonomy group by 1',termmeta='select distinct meta_key,1 from wp_termmeta').items():
        s[k]={r[0]:int(r[1]) for r in rows(q,db)}
    cron=B.sql("select option_value from wp_options where option_name='cron'",db); s['cron']={h:1 for h in re.findall(r's:\d+:"([^"]+)";a:\d+:\{s:32:"[0-9a-f]{32}"',cron)}
    roles=B.sql("select option_value from wp_options where option_name='wp_user_roles'",db); s['roles']={r:1 for r in re.findall(r's:\d+:"([^"]+)";a:2:\{s:4:"name"',roles)}; s['caps']={c:1 for c in re.findall(r's:\d+:"([^"]+)";b:[01]',roles)}
    f={}
    for d,ds,fs in os.walk(content):
        r=os.path.relpath(d,content).replace('\\','/')
        if r=='.': ds[:]=[x for x in ds if x!='themes']
        for x in fs: p=(r+'/'+x).removeprefix('./'); f[p]=os.path.getsize(os.path.join(d,x))
        if not fs and not ds and r not in ('.','plugins','uploads'): f[r+'/']=0
    s['files']=f; return s
NOISE=re.compile(r'theme_files_patterns')   # WordPress' own, named after the folder of this test
def minus(a,b): return {k:{n:v for n,v in a[k].items() if n not in b[k] and not NOISE.search(n)} for k in a}
SAYS=re.compile(rb'''(['"])((?:(?!\1)[^\\\r\n]|\\.){12,260})\1''')
def settings(z,slug):
    """Texts in the plugin about deleting its data when it is removed: most likely a setting."""
    got=[]
    for n in z.namelist():
        if not n.endswith(('.php','.js')) or '/vendor/' in n or z.getinfo(n).file_size>3_000_000: continue
        for m in SAYS.finditer(z.read(n)):
            t=m.group(2)
            if re.search(rb'(?i)\b(delete|remove|erase|wipe|clean|keep|preserve)',t) and re.search(rb'(?i)uninstall|plugin is (deleted|removed)|(delet|remov)ing (the |this )?plugin|plugin deletion|deactivat',t) and b' ' in t.strip() and not re.search(rb'[<>{}$=;]|^\S+/',t):
                x=t.decode('utf-8','replace').replace("\\'","'")
                if x not in got: got.append(x)
    return got[:12]
DIFF=[]
def core_changes():
    out=[]; DIFF.clear()
    rd=lambda p: open(p,encoding='utf-8',errors='replace').read().replace(B.TMP,'').splitlines() if os.path.isfile(p) else []
    import difflib
    for n in sorted(set(os.listdir(REAL))|set(os.listdir(B.CORE))):
        a,b=REAL+'/'+n,B.CORE+'/'+n
        if n in ('wpt-delete.php','wp-content'): continue
        if n in('wp-config.php','.htaccess','.htaccess.bk') and rd(a)!=rd(b): DIFF.append([n,[l for l in difflib.unified_diff(rd(a),rd(b),lineterm='',n=0) if not l.startswith(('---','+++','@@'))][:60]])
        if not os.path.exists(b): out.append('deleted '+n); shutil.copy(a,b) if os.path.isfile(a) else shutil.copytree(a,b)
        elif not os.path.exists(a): out.append('added '+n); shutil.rmtree(b) if os.path.isdir(b) else os.remove(b)
        elif os.path.isfile(a) and open(a,'rb').read()!=open(b,'rb').read(): out.append('changed '+n); shutil.copy(a,b)
    return out
def run(slug,needs,control,zips):
    work=f'{B.TMP}/left-{slug}-{os.getpid()}'; content=work+'/c'; log=work+'/log'; db='wpl_'+re.sub(r'\W','_',slug)[:50]+('' if control is not None else '_c'+str(os.getpid()))
    shutil.rmtree(work,ignore_errors=True)
    for d in ('mu-plugins','uploads','plugins'): os.makedirs(content+'/'+d)
    shutil.copytree(REAL+'/wp-content/themes',content+'/themes'); shutil.copy(B.ROOT+'/bin/tester.php',content+'/mu-plugins/'); shutil.copy(B.ROOT+'/bin/stats.php',content+'/mu-plugins/'); B.newdb(db)
    try:
        for s in needs+([slug] if control is not None else []):
            with zipfile.ZipFile(zips[s]) as f: f.extractall(content+'/plugins')
        if control is None: os.makedirs(f'{content}/plugins/{slug}'); open(f'{content}/plugins/{slug}/{slug}.php','w').write(CONTROL)
        def go(s,q='',user=True,menu=None): 
            x=B.request(V,s,q,db,content,log,user,menu)
            return B.request(V,s,q,db,content,log,user,menu) if x['status'] in (301,302) and user else x
        def pages(menu=None):
            bad=[]
            for l,s,q,u in B.PAGES:
                x=go(s,q,u,menu if l=='dashboard' else None)
                if x['status']>=500 or x['status']==0: bad.append(l)
            return bad
        for s in needs: go('/wpt-plugin.php','do=activate&slug='+s)
        r={}; a=go('/wpt-plugin.php','do=activate&slug='+slug)
        if 'RESULT:' not in a['body']: a=go('/wpt-plugin.php','do=status&slug='+slug)
        r['activated']=a['body'].split('RESULT:')[-1][:200] if 'RESULT:' in a['body'] else f"stopped ({a['status']})"
        menu=work+'/menu.json'; r['bad']=pages(menu); own=json.load(open(menu)) if os.path.exists(menu) else []; r['menu']=own
        for m in [m for m in own if m not in (control or {}).get('menu',own) and not m.startswith(('http','separator'))][:12]:
            m=m.replace('&amp;','&'); s,_,q=m.partition('?')
            go('/wp-admin/'+s,q) if '.php' in s and os.path.exists(f'{B.CORE}/wp-admin/{s}') else go('/wp-admin/admin.php','page='+m)
        os.environ['WPT_STATS_FILE']=st=work+'/stats.json'
        def front(p,q=''):
            got=[]
            for _ in range(3):
                e=B.env; B.env=lambda *x,**k: e(*x,**dict(k,WPT_STATS=st))
                try: x=B.request(V,p,q,db,content,log,False)
                finally: B.env=e
                if os.path.exists(st): d=json.load(open(st)); d['size']=x['size']; got.append(d); os.remove(st)
            return got[-1] if got else None
        r['front']=front('/index.php','p=1'); r['snap_active']=snap(db,content)
        d=go('/wpt-plugin.php','do=deactivate&slug='+slug); r['deactivated']='RESULT:ok' in d['body']
        if os.path.exists(log): os.remove(log)
        d=go('/wpt-delete.php','slug='+slug); r['deleted']=d['body'].split('RESULT:')[-1][:300] if 'RESULT:' in d['body'] else f"stopped ({d['status']})"
        r['delete_log']=open(log,encoding='utf-8',errors='replace').read()[:3000] if os.path.exists(log) else ''; r['still_there']=os.path.isdir(f'{content}/plugins/{slug}')
        r['bad_after']=pages(); r['snap_end']=snap(db,content); r['core']=core_changes(); r['core_diff']=list(DIFF); return r
    finally: B.sql(f'DROP DATABASE IF EXISTS `{db}`'); shutil.rmtree(work,ignore_errors=True)
CONTROLS={}
def init(tables):
    B.TABLES[:]=tables; B.CORE=f'{B.TMP}/core-{os.getpid()}'; shutil.copytree(REAL,B.CORE); shutil.copy(B.ROOT+'/bin/wpt-delete.php',B.CORE)
def one(p):
    t=time.time(); slug=p['slug']; needs=list(p.get('requires_plugins') or []); out=dict(slug=slug,version=p['version'],when=time.strftime('%Y-%m-%d'),php=V)
    zips={s:f'{B.TMP}/{os.getpid()}-{s}.zip' for s in needs+[slug]}
    try:
        for s,z in zips.items():
            u='https://downloads.wordpress.org/plugin/'+s
            if not (s==slug and B.curl(f"{u}.{p['version']}.zip",z)) and not B.curl(u+'.zip',z): raise RuntimeError('download failed: '+s)
        k=tuple(needs)
        if k not in CONTROLS: CONTROLS[k]=run('wpt-control',needs,None,zips)
        c=CONTROLS[k]; r=run(slug,needs,c,zips)
        out.update(activated=r['activated'],deactivated=r['deactivated'],deleted=r['deleted'],delete_log=r['delete_log'],still_there=r['still_there'],bad=r['bad'],bad_after=r['bad_after'],core_diff=r['core_diff'],core=[x for x in r['core'] if x not in c['core']],
          front=dict(plugin=r['front'],without=c['front']),made=minus(r['snap_active'],c['snap_active']),left=minus(r['snap_end'],c['snap_end']))
        with zipfile.ZipFile(zips[slug]) as f:
            n=f.namelist(); out['says']=settings(f,slug); out['uninstall_file']=f'{slug}/uninstall.php' in n; out['uninstall_hook']=any(b'register_uninstall_hook' in f.read(x) for x in n if x.endswith('.php') and x.count('/')<5)
        out['made']['files']={k:v for k,v in out['made']['files'].items() if not k.startswith('plugins/'+slug+'/')}
    except Exception as e: out['error']=f'{type(e).__name__}: {e}'[:300]
    for z in zips.values():
        if os.path.exists(z): os.remove(z)
    json.dump(out,open(f'{OUT}/{slug}.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
    l=out.get('left',{}); return f"{slug} {out.get('error') or out['activated'][:30]+' del:'+out['deleted'][:40]} tables {len(l.get('tables',{}))} options {len(l.get('options',{}))} cron {len(l.get('cron',{}))} files {len(l.get('files',{}))} core {out.get('core')} {time.time()-t:.0f}s"
if __name__=='__main__':
    os.makedirs(OUT,exist_ok=True); db=B.start_db()
    try:
        B.setup(); a=sys.argv[2]; W=int(sys.argv[3]) if len(sys.argv)>3 else 5; lst=json.load(open(B.ROOT+'/out/plugins.json',encoding='utf-8')); t0=time.time()
        todo=[p for p in lst[:int(a)] if not os.path.exists(f"{OUT}/{p['slug']}.json")] if a.isdigit() else [p for p in lst if p['slug'] in a.split(',')]
        with mp.Pool(W,init,(B.TABLES,)) as pool:
            for l in pool.imap_unordered(one,todo): print(l,flush=True)
        print('done in',round(time.time()-t0),'s')
    finally:
        db.terminate(); db.wait(20)
        for d in os.listdir(B.TMP): shutil.rmtree(f'{B.TMP}/{d}',ignore_errors=True) if d.startswith('core-') else None
