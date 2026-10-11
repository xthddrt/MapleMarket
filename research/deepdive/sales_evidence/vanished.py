"""Sales the data can't see: when a seller relists (new session), rows sold since the last visit of the old session are
cleared with it. Rows unsold at the old session's last visit and missing from the relisted shop (same seller, next
usable visit) were either sold after that visit or taken back by the seller: an undercount bound for sales."""
import pandas as pd, numpy as np
from q import q, T_END
sc = q("""select id, lower(seller) who, channel, room, julianday(scanned_at) t, session_id, session_note from scans
          where excluded is null and complete is not 0 and seller is not null""").sort_values(['who', 't', 'id'])
sc['next_id'] = sc.groupby('who').id.shift(-1)
sc['next_note'] = sc.groupby('who').session_note.shift(-1)
sc['next_t'] = sc.groupby('who').t.shift(-1)
rel = sc[sc.next_id.notna() & sc.next_note.str.startswith('new session')]
l = q("select scan_id, item_id, item_name, price, bundle_size, quantity, sold from listings")
lb = {k: g for k, g in l.groupby('scan_id')}
tot_rows = vanished = 0; vanished_test = 0
for r in rel.itertuples():
    a = lb.get(r.id); b = lb.get(int(r.next_id))
    if a is None or b is None: continue
    a = a[a.sold == 0]
    keys_b = list(zip(b.item_name, b.price, b.bundle_size))
    for row in a.itertuples():
        tot_rows += 1
        k = (row.item_name, row.price, row.bundle_size)
        if k in keys_b: keys_b.remove(k)
        else:
            vanished += 1
            if r.next_t >= T_END - 0.5: vanished_test += 1
print(f'relists (seller\'s next usable visit is a new session): {len(rel)}; unsold rows before: {tot_rows}; '
      f'missing after (sold-then-cleared or withdrawn): {vanished} ({vanished / max(tot_rows, 1):.1%}); with the relist seen in the test window: {vanished_test}')
# shops that close for good: sessions whose last visit is followed by a complete crawl of the room without the seller
