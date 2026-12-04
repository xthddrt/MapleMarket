"""new-to-fm/maple_island.py's Player: no attribute it keeps on itself (self.X = ..., self.__dict__.setdefault("X", ...))
shares a name with one of its methods: the attribute hides the method from then on (mini-5 :9, 2026-12-04: a ladder's
lining-up kept its tries in self.__dict__["align"], and the new align() step was "'dict' object is not callable" at the
next ladder, the run stopped). Offline, reads the source. Prints each clash and ends with "FAILURES: n"."""
import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tree = ast.parse(open(os.path.join(ROOT, "new-to-fm", "maple_island.py")).read())
player = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Player")
methods = {n.name for n in player.body if isinstance(n, ast.FunctionDef)}
kept = set()
for node in ast.walk(player):
    if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store) and \
            isinstance(node.value, ast.Name) and node.value.id == "self":
        kept.add(node.attr)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "setdefault" and \
            isinstance(node.func.value, ast.Attribute) and node.func.value.attr == "__dict__" and node.args and \
            isinstance(node.args[0], ast.Constant):
        kept.add(node.args[0].value)
# (a method replaced on purpose, e.g. tests' p.wait = ...: not in the source)
clash = sorted(kept & methods)
for name in clash:
    print(f"FAIL Player.{name}: an attribute kept on the player and a method")
print(f"ok   {len(kept)} attributes, {len(methods)} methods, no name both" if not clash else "")
print(f"FAILURES: {len(clash)}")
sys.exit(1 if clash else 0)
