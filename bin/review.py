"""Everything that needs a human look before publishing: stops, fatals, warnings."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import build as b
for d in b.load():
    if len(sys.argv)>1 and d['slug'] not in sys.argv[1:]: continue
    if not {'fail','blocked','warn'}&set(d['v'].values()): continue
    print('##',d['slug'],d['version'],list(d['v'].values()))
    for v in b.V:
        r=d['php'][v]; st=[(p['page'],p['status'],p['ms']) for p in r['stops']]
        if st or not r['ok']: print('  ',v,'activated:',r['activated'][:60],'stops:',st[:5])
    for (k,t),ms in list(b.msgs(d,b.V[2]).items())[:4]:
        if k!='Deprecated': print('     ',k,t[:150],'|',ms[0]['short'],ms[0]['line'],'|',ms[0]['pages'][:3])
