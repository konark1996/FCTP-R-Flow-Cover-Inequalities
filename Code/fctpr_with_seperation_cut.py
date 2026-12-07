"""Code 2: FCTP-R model + flow-cover separation. IP imported from Code 1, cuts added, then solved."""
import time
import pandas as pd
from pyomo.environ import (Binary, ConcreteModel, Constraint, ConstraintList, NonNegativeReals, Objective,
                           Set, UnitInterval, Var, maximize, minimize, value)
from pyomo.opt import SolverFactory, TerminationCondition

CPLEX_CUTS = "on"     # YOUR INPUT for the final IP: "off" = all CPLEX cuts off (mip_cuts_all = -1), "on" = CPLEX default
INPUT_FILE = "fctp_Input_data.xlsx"   # Excel data file
WO_FILE = f"fctp_gap_wo_{CPLEX_CUTS}.xlsx"   # Code 1 output file (must exist — run Code 1 first)
OUTPUT_FILE = f"fctp_gap_w_{CPLEX_CUTS}.xlsx"   # Excel results file
IP_MIPGAP = 0.0    # 0 = solve the IP to true optimality (same value as in code 1)
IP_TIMELIMIT = 1500  # seconds: CPLEX stops after this and returns the best solution found so far
EPS, MAX_ITER = 1e-6, 1000   # Violation tolerance and maximum number of cuts

if CPLEX_CUTS not in ("off", "on"):
    raise ValueError('CPLEX_CUTS must be "off" or "on"')
CUT_LEVEL = -1 if CPLEX_CUTS == "off" else None    # None = do not set the option = CPLEX default (cuts on)

# ---------- READ DATA ----------
df = pd.read_excel(INPUT_FILE)
sources, sinks = df["Source"].unique().tolist(), df["Sink"].unique().tolist()
a = {k: float(v) for k, v in df.groupby("Source")["a_i"].first().items()}      # source capacities
b = {k: float(v) for k, v in df.groupby("Sink")["b_j"].first().items()}        # sink capacities
p = {k: float(v) for k, v in df.groupby("Sink")["profit_j"].first().items()}   # revenue per unit at each sink
f = {(r.Source, r.Sink): float(r.FixedCost) for r in df.itertuples()}          # fixed cost per route
c = {(r.Source, r.Sink): float(r.VariableCost) for r in df.itertuples()}       # variable cost per route
M = {(i, j): min(a[i], b[j]) for i in sources for j in sinks}                  # big-M: max flow on a route


# ---------- MODEL ----------
def build_model(integer):
    """integer=False -> LP relaxation (y in [0,1]);  integer=True -> IP (y is 0 or 1). Cuts go into m.cuts."""
    m = ConcreteModel()
    m.I, m.J = Set(initialize=sources), Set(initialize=sinks)
    m.x = Var(m.I, m.J, within=NonNegativeReals)                        # amount shipped
    m.y = Var(m.I, m.J, within=Binary if integer else UnitInterval)     # route open?
    m.obj = Objective(sense=maximize, expr=sum((p[j] - c[i, j]) * m.x[i, j] - f[i, j] * m.y[i, j]
                                               for i in m.I for j in m.J))
    m.supply = Constraint(m.I, rule=lambda m, i: sum(m.x[i, j] for j in m.J) <= a[i])
    m.demand = Constraint(m.J, rule=lambda m, j: sum(m.x[i, j] for i in m.I) <= b[j])
    m.link = Constraint(m.I, m.J, rule=lambda m, i, j: m.x[i, j] <= M[i, j] * m.y[i, j])
    m.cuts = ConstraintList()
    return m


def solve(model, label, cplex_cuts=None, ip=False, show=True, warmstart=False):
    """Solve with CPLEX and return the solve time in seconds. cplex_cuts=-1 turns CPLEX cuts off."""
    solver = SolverFactory("cplex")
    if cplex_cuts is not None:
        solver.options["mip_cuts_all"] = cplex_cuts
    if ip:
        solver.options["mip_tolerances_mipgap"] = IP_MIPGAP
        solver.options["timelimit"] = IP_TIMELIMIT
    if show:
        print(f"\n=== {label} ===")
    start = time.perf_counter()
    result = solver.solve(model, tee=show, warmstart=warmstart)
    seconds = time.perf_counter() - start
    tc = result.solver.termination_condition
    if tc not in (TerminationCondition.optimal, TerminationCondition.maxTimeLimit):
        raise RuntimeError(f"{label} did not finish optimal or at time limit: {tc}")
    if tc == TerminationCondition.maxTimeLimit:
        print(f"*** TIME LIMIT ({IP_TIMELIMIT}s) reached — recording best solution found ***")
        try:
            model.solutions.load_from(result)
        except Exception:
            pass
    model.termination_condition = str(tc)
    return seconds


def solution(model):
    """Input table plus the solved x and y of every route."""
    out = df.copy()
    out["x_ij"] = [value(model.x[r.Source, r.Sink]) for r in df.itertuples()]
    out["y_ij"] = [value(model.y[r.Source, r.Sink]) for r in df.itertuples()]
    return out


def gap_percent(lp_obj, ip_obj):
    return 100 * (lp_obj - ip_obj) / abs(ip_obj) if ip_obj else float("nan")


# ---------- CUT SEPARATION ----------
def find_cut(lp, side):
    """Return the first violated flow-cover cut on the 'supply' or 'demand' side, or None."""
    supply = side == "supply"
    nodes, others = (sources, sinks) if supply else (sinks, sources)
    x = {k: value(v) for k, v in lp.x.items()}      # current LP values, read once
    y = {k: value(v) for k, v in lp.y.items()}
    for node in nodes:
        route = {k: (node, k) if supply else (k, node) for k in others}    # neighbour -> route (i, j)
        cap = a[node] if supply else b[node]
        if sum(M[route[k]] for k in others) < cap + EPS:                   # no cover can exist here
            continue
        kp = ConcreteModel()        # knapsack: cheapest set of routes whose big-Ms exceed the capacity
        kp.z = Var(others, within=Binary)
        kp.obj = Objective(sense=minimize, expr=sum((1 - y[route[k]]) * kp.z[k] for k in others))
        kp.cap = Constraint(expr=sum(M[route[k]] * kp.z[k] for k in others) >= cap + EPS)
        solve(kp, "knapsack", show=False)
        routes = [route[k] for k in others if value(kp.z[k]) > 0.5]        # the cover
        lam = sum(M[r] for r in routes) - cap                              # excess of the cover
        lhs = sum(x[r] + (M[r] - lam) * (1 - y[r]) for r in routes)        # cut left side at the LP point
        if lhs > cap + EPS:                                                # violated -> return it
            text = " + ".join([f"x{r}" for r in routes] + [f"{M[r] - lam:.4f}*(1-y{r})" for r in routes])
            print(f"{side.upper()} cut | node={node} | routes={routes} | lambda={lam:.4f} | violation={lhs - cap:.6f}")
            return {"Type": side, "Node": node, "Lambda": lam, "Violation": lhs - cap, "RHS": cap,
                    "Inequality": f"{text} <= {cap}", "routes": routes}
    return None


def add_cut(model, cut):
    """sum of x + (M - lambda)*(1 - y) over the cover routes <= capacity."""
    lam = cut["Lambda"]
    model.cuts.add(sum(model.x[r] + (M[r] - lam) * (1 - model.y[r]) for r in cut["routes"]) <= cut["RHS"])


# ---------- RUN ----------
print(f"\nCode 2 | CPLEX cuts for the final IP: {CPLEX_CUTS.upper()} | input={INPUT_FILE} | IP from={WO_FILE}")

lp = build_model(integer=False)
lp_time = solve(lp, "Initial LP")
lp_before = value(lp.obj)
lp_before_solution = solution(lp)      # saved now, because the same LP is changed by the cuts below

cuts, rows = [], []
sep_time = resolve_time = 0.0
for it in range(1, MAX_ITER + 1):
    start = time.perf_counter()
    cut = find_cut(lp, "supply") or find_cut(lp, "demand")     # demand side only if supply finds nothing
    sep = time.perf_counter() - start
    sep_time += sep
    if cut is None:
        print("No violated cut found: separation finished.")
        break
    cuts.append({"Cut_Number": it, **cut})
    add_cut(lp, cut)
    t = solve(lp, f"LP after cut {it}", show=False)             # re-solve only the LP
    resolve_time += t
    rows.append({"Iteration": it, "LP_Objective": value(lp.obj), "Separation_Time": sep, "LP_Resolve_Time": t})
    print(f"Cut {it}: LP = {value(lp.obj):.6f} (separation {sep:.4f}s, LP re-solve {t:.4f}s)")
else:
    print(f"Iteration limit {MAX_ITER} reached.")
lp_after = value(lp.obj)

# ---------- IMPORT IP SOLUTION FROM CODE 1 ----------
print(f"\nImporting IP solution from Code 1: {WO_FILE} (sheet='IP')")
ip_import_df = pd.read_excel(WO_FILE, sheet_name="IP")
ip_warmstart = {}   # dict of {(source, sink): (x_val, y_val)}
for row in ip_import_df.itertuples():
    ip_warmstart[(row.Source, row.Sink)] = (float(row.x_ij), float(row.y_ij))
print(f"  Imported {len(ip_warmstart)} route solutions from Code 1.")

# IP at the end: build model + add all cuts + warm-start from Code 1's IP solution
ip = build_model(integer=True)
for cut in cuts:
    add_cut(ip, cut)

# Load Code 1's IP solution as starting values (warm start)
for (i, j), (x_val, y_val) in ip_warmstart.items():
    ip.x[i, j].set_value(x_val)
    ip.y[i, j].set_value(round(y_val))   # round to 0/1 for Binary

ip_time = solve(ip, f"IP (imported + {len(cuts)} cuts), CPLEX cuts {CPLEX_CUTS.upper()}",
                cplex_cuts=CUT_LEVEL, ip=True, warmstart=True)
ip_obj = value(ip.obj)

gap_before, gap_after = gap_percent(lp_before, ip_obj), gap_percent(lp_after, ip_obj)
for row in rows:
    row["Gap_Percent"] = gap_percent(row["LP_Objective"], ip_obj)
total = lp_time + sep_time + resolve_time + ip_time

print("\nRESULTS")
print(f"CPLEX cuts (final IP)   = {CPLEX_CUTS.upper()}")
print(f"IP status               = {getattr(ip, 'termination_condition', 'unknown')}")
print(f"IP imported from        = {WO_FILE}")
print(f"Number of cuts          = {len(cuts)}")
print(f"LP objective before     = {lp_before:.6f}")
print(f"LP objective after      = {lp_after:.6f}")
print(f"IP objective            = {ip_obj:.6f}")
print(f"Gap before cuts         = {gap_before:.4f}%")
print(f"Gap after cuts          = {gap_after:.4f}%")
print(f"Initial LP time         = {lp_time:.4f}s")
print(f"Separation time         = {sep_time:.4f}s")
print(f"LP re-solve time        = {resolve_time:.4f}s")
print(f"IP time (imported+cuts) = {ip_time:.4f}s")
print(f"TOTAL time              = {total:.4f}s")

# ---------- EXCEL ----------
summary = pd.DataFrame([
    ("CPLEX cuts for the final IP", CPLEX_CUTS.upper()),
    ("IP Status", getattr(ip, "termination_condition", "unknown")),
    ("IP imported from", WO_FILE),
    ("LP Objective Before Cuts", lp_before), ("LP Objective After Cuts", lp_after),
    ("IP Objective (imported + custom cuts)", ip_obj),
    ("Gap Before Cuts (%)", gap_before), ("Gap After Cuts (%)", gap_after),
    ("Gap Reduction (percentage points)", gap_before - gap_after),
    ("Number of Cuts", len(cuts)),
    ("Initial LP Time (s)", lp_time), ("Separation Time (s)", sep_time),
    ("LP Re-Solve Time (s)", resolve_time), ("IP Time imported+cuts (s)", ip_time),
    ("TOTAL Time (s)", total),
], columns=["Metric", "Value"])
with pd.ExcelWriter(OUTPUT_FILE) as writer:
    summary.to_excel(writer, sheet_name="Summary", index=False)
    pd.DataFrame([{k: v for k, v in c_.items() if k != "routes"} for c_ in cuts]).to_excel(writer, sheet_name="Cuts", index=False)
    pd.DataFrame(rows).to_excel(writer, sheet_name="Iterations", index=False)
    lp_before_solution.to_excel(writer, sheet_name="LP_before", index=False)
    solution(lp).to_excel(writer, sheet_name="LP_after", index=False)
    solution(ip).to_excel(writer, sheet_name="IP_with_cuts", index=False)
    ip_import_df.to_excel(writer, sheet_name="IP_imported", index=False)
print(f"\nExcel results saved to: {OUTPUT_FILE}")
