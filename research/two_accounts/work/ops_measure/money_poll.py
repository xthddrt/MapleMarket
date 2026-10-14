import json, sys, urllib.request, time
cfg = json.load(open('/Users/sallyliu/MapleMarket/config.local.json'))
def get(path):
    req = urllib.request.Request(cfg['server'].rstrip('/') + path, headers={'Authorization': f"Bearer {cfg['token']}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())
m = get('/api/money')
rec = {'now': m['now'], 'shop': m['shop'], 'acc': {k: (v['role'], v['mesos'], v['note']) for k, v in m['accounts'].items()}}
open(sys.argv[1] + '/money_polls.jsonl', 'a').write(json.dumps(rec) + '\n')
print(rec)
print(get('/api/orders/pending'))
