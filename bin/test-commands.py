"""Runs the clean-up SQL of every page on a fresh WordPress database: it must be valid and leave WordPress's own tables and settings alone. python bin/test-commands.py"""
import sys,os,re,glob,html
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import bench as B
db=B.start_db()
try:
    B.setup(); B.newdb('wpt_cmd'); opts=lambda:set(B.sql('select option_name from wp_options','wpt_cmd').split()); tabs=lambda:set(B.sql('show tables','wpt_cmd').split()); o0,t0=opts(),tabs(); n=0; bad=[]; crons=set()
    for f in sorted(glob.glob(B.ROOT+'/site/leftovers/*/index.html')):
        for c in re.findall(r'<pre><code>(.*?)</code></pre>',open(f,encoding='utf-8').read(),re.S):
            c=html.unescape(c)
            if c.startswith('wp cron'): crons|={l.split()[-1] for l in c.splitlines()}; continue
            if not c.startswith(('DROP','DELETE')): continue
            n+=1
            try: B.sql(c,'wpt_cmd')
            except Exception as e: bad.append((f.split('/')[-2],str(e)[:200])); continue
            o1,t1=opts(),tabs()
            if o1!=o0 or t1!=t0: bad.append((f,'WordPress lost',o0-o1,t0-t1)); B.newdb('wpt_cmd')
    core={'wp_version_check','wp_update_plugins','wp_update_themes','wp_scheduled_delete','wp_scheduled_auto_draft_delete','delete_expired_transients','wp_privacy_delete_old_export_files','wp_site_health_scheduled_check','recovery_mode_clean_expired_keys','wp_https_detection','wp_update_user_counts','wp_delete_temp_updater_backups'}
    print(n,'commands run,',len(o0),'settings and',len(t0),'tables of WordPress unharmed; problems:',bad,'| cron names of WordPress:',crons&core); B.sql('drop database wpt_cmd')
finally: db.terminate(); db.wait(20)
