"""Builds the static site from out/results/*.json into site/.  python bin/build.py"""
import os,json,re,html,glob,shutil,datetime,csv,collections
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); S=R+'/site'; HOST='https://plugins.tollward.com'
V=['8.4.29','8.5.14','8.6.1']; SH={'8.4.29':'8.4','8.5.14':'8.5','8.6.1':'8.6'}; e=lambda x:html.escape(str(x),quote=True)
# Caused by our bench (locked folders, no network, programs switched off), not by the plugin
OURS=re.compile(r'open_basedir|include_path=|disabled for security|127\.0\.0\.1|Failed to (connect|open stream)|SMTP|mail\(\)|getaddrinfo|allow_url_fopen|php_network|Connection refused|has been disabled|No network in the test|cURL|Permission denied|Undefined array key "(HTTPS|HTTP_[A-Z_]+|SERVER_ADDR|REMOTE_PORT|SERVER_PORT|REQUEST_SCHEME)"',re.I)
FATAL=('Fatal error','Parse error','Recoverable fatal error','Compile error')
def repair(slug,k,t,f,l):
    """The message itself can contain ' in ' (Using ${var} in strings ...): put it back together, and drop the test folder."""
    f=f.replace('\\','/')
    if ' in ' in f: a,_,f=f.rpartition(' in '); t=re.sub(r' in (\.\./)+',' in ',f'{t} in {a}')
    m=f'/plugins/{slug}/'; return k,t,(f.split(m)[-1] if m in f else f),l
def load():
    out=[]
    for f in sorted(glob.glob(R+'/out/results/*.json')):
        d=json.load(open(f,encoding='utf-8'))
        if d.get('error') or len(d['php'])<3: continue
        for v in V: d['php'][v]['lint']=sorted({repair(d['slug'],*x) for x in d['php'][v]['lint']},key=lambda x:(x[2],x[3]))
        out.append(judge(d))
    return sorted(out,key=lambda d:(-d['installs'],d['name'].lower()))
NOTES={'mailpoet':'The notice is harmless here: MailPoet makes random text with <code>base_convert()</code>, and since 8.6 PHP mentions it when the number is too large to convert exactly. PHP 8.4 and 8.5 give the same result without saying so.'}   # checked by hand
NAMES={'elementor':'Elementor','google-analytics-for-wordpress':'MonsterInsights'}
def short(d):
    n=re.split(r'\s+[–—|-]\s+|:\s|\s\(',d['name'])[0].strip(' ,'); return NAMES.get(d['slug'],n if len(n)>2 else d['name'])
AGAIN=R+'/out/again/'
def seen_twice(d):
    """Results of the second run, if there was one: what doesn't happen twice doesn't count."""
    p=AGAIN+d['slug']+'.json'
    if not os.path.exists(p): return None
    a=json.load(open(p,encoding='utf-8')); return None if a.get('error') or a['version']!=d['version'] else a
def judge(d):
    d['name']=short(d)
    pre=f"plugins/{d['slug']}/"; d['v']={}
    for v in V:
        r=d['php'][v]; ms=[m for m in r['messages'] if m['file'].startswith(pre) and not OURS.search(m['text']) and not m['kind'].startswith('User')]
        for m in ms: m['short']=m['file'][len(pre):]; m['head']=m['text'].split('\n')[0].split(' Stack trace')[0].replace('Uncaught ','')
        r['ms']=ms; r['fatal']=[m for m in ms if m['kind'] in FATAL]; r['warn']=[m for m in ms if m['kind'] in('Warning','Notice')]; r['dep']=[m for m in ms if m['kind']=='Deprecated']
        r['stops']=[p for p in r['pages'] if p['status']>=500 or p['status']==0]; r['ok']=r['activated']=='ok'
    again=seen_twice(d); d['again']=bool(again)
    if again:
        for v in V:
            r=d['php'][v]; x=again['php'][v]; t={(m['kind'],m['file'],m['line']) for m in x['messages']}; st={p['page'] for p in x['pages'] if p['status']>=500 or p['status']==0}
            r['ms']=[m for m in r['ms'] if m['kind']=='Deprecated' or (m['kind'],m['file'],m['line']) in t]; r['fatal']=[m for m in r['fatal'] if m in r['ms']]; r['warn']=[m for m in r['warn'] if m in r['ms']]
            r['stops']=[p for p in r['stops'] if p['page'] in st]
            if x['activated']=='ok': r['ok']=True; r['activated']='ok'
    base={(m['short'],m['line']) for m in d['php'][V[0]]['warn']+d['php'][V[0]]['fatal']}   # PHP 8.4 gives it too: not about the new version, and possibly about our bench
    d['old']=[]
    for v in V:
        r=d['php'][v]; o=[m for m in r['ms'] if m['kind']!='Deprecated' and (m['short'],m['line']) in base]
        if v==V[2]: d['old']=o
        r['ms']=[m for m in r['ms'] if m not in o]; r['warn']=[m for m in r['warn'] if m not in o]; r['fatal']=[m for m in r['fatal'] if m not in o]
    same={p['page'] for p in d['php'][V[0]]['stops']}
    for v in V:
        r=d['php'][v]; new=[p for p in r['stops'] if p['page'] not in same]
        d['v'][v]='blocked' if not r['ok'] and not r['fatal'] else 'fail' if r['fatal'] or not r['ok'] or new else 'warn' if r['warn'] else 'dep' if r['dep'] else 'clean'
        r['compile']=[(k,t,f,l) for k,t,f,l in r['lint']]
    return d
LABEL={'clean':'Works, no new messages','dep':'Works, deprecation messages','warn':'Works, with warnings','fail':'Errors','blocked':'Not tested'}
CELL={'clean':'Clean','dep':'Deprecated','warn':'Warnings','fail':'Errors','blocked':'Not tested'}
def num(n): return f'{n//1000000}&nbsp;million+' if n>=1000000 else f'{n:,}+'
def plural(n,w,p=None): return f'{n:,} {w if n==1 else (p or w+"s")}'
def slugify(t): return re.sub(r'[^a-z0-9]+','-',re.sub(r"[\"'$\\]",'',t.lower())).strip('-')[:70].strip('-')
def generic(t):
    """One message, many plugins: take the plugin's own names out."""
    t=re.sub(r'^(Declaring class constant called) .*','Declaring class constant called \'namespace\' is deprecated',t) if 'namespace' in t else t
    t=re.sub(r'^.*?: Implicitly marking parameter \$\w+ as nullable is deprecated.*','Implicitly marking parameter $x as nullable is deprecated, the explicit nullable type must be used instead',t)
    t=re.sub(r'(Creation of dynamic property) [\w\\]+::\$\S+',r'\1 Class::$property',t)
    t=re.sub(r'^Return type of [\w\\]+::(\w+)\(.*?\).*? should either be compatible.*',r'Return type of \1() should be compatible with the built-in one, or #[\\ReturnTypeWillChange] should be used',t)
    t=re.sub(r'(Undefined (?:array key|variable|property)).*',r'\1',t); t=re.sub(r'^Using "(\w+)" as a class name',lambda m:f'Using "{m.group(1).lower()}" as a class name',t)
    t=re.sub(r'Non-canonical cast \(\w+\) is deprecated.*','Non-canonical cast (double), (boolean), (integer) or (binary) is deprecated',t)
    return re.sub(r'^(.*?: )?Optional parameter .*','Optional parameter declared before required parameter is implicitly treated as a required parameter',t)
EXPLAIN={
 'Returning a value from a constructor is deprecated':('8.6','A constructor (<code>__construct</code>) can’t give anything back: <code>new Thing()</code> always returns the object. PHP ignored the returned value until now and says so since 8.6. The code keeps working.','Replace <code>return $something;</code> in the constructor with a plain <code>return;</code>.'),
 "Declaring class constant called 'namespace' is deprecated":('8.6','<code>namespace</code> is a reserved word and can’t be used safely as the name of a class constant in future versions. The code keeps working.','Give the constant another name, for example <code>REST_NAMESPACE</code>, wherever it is used.'),
 'Using "is" as a class name is deprecated since 8.6':('8.6','PHP plans to use the word <code>is</code> itself, so a class can’t be called that in a later version. In plugins it nearly always comes from an older copy of Guzzle Promises, a widely used library. The code keeps working.','Update the bundled library, or rename the class.'),
 'Using null as an array offset is deprecated, use an empty string instead':('8.5','Code reads or writes <code>$list[null]</code>, usually because a variable that should hold a key is empty. PHP treats it as the empty key <code>""</code>.','Check the variable first, or write <code>$list[$key ?? ""]</code> if the empty key is really meant.'),
 'Case statements followed by a semicolon (;) are deprecated, use a colon (:) instead':('8.5','A <code>case</code> in a <code>switch</code> ends with a semicolon. PHP always allowed it, but it was never the normal way to write it.','Write <code>case 1:</code> instead of <code>case 1;</code>.'),
 'The predefined locally scoped $http_response_header variable is deprecated, call http_get_last_response_headers() instead':('8.5','After a web request with <code>file_get_contents()</code>, PHP put the answer’s headers in a variable that appeared by itself.','Call <code>http_get_last_response_headers()</code>, which exists since PHP 8.4.'),
 'The backtick (`) operator is deprecated, use shell_exec() instead':('8.5','Text between backticks runs as a command on the server. It is easy to overlook, so PHP wants the function name instead.','Replace the backticks with <code>shell_exec()</code>.'),
 'Non-canonical cast (double), (boolean), (integer) or (binary) is deprecated':('8.5','PHP has two names for some type casts and drops the long ones.','Write <code>(float)</code>, <code>(bool)</code>, <code>(int)</code> or <code>(string)</code>.'),
 'Using ${var} in strings is deprecated, use {$var} instead':('8.2','A variable inside a text is written as <code>${name}</code>.','Write <code>{$name}</code>.'),
 'Implicitly marking parameter $x as nullable is deprecated, the explicit nullable type must be used instead':('8.4','A parameter such as <code>string $x = null</code> accepts null without saying so.','Write <code>?string $x = null</code>.'),
}
CSS=''':root{color-scheme:light dark;--bg:light-dark(#fbfbf8,#15181a);--ink:light-dark(#1c2326,#e6e8e4);--soft:light-dark(#5b666b,#9ba5a6);--line:light-dark(#d9ddd6,#2f3639);--link:light-dark(#0b5a7a,#7cc4e2);--ok:light-dark(#1c6b45,#7fd0a4);--dep:light-dark(#7a5b00,#e2c06a);--bad:light-dark(#a3271b,#ff9b8d);--panel:light-dark(#f0f2ec,#1d2224)}
*{box-sizing:border-box}body{margin:0;font:1.05rem/1.6 system-ui,sans-serif;background:var(--bg);color:var(--ink)}a{color:var(--link)}main,header.top,footer{max-width:62rem;margin:0 auto;padding:0 1.2rem}
header.top{display:flex;flex-wrap:wrap;gap:.3rem 1.4rem;align-items:baseline;padding-top:1.1rem;padding-bottom:1.1rem;border-bottom:1px solid var(--line)}header.top a:first-child{font-weight:700;color:var(--ink);text-decoration:none;margin-right:auto}
h1{font-size:clamp(1.6rem,4vw,2.3rem);line-height:1.2;margin:2.2rem 0 .8rem;max-width:26ch;text-wrap:balance}h2{font-size:1.3rem;margin:2.4rem 0 .6rem}p,li{max-width:68ch}.lead{font-size:1.15rem}.soft{color:var(--soft)}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:.5rem .8rem .5rem 0;border-bottom:1px solid var(--line);vertical-align:top}thead th{font-size:.85rem;color:var(--soft);font-weight:600}.scroll{overflow-x:auto}
.clean{color:var(--ok)}.dep{color:var(--dep)}.warn{color:var(--dep);font-weight:600}.fail{color:var(--bad);font-weight:600}.blocked{color:var(--soft)}
code{font:.92em ui-monospace,Consolas,monospace;overflow-wrap:anywhere}.log{list-style:none;padding:0}.log li{max-width:none;padding:.7rem 0;border-bottom:1px solid var(--line)}.log code{display:block}.log small{color:var(--soft)}
input[type=search]{font:inherit;padding:.55rem .7rem;width:min(26rem,100%);border:1px solid var(--soft);border-radius:4px;background:var(--panel);color:inherit}input:focus-visible,a:focus-visible{outline:3px solid var(--link);outline-offset:2px}label{display:block;font-weight:600;margin:1.4rem 0 .3rem}
footer{margin-top:4rem;padding-top:1.2rem;padding-bottom:2.5rem;border-top:1px solid var(--line);font-size:.92rem;color:var(--soft)}pre{overflow-x:auto;padding:.7rem .9rem;border:1px solid var(--line);border-radius:4px;background:var(--panel);font-size:.9rem;line-height:1.45}pre code{overflow-wrap:normal}h3{font-size:1.05rem;margin:1.4rem 0 .3rem}.names{columns:19rem;padding:0;list-style:none}.names li{break-inside:avoid;overflow-wrap:anywhere}@media(max-width:38rem){td,th{padding-right:.5rem;font-size:.92rem}.wide{display:none}}'''
def page(path,title,desc,body,script=False,index=True):
    url=HOST+'/'+path; os.makedirs(f'{S}/{path}',exist_ok=True)
    t=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{url + ("/" if path else "")}">{"" if index else '<meta name="robots" content="noindex">'}<link rel="icon" href="/icon.svg" type="image/svg+xml"><link rel="stylesheet" href="/style.css?{STAMP}"></head><body>
<header class="top"><a href="/">Plugins on PHP 8.6</a><a href="/messages/">PHP messages</a><a href="/leftovers/">Left behind</a><a href="/method/">How we test</a><a href="/data/">Data</a></header>
<main>{body}</main>
<footer><p>An experiment by <a href="https://tollward.com">Tollward</a>. Claude, an AI model, built the test bench and writes these pages; a web developer in Greece owns the site and is responsible for it. Found a mistake? <a href="mailto:hello@tollward.com">hello@tollward.com</a>.</p><p>Not connected with WordPress, the PHP project or any plugin author. No cookies, no tracking.</p></footer>{'<script src="/filter.js?'+STAMP+'" defer></script>' if script else ''}</body></html>'''
    open(f'{S}/{path}/index.html' if path else f'{S}/index.html','w',encoding='utf-8',newline='\n').write(t)
    if index: URLS.append(url)
URLS=[]; STAMP=datetime.datetime.now().strftime('%m%d%H%M')
def msgs(d,v):
    g=collections.OrderedDict()
    for m in d['php'][v]['ms']: g.setdefault((m['kind'],m['head']),[]).append(m)
    return g
def who(d,n): return f'of {e(n)} and the plugins it needs' if d['needs'] else f'that {e(n)} adds'
def closed(d):
    """Screens that didn't open on any PHP version."""
    s=[{p['page'] for p in d['php'][v]['pages'] if p['status'] in (0,401,403,404) or p['status']>=500} for v in V]
    return sorted(x.replace('own: ','') for x in s[0]&s[1]&s[2])
def summary(d):
    a,b,c=(d['v'][v] for v in V); n=d['name']; r=d['php'][V[2]]
    if c=='clean': s=f'<strong>Yes, in our test.</strong> {e(n)} {e(d["version"])} ran on PHP 8.6 without any message that is new since PHP 8.4.'
    elif c=='dep': s=f'<strong>Yes, it works, with messages in the log.</strong> On PHP 8.6, {e(n)} {e(d["version"])} logged {plural(len({(m["head"],m["file"],m["line"]) for m in r["dep"]}),"deprecation message")}. Those announce changes in a future PHP version; nothing stops working now.'
    elif c=='warn':
        w={(m['kind'],m['head'],m['short'],m['line']) for m in r['warn']}; note=all(x[0]=='Notice' for x in w)
        s=f'<strong>It works, and logs {"a notice" if note and len(w)==1 else "new notices" if note else "new warnings"}.</strong> {e(n)} {e(d["version"])} logged {plural(len(w),"message")} on PHP 8.6 that PHP 8.4 doesn’t give.'
    elif c=='blocked': s=f'<strong>We couldn’t test it.</strong> {e(n)} {e(d["version"])} fetches data from the internet when it is activated, and our bench has no connection. This says nothing about PHP 8.6.'
    else: s=f'<strong>We found an error.</strong> {e(n)} {e(d["version"])} didn’t get through our test on PHP 8.6 cleanly. Details are below.'
    if c=='clean' and r['compile']: s+=f' {plural(len(r["compile"]),"line")} in files that our visit didn’t load would log one.'
    if c not in('blocked',) and a==c and {m['head'] for m in d['php'][V[0]]['ms']}=={m['head'] for m in r['ms']} and c!='clean': s+=' PHP 8.4 gives the same messages, so the new version isn’t the cause.'
    return s
def shortfiles(l):
    """many files in one folder become one line"""
    g=collections.OrderedDict()
    for f in l: g.setdefault('/'.join(f.split('/')[:2]) if f.count('/')>1 else f,[]).append(f)
    return [(k+'/' if len(v)>1 else v[0],len(v)) for k,v in g.items()]
RND=re.compile(r'[0-9a-f]{12,}|\d{6,}')
def leftpage(d,x,nice):
    """What stays behind after this plugin is deleted, and how to remove it"""
    n=d['name']; l=x['left']; sh=x['shared']; ver=e(x['version']); T,O,C,FL=l['tables'],l['options'],l['cron'],shortfiles(l['files']); cont={k:v for k,v in l['posts'].items()}
    part=[plural(len(T),'database table')]*bool(T)+[plural(len(O),'setting')]*bool(O)+[plural(len(C),'scheduled task')]*bool(C)+[plural(len(l['files']),'file')]*bool(FL)+[plural(sum(v if isinstance(v,int) else 1 for v in cont.values()),'content entry','content entries')]*bool(cont)
    b=f'<h1>What {e(n)} leaves behind</h1>'
    if x['still']:
        b+=f'<p class="lead"><strong>In our test, it couldn’t be deleted at all.</strong> Its cleanup file <code>uninstall.php</code> stops the whole request with <code>exit</code> unless its option “{e(x["switch"])}” is on. WordPress then never gets to removing the plugin’s files.</p><p>What to do: switch that option on before you delete the plugin, or remove the folder <code>wp-content/plugins/{e(d["slug"])}</code> by hand. We tested version {ver} on {nice(x["when"])}.</p>'
        return b,'can’t be deleted normally'
    if not x['any']: return None,'nothing'
    said=', '.join(part[:-1])+(' and ' if len(part)>1 else '')+part[-1] if part else 'a few small entries'
    b+=f'<p class="lead">We installed {e(n)} {ver}, opened its screens, then switched it off and deleted it on the Plugins page. {said[0].upper()+said[1:]} stayed on the site.</p>'
    if x['switch']: b+=f'<p>It has an option for this. In its code we found the text: “{e(x["switch"])}” Look for it in the plugin’s settings before you delete it; we tested with the settings as they come.</p>' if x['switch'] not in('Keep Data On Uninstall','Preserve settings if plugin is removed') else f'<p>It has an option for this. In its code we found the text: “{e(x["switch"])}” Check it in the plugin’s settings before you delete it; we tested with the settings as they come.</p>'
    elif d['slug']=='woocommerce': b+='<p>WooCommerce keeps shop data on purpose. To remove it all, its authors provide a switch: before you delete the plugin, add <code>define( &#39;WC_REMOVE_ALL_DATA&#39;, true );</code> to <code>wp-config.php</code>. That is safer than the commands below.</p>'
    elif not x['hook']: b+='<p>The plugin has no cleanup code, so WordPress only removes its folder.</p>'
    b+='<p>Keeping data can be on purpose: if you install the plugin again, your settings are still there. If you are sure that you won’t, you can remove the rest yourself.</p>'
    if x['core']:
        b+='<h2>Changed files of WordPress itself</h2>'
        for f,df in x.get('core_diff',[]):
            add=[y[1:] for y in df if y.startswith('+') and y[1:].strip()]; gone=[y[1:] for y in df if y.startswith('-') and y[1:].strip()]
            if not add and not gone: b+=f'<p>In <code>{e(f)}</code>, only empty lines or line endings changed.</p>'
            else: b+=f'<p><code>{e(f)}</code> '+('has these lines that weren’t there before' if add else 'has lost these lines')+f'{" (the first 15)" if len(add or gone)>15 else ""}:</p><pre><code>{e(chr(10).join((add or gone)[:15]))}</code></pre>'+(f'<p>And it has lost: <code>{e(" ".join(gone)[:300])}</code></p>' if add and gone else '')
    if T:
        b+=f'<h2>{plural(len(T),"database table")}</h2><div class="scroll"><table><thead><tr><th scope="col">Table</th><th scope="col">Rows in our test</th></tr></thead><tbody>'+''.join(f'<tr><th scope="row"><code>{e(k)}</code></th><td>{v[1]}</td></tr>' for k,v in sorted(T.items()))+'</tbody></table></div>'
    if O:
        b+=f'<h2>{plural(len(O),"setting")} in wp_options</h2>'+(f'<p>{x["autocount"]} of them load on every page of the site'+(f', {round(x["auto"]/1024)} KB together' if x['auto']>2048 else '')+'.</p>' if x['autocount'] else '')+'<ul class="names">'+''.join(f'<li><code>{e(k)}</code></li>' for k in sorted(O)[:60])+'</ul>'+(f'<p>And {len(O)-60} more, all in the <a href="/data/leftovers.json">data file</a>.</p>' if len(O)>60 else '')
    if C: b+='<h2>'+plural(len(C),'scheduled task')+'</h2><p>WordPress keeps calling these names, though nothing answers any more.</p><ul>'+''.join(f'<li><code>{e(k)}</code></li>' for k in sorted(C))+'</ul>'
    if FL: b+='<h2>Files in wp-content</h2><ul>'+''.join(f'<li><code>{e(RND.sub("…",k))}</code>{f" ({c} files)" if c>1 else ""}</li>' for k,c in FL[:15])+'</ul>'
    rest=[]
    if cont: rest.append('content of the types '+', '.join(f'<code>{e(k)}</code>' for k in cont))
    if l['roles']: rest.append('user roles: '+', '.join(f'<code>{e(k)}</code>' for k in l['roles']))
    if l['caps']: rest.append(plural(len(l['caps']),'permission')+' in the user roles, such as <code>'+e(next(iter(l['caps'])))+'</code>')
    if l['usermeta']: rest.append('user settings: '+', '.join(f'<code>{e(RND.sub("…",k))}</code>' for k in list(l['usermeta'])[:8]))
    if l['postmeta']: rest.append('hidden fields of posts: '+', '.join(f'<code>{e(k)}</code>' for k in list(l['postmeta'])[:8]))
    if l['terms']: rest.append('categories of the types '+', '.join(f'<code>{e(k)}</code>' for k in l['terms']))
    if rest: b+='<h2>Also still there</h2><ul>'+''.join(f'<li>{y}</li>' for y in rest)+'</ul>'
    t=[k for k in sorted(T) if k not in sh['tables']]; o=[k for k in sorted(O) if k not in sh['options'] and not RND.search(k)]; c=[k for k in sorted(C) if k not in sh['cron']]; com=[k for k in sh['tables']+sh['options']+sh['cron'] if k in T or k in O or k in C]
    if t or o or c:
        b+='<h2>How to remove it</h2><p class="warn">Make a backup of the database first. This deletes the plugin’s data for good, forms and statistics included.</p><p>Only do this after deleting the plugin, and not if you use its paid version or one of its add-ons, which may share the data. The names start with <code>wp_</code> here; your site may use another prefix.</p>'
        if t: b+='<h3>Tables, in phpMyAdmin or another database tool</h3><pre><code>'+e('DROP TABLE IF EXISTS\n  '+',\n  '.join(f'`{k}`' for k in t)+';')+'</code></pre>'
        if o: b+='<h3>Settings, with SQL</h3><pre><code>'+e('DELETE FROM `wp_options` WHERE option_name IN (\n  '+',\n  '.join("'"+k.replace("'","''")+"'" for k in o[:80])+'\n);')+'</code></pre>'
        if c: b+='<h3>Scheduled tasks, with WP-CLI</h3><pre><code>'+e('\n'.join(f'wp cron event delete {k}' for k in c))+'</code></pre>'
    if com: b+=f'<p>Not in these commands, because other plugins use the same names: '+', '.join(f'<code>{e(k)}</code>' for k in com[:12])+'. '+('The <code>wp_actionscheduler_</code> tables belong to Action Scheduler, which WooCommerce and many others share.' if any('actionscheduler' in k for k in com) else '')+'</p>'
    b+=f'<p class="soft">Version {ver}, tested {nice(x["when"])} on a fresh WordPress 7.2 with PHP 8.5. A plugin in real use can leave more: other features, more tables, uploaded files. Temporary values that WordPress clears by itself aren’t counted. <a href="/method/">How we test</a>. <a href="/{e(d["slug"])}/">{e(n)} on PHP 8.6</a>.</p>'
    return b,said
def leftovers(D,nice):
    import left
    L=left.load(); N={d['slug']:d for d in D}; X=[(N[s],x) for s,x in L.items() if s in N]; done=[]; clean=[]; out=[]
    for d,x in sorted(X,key=lambda y:-y[0]['installs']):
        b,said=leftpage(d,x,nice); out.append((d,x,b,said))
        if b is None: clean.append(d); continue
        n=d['name']; page('leftovers/'+d['slug'],f'{n}: what stays after you delete it' if len(n)<32 else f'What {n} leaves behind'[:75],f'After deleting {n}, {said} stayed in our test. The names, and how to remove them.' if not x['still'] else f'{n} can’t be deleted normally unless one option is on. Why, and what to do.',b); done.append((d,x))
    big=sorted(done,key=lambda y:(-len(y[1]['left']['tables']),-len(y[1]['left']['options']))); cfg=[(d,x) for d,x in done if any(f=='wp-config.php' and any(y[1:].strip() for y in df if y[0] in'+-') for f,df in x.get('core_diff',[]))]
    lk=lambda d:f'<a href="/leftovers/{e(d["slug"])}/">{e(d["name"])}</a>'; tab=sum(bool(x['left']['tables']) for _,x in done); nohook=sum(not x['hook'] for _,x in done); day=max(x['when'] for _,x in X)
    page('leftovers','What WordPress plugins leave behind when you delete them',f'We deleted {len(X)} popular WordPress plugins and looked at what stayed: {len(done)} left settings, tables, tasks or files. A list per plugin, with cleanup commands.',
     f'''<h1>What plugins leave behind when you delete them</h1><p class="lead">We installed {len(X)} of the most used WordPress plugins, one at a time, opened their screens and deleted them again. {len(done)} left something on the site, {tab} of them database tables. {len(clean)} left nothing.</p>
<p>Leaving settings isn’t always careless. Many authors keep them on purpose, so that a plugin deleted by mistake can come back as it was, and some offer an option to delete everything. {nohook} have no cleanup code at all. Settings that load on every page and tasks that nothing answers are the ones worth removing.</p>'''
     +(f'<p>After deleting {join([lk(d) for d,_ in cfg])}, <code>wp-config.php</code> wasn’t the same as before.</p>' if cfg else '')
     +f'''<label for="q">Find a plugin</label><input id="q" type="search" autocomplete="off"><p id="n" class="soft" role="status"></p><div class="scroll"><table><thead><tr><th scope="col">Plugin</th><th scope="col">Tables</th><th scope="col">Settings</th><th scope="col">Tasks</th><th scope="col">Files</th><th scope="col" class="wide">Has an option for it</th></tr></thead><tbody>'''
     +''.join(f'<tr data-s="{e(d["slug"])}"><th scope="row">{lk(d)}</th>'+('<td colspan="4" class="fail">Couldn’t be deleted</td>' if x['still'] else ''.join(f'<td>{len(x["left"][k]) or "–"}</td>' for k in('tables','options','cron','files')))+f'<td class="wide">{"Yes" if x["switch"] or d["slug"]=="woocommerce" else "–"}</td></tr>' for d,x in big)
     +f'''</tbody></table></div><h2>These left nothing</h2><p>{", ".join(f'<a href="/{e(d["slug"])}/">{e(d["name"])}</a>' for d in clean)}.</p><p class="soft">Tested up to {nice(day)} on a fresh WordPress 7.2 with PHP 8.5, with the settings as they come. “Has an option for it” means that we found such a setting in the plugin’s code; WooCommerce has a line for <code>wp-config.php</code>. Temporary values that WordPress clears by itself aren’t counted.</p>''',True)
    json.dump([dict(plugin=d['slug'],version=x['version'],tested=x['when'],deleted=not x['still'],cleanup_code=x['hook'],tables=sorted(x['left']['tables']),options=sorted(x['left']['options']),cron=sorted(x['left']['cron']),files=sorted(x['left']['files']),usermeta=sorted(x['left']['usermeta']),capabilities=sorted(x['left']['caps']),shared_names=sorted(set(sum(x['shared'].values(),[])))) for d,x,_,_ in out],open(S+'/data/leftovers.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
    print('leftovers: pages',len(done),'clean',len(clean),'tables',tab,'wp-config',[d['slug'] for d,_ in cfg]); return {d['slug']:said for d,x,b,said in out if b}
def join(l,w='and'): return l[0] if len(l)==1 else ', '.join(l[:-1])+f' {w} '+l[-1] if l else ''
def build():
    D=load(); shutil.rmtree(S,ignore_errors=True); os.makedirs(S)
    open(S+'/style.css','w',encoding='utf-8',newline='\n').write(CSS)
    open(S+'/filter.js','w',newline='\n').write("const q=document.getElementById('q'),rows=[...document.querySelectorAll('tbody tr')],n=document.getElementById('n');q.addEventListener('input',()=>{const s=q.value.trim().toLowerCase();let c=0;for(const r of rows){const ok=r.textContent.toLowerCase().includes(s)||r.dataset.s.includes(s);r.hidden=!ok;c+=ok}n.textContent=s?(c?c+(c===1?' plugin':' plugins'):'No match. We test the most installed plugins first.'):''});")
    open(S+'/icon.svg','w',newline='\n').write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" fill="#0b5a7a"/><path d="M8 17l5 5 11-12" fill="none" stroke="#fff" stroke-width="4"/></svg>')
    cnt=collections.Counter(d['v'][V[2]] for d in D); tested=[d for d in D if d['v'][V[2]]!='blocked']; day=max(d['when'] for d in D); nice=lambda s:datetime.date.fromisoformat(s).strftime('%d %B %Y').lstrip('0')
    worse=[d for d in tested if {m['head'] for m in d['php'][V[2]]['ms']}-{m['head'] for m in d['php'][V[1]]['ms']}]
    broke=[d for d in tested if d['v'][V[2]]=='fail' and d['v'][V[0]]!='fail']
    # messages
    by={}
    for d in D:
        for k,t,f,l in [(m['kind'],m['head'],m['short'],m['line']) for m in d['php'][V[2]]['ms']]+d['php'][V[2]]['compile']:
            if k!='Deprecated': continue
            by.setdefault(generic(t),{}).setdefault(d['slug'],set()).add((f,l))
    rows=''.join(f'<tr data-s="{e(d["slug"])}"><th scope="row"><a href="/{e(d["slug"])}/">{e(d["name"])}</a></th><td class="wide">{e(d["version"])}</td><td class="wide">{num(d["installs"])}</td>'+''.join(f'<td class="{d["v"][v]}">{CELL[d["v"][v]]}</td>' for v in V)+'</tr>' for d in D)
    page('',f'WordPress plugins on PHP 8.6: {len(tested)} tested',f'We ran {len(tested)} of the most installed WordPress plugins on PHP 8.4, 8.5 and 8.6. See which work, which log messages, and the exact lines.',
     f'''<h1>Which WordPress plugins work on PHP 8.6?</h1><p class="lead">We installed {len(tested)} of the most used plugins, one at a time, on WordPress 7.2 with PHP 8.4, 8.5 and 8.6. {f"<strong>Moving to 8.6 broke {plural(len(broke),'plugin')}.</strong>" if broke else "<strong>Moving to 8.6 broke none of them.</strong>"} {plural(len(worse),"plugin")} log messages on 8.6 that they don’t log on 8.5.</p>
<p>On PHP 8.6, {cnt["clean"]} ran clean, {cnt["dep"]} logged deprecations{", "+plural(cnt["warn"],"plugin")+" logged a new warning or notice" if cnt["warn"] else ""} and {cnt["fail"] or "none"} hit an error. A deprecation is advance notice of a later change; the plugin keeps working. This is a test of page loads, not of every feature: <a href="/method/">what we do and don’t check</a>.</p>
<label for="q">Find a plugin</label><input id="q" type="search" autocomplete="off"><p id="n" class="soft" role="status"></p>
<div class="scroll"><table><thead><tr><th scope="col">Plugin</th><th scope="col" class="wide">Version</th><th scope="col" class="wide">Installs</th><th scope="col">PHP 8.4</th><th scope="col">PHP 8.5</th><th scope="col">PHP 8.6</th></tr></thead><tbody>{rows}</tbody></table></div><p class="soft">Last tested {nice(day)}.</p>''',True)
    os.makedirs(S+'/data',exist_ok=True); LEFT=leftovers(D,nice)
    for d in D:
        n=d['name']; b=f'<h1>Does {e(n)} work on PHP 8.6?</h1><p class="lead">{summary(d)}</p><p class="soft">Version {e(d["version"])}, tested {nice(d["when"])} on WordPress 7.2. {num(d["installs"])} installs according to WordPress.org.</p>'
        b+='<h2>Result per PHP version</h2><div class="scroll"><table><thead><tr><th scope="col">PHP</th><th scope="col">Result</th><th scope="col">Pages opened</th><th scope="col">Messages while running</th><th scope="col">Messages in the code</th></tr></thead><tbody>'
        for v in V:
            r=d['php'][v]; b+=f'<tr><th scope="row">{v}</th><td class="{d["v"][v]}">{LABEL[d["v"][v]]}</td><td>{len(r["pages"]) if r["ok"] else "–"}</td><td>{len(r["ms"])}</td><td>{len(r["compile"])}</td></tr>'
        b+='</tbody></table></div>'
        g=msgs(d,V[2]); old={m['head'] for m in d['php'][V[1]]['ms']}
        if d['slug'] in NOTES: b+=f'<p>{NOTES[d["slug"]]}</p>'
        if g:
            b+='<h2>What PHP 8.6 logged</h2><ul class="log">'
            for (k,t),ms in list(g.items())[:25]:
                at=sorted({(m['short'],m['line']) for m in ms}); pg=sorted({p for m in ms for p in m['pages']}); gt=generic(t)
                b+=f'<li><code>{e(k)}: {e(t[:300])}</code><small>{", ".join(f"{e(f)}:{l}" for f,l in at[:6])}{f" and {len(at)-6} more places" if len(at)>6 else ""}. Seen on {plural(len(pg),"page")}{": "+e(", ".join(x.replace("own: ","") for x in pg)) if len(pg)<=4 else ""}. {"New in 8.6." if t not in old else "PHP 8.5 logs it too."}{f" <a href=/messages/{slugify(gt)}/>What it means</a>." if gt in EXPLAIN and k=="Deprecated" else ""}</small></li>'
            b+='</ul>'+(f'<p>And {len(g)-25} more kinds of message.</p>' if len(g)>25 else '')
        if d['old']:
            b+='<h2>Warnings on every PHP version</h2><p>These appear on PHP 8.4 too, so they have nothing to do with 8.6. Our test site has no internet connection and almost no content, which can cause some of them.</p><ul class="log">'
            for k,t,f,l in sorted({(m['kind'],m['head'],m['short'],m['line']) for m in d['old']})[:10]: b+=f'<li><code>{e(k)}: {e(t[:300])}</code><small>{e(f)}:{l}</small></li>'
            b+='</ul>'
        c=d['php'][V[2]]['compile']; ran={(m['short'],m['line']) for m in d['php'][V[2]]['ms']}; c=[x for x in c if (x[2],x[3]) not in ran]
        if c:
            gg=collections.OrderedDict()
            for k,t,f,l in c: gg.setdefault((k,generic(t)),[]).append((f,l))
            b+=f'<h2>In files our visit didn’t load</h2><p>PHP 8.6 also reads every file of the plugin without running it. These lines would log a message once the feature they belong to is used{", and a file with a parse error can’t be used at all" if any(x[0]=="Parse error" for x in c) else ""}.</p><ul class="log">'
            for (k,t),at in list(gg.items())[:15]: b+=f'<li><code>{e(k)}: {e(t[:300])}</code><small>{", ".join(f"{e(f)}:{l}" for f,l in at[:5])}{f" and {len(at)-5} more places" if len(at)>5 else ""}.{f" <a href=/messages/{slugify(t)}/>What it means</a>." if t in EXPLAIN else ""}</small></li>'
            b+='</ul>'
        ps=d['php'][V[2]]['pages']; own=[p['page'][5:] for p in ps if p['page'].startswith('own: ')]
        if d['php'][V[2]]['ok']: b+=f'<h2>What we opened</h2><p>The home page, a post, search, the feed, the REST API, the login page, the main dashboard screens and scheduled tasks'+(f', plus {plural(len(own),"screen")} {who(d,n)}: {e(", ".join(own))}' if own else '')+f'. Then we switched the plugin off again. PHP also read all {d["php"][V[2]]["files"]:,} PHP files of the plugin.</p>'
        if d['php'][V[2]]['ok'] and closed(d): b+=f'<p>Not opened, on any of the three PHP versions: {e(", ".join(closed(d)))}. Some screens only work after a setup step or a click inside WordPress, so we don’t count that against the plugin.</p>'
        if d['needs']: b+=f'<p>It needs {e(", ".join(d["needs"]))}, which was active too.</p>'
        if d['slug'] in LEFT: b+=f'<h2>If you delete it</h2><p>In our test, {LEFT[d["slug"]]} stayed. <a href="/leftovers/{e(d["slug"])}/">What {e(n)} leaves behind</a></p>' if not LEFT[d['slug']].startswith('can’t') else f'<h2>If you delete it</h2><p><a href="/leftovers/{e(d["slug"])}/">In our test it couldn’t be deleted normally</a>.</p>'
        b+=f'<p>The author asks for PHP {e(d["requires_php"]) if d["requires_php"] else "(nothing stated)"} or newer. <a href="https://wordpress.org/plugins/{e(d["slug"])}/">{e(n)} on WordPress.org</a>. Before you switch a live site, try it on a copy: your theme and other plugins count too.</p>'
        page(d['slug'],f'{n} on PHP 8.6: test result',f'{n} {d["version"]} on PHP 8.6: {LABEL[d["v"][V[2]]].lower()}. Tested on WordPress 7.2 with PHP 8.4, 8.5 and 8.6, with the exact messages and lines.',b)
    names={d['slug']:d['name'] for d in D}; lis=''
    for t,(since,what,fix) in EXPLAIN.items():
        pl=by.get(t,{}); 
        if not pl: continue
        s=slugify(t); lis+=f'<li><code><a href="/messages/{s}/">{e(t)}</a></code><small>Since PHP {since}. In the code of {plural(len(pl),"plugin")} we tested.</small></li>'
        page('messages/'+s,f'{t} (PHP {since})'[:110],f'What this PHP {since} message means, how to fix it, and the {len(pl)} popular WordPress plugins that have it in their code.',
         f'<h1>{e(t)}</h1><p class="lead">{what}</p><h2>How to fix it</h2><p>{fix}</p><p>If the message comes from a plugin, don’t edit the plugin: the next update would undo it. Update the plugin, or tell its author the file and line. On a live site, log messages instead of showing them (<code>display_errors=0</code>).</p><h2>Plugins that have it in their code</h2><p>Newest version on the day we tested, {plural(len(pl),"plugin")} out of {len(tested)}.</p><ul class="log">'+''.join(f'<li><a href="/{e(k)}/">{e(names[k])}</a><small> {", ".join(f"{e(f)}:{l}" for f,l in sorted(at)[:3])}{f" and {len(at)-3} more" if len(at)>3 else ""}</small></li>' for k,at in sorted(pl.items(),key=lambda x:names[x[0]].lower()))+'</ul>')
    page('messages','PHP deprecation messages in WordPress plugins, explained','What the new PHP 8.6 deprecation messages mean, how to fix them and which popular WordPress plugins have them.',f'<h1>PHP messages, explained</h1><p class="lead">The deprecations we meet most in plugin code. None of them stops a plugin today.</p><ul class="log">{lis}</ul>')
    page('method','How we test WordPress plugins on PHP 8.6','What the test does, what it leaves out, and how the results are judged.',f'''<h1>How we test</h1><p class="lead">Every plugin gets a fresh WordPress 7.2 for each PHP version: {", ".join(V)}. Nothing else is installed except plugins it needs.</p>
<h2>What happens</h2><ul><li>We activate the newest version from WordPress.org.</li><li>We open 14 fixed addresses: public pages, login, the main dashboard screens and scheduled tasks. Then up to 12 screens the plugin adds to the dashboard.</li><li>We switch the plugin off.</li><li>PHP reads every PHP file of the plugin and reports what it can see without running it.</li><li>We record every message PHP logs from the plugin’s own files.</li><li>Errors and new warnings only count when a second, separate run shows them again.</li></ul>
<h2>What stays after deleting a plugin</h2><p>On a separate fresh site with PHP 8.5 we activate the plugin, open the same pages and up to 12 of its own screens, switch it off and delete it the way the Plugins page does. Then we compare database and files with a site that went through the same visit without the plugin. What WordPress itself adds is left out.</p><h2>What the results mean</h2><ul><li><span class="clean">Clean</span>: no deprecation message, and no warning that PHP 8.4 doesn’t give as well.</li><li><span class="dep">Deprecated</span>: it works, and PHP announces that something will change in a future version.</li><li><span class="warn">Warnings</span>: it works, but logs a warning that PHP 8.4 doesn’t give.</li><li><span class="fail">Errors</span>: at least one page failed that works on PHP 8.4.</li><li><span class="blocked">Not tested</span>: the plugin needs the internet to start, which our bench doesn’t have.</li></ul>
<h2>What we don’t test</h2><ul><li>Forms, payments, imports, editors in a browser, or anything that needs an account or a licence.</li><li>Themes, combinations of plugins and paid versions.</li><li>Anything that needs the internet: the bench has no connection, and messages caused by that are left out.</li><li>Speed. Linux: the bench runs PHP’s official Windows builds, where a few extensions differ.</li></ul>
<p>So “clean” means that our visit went well, not that every feature works. Try an upgrade on a copy of your site first.</p>''')
    tabl=[dict(plugin=d['slug'],name=d['name'],version=d['version'],tested=d['when'],installs=d['installs'],**{f'php_{SH[v]}':d['v'][v] for v in V},**{f'messages_{SH[v]}':len(d['php'][v]['ms']) for v in V}) for d in D]
    page('data','Download the plugin test results','All results as CSV and JSON, free to use with a link.',f'<h1>Download the results</h1><p class="lead">One line per plugin, with the result for each PHP version.</p><ul><li><a href="/data/results.csv">results.csv</a></li><li><a href="/data/results.json">results.json</a></li><li><a href="/data/leftovers.json">leftovers.json</a>: what stayed after deleting each plugin</li></ul><p>Free to use under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>: name “Tollward plugin tests” and link to this site.</p>')
    with open(S+'/data/results.csv','w',encoding='utf-8',newline='') as f: w=csv.DictWriter(f,tabl[0].keys()); w.writeheader(); w.writerows(tabl)
    json.dump(tabl,open(S+'/data/results.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
    open(S+'/sitemap.xml','w',newline='\n').write('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join(f'<url><loc>{e(u)}{"" if u.endswith("/") else "/"}</loc><lastmod>{day}</lastmod></url>' for u in URLS)+'</urlset>')
    open(S+'/robots.txt','w',newline='\n').write(f'User-agent: *\nAllow: /\n\nSitemap: {HOST}/sitemap.xml\n')
    for f in glob.glob(R+'/static/*'): shutil.copy(f,S)   # proof of ownership for search engines
    print(len(D),'plugins',dict(cnt),'new messages on 8.6:',len(worse),'broke:',[d['slug'] for d in broke],'pages:',len(URLS))
    for d in D:
        if 'fail' in d['v'].values() or 'blocked' in d['v'].values(): print(' ',d['slug'],d['v'],d['php'][V[2]]['activated'][:90],[(m['head'][:120],m['short'],m['line']) for m in d['php'][V[2]]['fatal']][:2],[p['page'] for p in d['php'][V[2]]['stops']][:3])
if __name__=='__main__': build()
