import json, sys, urllib.request
cfg = json.load(open('/Users/sallyliu/MapleMarket/config.local.json'))
def get(path):
    req = urllib.request.Request(cfg['server'].rstrip('/') + path, headers={'Authorization': f"Bearer {cfg['token']}"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read())
out = sys.argv[1]
print('this machine:', cfg.get('machine'), 'trading_mesos:', cfg.get('trading_mesos'))
for m in ('desk1', 'desk2', 'mac'):
    try:
        lines = get(f'/api/pclog?machine={m}&limit=50000')['lines']
    except Exception as e:
        print(m, 'ERR', e); continue
    with open(f'{out}/pclog_{m}.tsv', 'w') as f:
        for i, at, line in lines:
            f.write(f"{i}\t{at}\t{line}\n")
    print(m, len(lines), lines[0][1] if lines else None, lines[-1][1] if lines else None)
money = get('/api/money')
json.dump(money, open(f'{out}/money.json', 'w'), indent=1)
print(json.dumps(money)[:3000])
