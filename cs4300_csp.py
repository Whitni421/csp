from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Tuple, Callable, Iterable, Optional
import operator

Val = int
Assignment = Dict[str, Val]

@dataclass
class CSP:
    domains: Dict[str, List[Val]]
    constraints: List["Constraint"]

@dataclass
class Constraint:
    scope: Tuple[str, ...]
    pred: Callable[[Assignment], bool]
    pretty: str

# ---------- Constraint builders ----------
def c_alldiff(vars: List[str]) -> Constraint:
    def pred(a: Assignment) -> bool:
        vals = [a[v] for v in vars if v in a]
        return len(vals) == len(set(vals))
    return Constraint(tuple(vars), pred, f"alldiff({','.join(vars)})")

def c_bin(op: Callable[[int,int], bool], x: str, y: str, opname: str) -> Constraint:
    def pred(a: Assignment) -> bool:
        if x in a and y in a:
            return op(a[x], a[y])
        return True
    return Constraint((x,y), pred, f"{opname}({x},{y})")

def c_in(x: str, allowed: List[int]) -> Constraint:
    def pred(a: Assignment) -> bool:
        return (x not in a) or (a[x] in allowed)
    return Constraint((x,), pred, f"in({x},{allowed})")

def c_sum(vars: List[str], opstr: str, k: int) -> Constraint:
    opmap = {"==": operator.eq, "!=": operator.ne, "<=": operator.le,
             "<": operator.lt, ">=": operator.ge, ">": operator.gt}
    if opstr not in opmap: raise ValueError(f"bad sum op {opstr}")
    opf = opmap[opstr]
    def pred(a: Assignment) -> bool:
        # Accept partial assignments; only check when fully assigned
        if not all(v in a for v in vars):
            return True
        return opf(sum(a[v] for v in vars), k)
    return Constraint(tuple(vars), pred, f"sum({vars}) {opstr} {k}")

def c_table(vars: List[str], allowed: List[Tuple[int, ...]]) -> Constraint:
    allowed_set = set(tuple(t) for t in allowed)
    def pred(a: Assignment) -> bool:
        if all(v in a for v in vars):
            tup = tuple(a[v] for v in vars)
            return tup in allowed_set
        return True
    return Constraint(tuple(vars), pred, f"table({vars}) allowed {allowed}")

def c_add10(x: str, y: str, cin: str, z: str, cout: str) -> Constraint:
    """Digit-wise base-10 addition: x + y + cin = 10*cout + z, where cin, cout in {0,1} and x,y,z in 0..9.
       Partial assignments are allowed; we only enforce when all involved vars are assigned.
    """
    scope = (x, y, cin, z, cout)
    def pred(a: Assignment) -> bool:
        if all(v in a for v in scope):
            return (a[x] + a[y] + a[cin]) == 10 * a[cout] + a[z]
        return True
    return Constraint(scope, pred, f"add10({x},{y},{cin}->{z},{cout})")

# ---------- Simple solver (BT + forward checking) ----------
def solve_backtracking(csp: CSP, var_order: Optional[List[str]]=None, *, select_mrv: bool = False) -> Iterable[Assignment]:
    domains = {v: list(ds) for v, ds in csp.domains.items()}
    order = var_order or list(domains.keys())
    cons_by_var: Dict[str, List[Constraint]] = {v: [] for v in domains}
    for c in csp.constraints:
        for v in c.scope:
            if v in cons_by_var:
                cons_by_var[v].append(c)

    assignment: Assignment = {}

    def consistent_with_local(v: str, a: Assignment) -> bool:
        for c in cons_by_var[v]:
            if not c.pred(a):
                return False
        return True

    def backtrack(idx: int):
        if len(assignment) == len(order):
            yield dict(assignment)
            return
        # choose next variable (MRV if enabled)
        if select_mrv:
            unassigned_vars = [vv for vv in order if vv not in assignment]
            v = min(unassigned_vars, key=lambda vv: len(domains[vv]))
        else:
            v = next(vv for vv in order if vv not in assignment)
        for val in domains[v]:
            assignment[v] = val
            if consistent_with_local(v, assignment):
                # forward check
                pruned = []
                ok = True
                for w in [vv for vv in order if vv not in assignment and vv != v]:
                    removed = []
                    for vv in list(domains[w]):
                        assignment[w] = vv
                        if not consistent_with_local(w, assignment):
                            domains[w].remove(vv); removed.append(vv)
                        del assignment[w]
                    if removed:
                        pruned.append((w, removed))
                    if not domains[w]:
                        ok = False; break
                if ok:
                    yield from backtrack(idx+1)
                # undo pruning
                for w, removed in pruned:
                    domains[w].extend(removed)
            del assignment[v]

    yield from backtrack(0)


def solve_backtracking_with_trace(csp: CSP, var_order: Optional[List[str]] = None, *, select_mrv: bool = False) -> Iterable[Tuple[Assignment, List[Tuple[int, str, int]], Dict[str, int]]]:
    domains = {v: list(ds) for v, ds in csp.domains.items()}
    order = var_order or list(domains.keys())
    cons_by_var: Dict[str, List[Constraint]] = {v: [] for v in domains}
    for c in csp.constraints:
        for v in c.scope:
            if v in cons_by_var:
                cons_by_var[v].append(c)

    assignment: Assignment = {}
    current_trace: List[Tuple[str, int]] = []
    counters: Dict[str, int] = {
        "tried": 0,            # attempted assignments (variable=value tried)
        "failed_local": 0,     # rejected by immediate local consistency
        "failed_fc": 0,        # rejected due to forward-checking domain wipeout
    }

    def consistent_with_local(v: str, a: Assignment) -> bool:
        for c in cons_by_var[v]:
            if not c.pred(a):
                return False
        return True

    def backtrack(idx: int):
        if len(assignment) == len(order):
            traced = [(i + 1, var, val) for i, (var, val) in enumerate(current_trace)]
            stats = dict(counters)
            stats["failed_total"] = counters["failed_local"] + counters["failed_fc"]
            stats["backtracks"] = stats["failed_total"]
            yield (dict(assignment), traced, stats)
            return
        # choose next variable (MRV if enabled)
        if select_mrv:
            unassigned_vars = [vv for vv in order if vv not in assignment]
            v = min(unassigned_vars, key=lambda vv: len(domains[vv]))
        else:
            v = next(vv for vv in order if vv not in assignment)
        for val in domains[v]:
            assignment[v] = val
            counters["tried"] += 1
            current_trace.append((v, val))
            if consistent_with_local(v, assignment):
                # forward check
                pruned = []
                ok = True
                for w in [vv for vv in order if vv not in assignment and vv != v]:
                    removed = []
                    for vv in list(domains[w]):
                        assignment[w] = vv
                        if not consistent_with_local(w, assignment):
                            domains[w].remove(vv); removed.append(vv)
                        del assignment[w]
                    if removed:
                        pruned.append((w, removed))
                    if not domains[w]:
                        ok = False; break
                if ok:
                    yield from backtrack(idx+1)
                # undo pruning
                for w, removed in pruned:
                    domains[w].extend(removed)
                if not ok:
                    counters["failed_fc"] += 1
            else:
                counters["failed_local"] += 1
            current_trace.pop()
            del assignment[v]
            if not consistent_with_local(v, assignment):
                # Note: this branch won't execute here because v was deleted.
                # We count local failures above when they happen.
                pass

    yield from backtrack(0)

