"""store._merge_page: the store list's pages joined by their overlap, two listings alike both counted (2026-10-15: 2 Sky
Blue Cat Beanies at 259,999 read as one, "16 listings, not 18"). Offline."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store

fails = 0


def row(name, price=100, q=1):
    return {"item_name": name, "price": price, "quantity": q}


def pages(listing, size=6, step=1):
    """The pages a list of `size` rows shows, wheeling `step` rows at a time to the bottom."""
    out, top = [], 0
    while True:
        out.append(listing[top:top + size])
        if top + size >= len(listing):
            return out
        top = min(top + step, len(listing) - size)


def check(label, listing, **kw):
    global fails
    rows = []
    for p in pages(listing, **kw):
        rows = store._merge_page(rows, p)
    got, want = [store._row_key(r) for r in rows], [store._row_key(r) for r in listing]
    ok = got == want
    fails += not ok
    print(("ok  " if ok else "FAIL"), label, "" if ok else f"{len(got)} rows, want {len(want)}")


names = [row(n) for n in "ABCDEFGHIJKLMNOPQR"]
check("18 different, step 1", names)
check("18 different, step 3", names, step=3)
check("under one page", names[:4])
dup = [row("Sky Blue Cat Beanie", 259_999), row("Sky Blue Cat Beanie", 259_999), row("Orange Cat Beanie", 149_999),
       row("Splash Choco Girl", 88_999), row("Splash Choco Girl", 88_999)] + names[:13]
check("the 2026-10-15 store (two pairs alike), step 1", dup)
check("the 2026-10-15 store, step 3", dup, step=3)
check("a pair alike at a page's edge", names[:5] + [row("X"), row("X")] + names[5:11], step=2)
# (a page that didn't scroll adds nothing)
rows = store._merge_page([], names[:6])
rows = store._merge_page(rows, names[:6])
fails += len(rows) != 6
print("ok  " if len(rows) == 6 else "FAIL", "the same page twice")
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
