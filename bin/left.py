"""What plugins leave behind after deletion: reads out/leftovers, takes out noise. Used by build.py; alone it prints an overview."""
import os,json,glob,re
from collections import Counter
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace('\\','/')
# texts found in the plugin's own code and chosen by hand: a setting that decides what happens to the data
SWITCH={'all-in-one-wp-security-and-firewall':'Enable this to remove all database tables for this site when uninstalling the plugin.','antispam-bee':'Delete Antispam Bee data when uninstalling','burst-statistics':'Deactivate and delete all data','code-snippets':'When the plugin is deleted from the Plugins menu, also delete all snippets and plugin settings.','complianz-gdpr':'Enabling this option will delete all your settings, and the Complianz tables when you deactivate and remove Complianz.','cookie-notice':'Remove all plugin data when the plugin is deactivated','duplicator':'Delete plugin settings on uninstall','easy-table-of-contents':'Delete Data on Uninstall','easy-wp-smtp':'Enabling this will REMOVE ALL Easy WP SMTP data upon plugin deletion.','formidable':'Uninstall Formidable Forms and permanently delete all data.','header-and-footer-scripts':'Delete all data on uninstall','host-webfonts-local':'Remove Settings/Files At Uninstall','insert-headers-and-footers':'Delete All Data on Uninstall','iubenda-cookie-law-solution':'Delete all plugin data upon deactivation','loginpress':'Remove Settings On Uninstall','metform':'Delete All Forms, Entries and Uploads When MetForm Is Uninstalled','ninja-forms':'Delete all data on uninstall','popup-maker':'Delete all Popup Maker data on deactivation','simple-cloudflare-turnstile':'Delete all of this plugins saved options when the plugin is deleted via plugins page.','surerank':'Delete all SureRank data on uninstall','svg-support':'Delete plugin data on uninstall','woo-cart-abandonment-recovery':'Enabling this option will delete the plugin data while deleting the Plugin.','wordfence':'Delete Wordfence tables and data on deactivation','wp-headers-and-footers':'Remove Settings on Uninstall','wp-mail-smtp':'Remove ALL WP Mail SMTP data upon plugin deletion.','wp-security-audit-log':'Do you want to delete the plugin data from the database upon uninstall?','wp-smushit':'Keep Data On Uninstall','wp-statistics':'Delete All Data on Plugin Deletion','wpconsent-cookies-banner-privacy-suite':'Remove all data when uninstalling the plugin.','wpforms-lite':'Remove ALL WPForms data upon plugin deletion.','instagram-feed':'Preserve settings if plugin is removed'}
TEMP=lambda k:k.startswith(('_transient_','_site_transient_'))
def noise(kind,k,needs):
    """WordPress makes these itself, or they belong to a plugin this one needs"""
    if kind=='options': return k in('finished_updating_comment_type','recently_activated','db_upgraded','can_compress_scripts','uninstall_plugins','recovery_keys','auto_core_update_notified','recovery_mode_email_last_sent') or k.startswith('widget_') or bool(needs) and k.startswith(('woocommerce_','wc_','elementor_'))
    if kind=='cron': return k in('wp_delete_temp_updater_backups','delete_expired_transients','wp_scheduled_delete')
    if kind=='usermeta': return bool(re.match(r'(manage.*columnshidden|metaboxhidden_|closedpostboxes_|meta-box-order_|wp_user-settings|session_tokens|community-events)',k))
    if kind=='postmeta': return k in('_wp_suggested_privacy_policy_content','_edit_lock')
    if kind=='files': return bool(needs) and (k.startswith('plugins/') or 'woocommerce' in k) or k.startswith(('upgrade/','upgrade-temp-backup/'))
    return False
def real(df):
    """changes to core files without blank lines; keys and passwords shortened"""
    o=[[f,[re.sub(r"'[A-Za-z0-9+/=]{24,}'","'…'",y) for y in l if y[1:].strip()]] for f,l in df]; return [x for x in o if x[1]]
def load():
    out={}
    for f in glob.glob(R+'/out/leftovers/*.json'):
        d=json.load(open(f,encoding='utf-8'))
        if d.get('error') or d.get('activated')!='ok' or not d.get('left'): continue
        needs=d.get('needs') or NEEDS.get(d['slug'],[]); own='plugins/'+d['slug']+'/'
        l={k:{x:v for x,v in (d['left'].get(k) or {}).items() if not noise(k,x,needs)} for k in('tables','options','cron','files','usermeta','postmeta','posts','terms','termmeta','roles','caps')}
        l['temp']={x:v for x,v in l['options'].items() if TEMP(x)}; l['options']={x:v for x,v in l['options'].items() if not TEMP(x)}
        l['files']={x:v for x,v in l['files'].items() if not x.startswith(own)}
        out[d['slug']]=dict(slug=d['slug'],version=d['version'],when=d['when'],deleted=d['deleted'],still=d.get('still_there',False),core_diff=real(d.get('core_diff') or []),core=real(d.get('core_diff') or []),left=l,hook=bool(d.get('uninstall_file') or d.get('uninstall_hook')),switch=SWITCH.get(d['slug']))
    # names that more than one plugin leaves belong to a shared library: never tell anyone to delete them blindly
    for k in('tables','options','cron','caps','files','usermeta'):
        c=Counter(x for d in out.values() for x in d['left'][k]); share={x for x,n in c.items() if n>1}
        for d in out.values(): d.setdefault('shared',{})[k]=[x for x in d['left'][k] if x in share or x.startswith(('wp_actionscheduler_','action_scheduler_','schema-ActionScheduler','fs_'))]
    for d in out.values():
        l=d['left']; d['auto']=sum(v[0] for v in l['options'].values() if str(v[1]) in('yes','on','auto','auto-on')); d['autocount']=sum(str(v[1]) in('yes','on','auto','auto-on') for v in l['options'].values()); d['rows']=sum(v[1] for v in l['tables'].values()); d['any']=any(l[k] for k in l if k!='temp') or bool(d['core'])
    return out
NEEDS={p['slug']:p.get('requires_plugins') or [] for p in json.load(open(R+'/out/plugins.json',encoding='utf-8'))}
if __name__=='__main__':
    D=load(); G=[d for d in D.values() if d['deleted']=='ok']; n=lambda k:sum(bool(d['left'][k]) for d in G)
    print(len(D),'read,',len(G),'deleted normally; leave something',sum(d['any'] for d in G),{k:n(k) for k in G[0]['left']},'core files',sum(bool(d['core']) for d in G),'no uninstall code',sum(not d['hook'] for d in G),'of which leave something',sum(not d['hook'] and d['any'] for d in G))
    print('clean with uninstall code',sum(d['hook'] and not d['any'] for d in G),'switch',sum(bool(d['switch']) for d in G),'switch and leaves',sum(bool(d['switch']) and d['any'] for d in G))
    print('autoload',sorted(((d['auto'],d['autocount'],d['slug']) for d in G),reverse=True)[:10])
    print('shared options',Counter(x for d in G for x in d['shared']['options']).most_common(40)); print('shared tables',Counter(x for d in G for x in d['shared']['tables']).most_common(8))
    print('autoload kinds',Counter(str(v[1]) for d in G for v in d['left']['options'].values()))
    print('hashes',[x for d in G for x in d['left']['options'] if re.search(r'[0-9a-f]{10,}|\d{6,}',x)][:20])
