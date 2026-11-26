import gzip, json, pickle, os, collections
HERE = os.path.dirname(os.path.abspath(__file__))
def load():
    p = os.path.join(HERE, "pull.pkl")
    if os.path.exists(p):
        return pickle.load(open(p, "rb"))
    d = collections.defaultdict(list)
    for line in gzip.open(os.path.join(HERE, "mm_stack_pull.jsonl.gz"), "rt", encoding="utf-8"):
        k, v = json.loads(line)
        d[k].append(v)
    d = dict(d); d["meta"] = d["meta"][0]
    pickle.dump(d, open(p, "wb"), 4)
    return d
if __name__ == "__main__":
    d = load()
    print({k: (len(v) if isinstance(v, list) else list(v)) for k, v in d.items()})
    kinds = collections.Counter(i[2] for i in d["item"]); print(kinds)
    print(d["meta"]["last"], d["meta"]["ours"])
    print(d["L"][0]); print(d["S"][0]); print(d["O"][-1]); print(str(d["I"][0])[:600])
