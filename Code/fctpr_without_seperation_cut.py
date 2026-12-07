"""Code 1: FCTP-R model only (no custom cuts). LP + IP solved once with the CPLEX cut setting you input."""
import time
import pandas as pd
from pyomo.environ import (Binary, ConcreteModel, Constraint, NonNegativeReals, Objective, Set,
                           UnitInterval, Var, maximize, value)
from pyomo.opt import SolverFactory, TerminationCondition

CPLEX_CUTS = "on"     # YOUR INPUT: "off" = all CPLEX cuts off (mip_cuts_all = -1), "on" = CPLEX default (cuts on)

INPUT_FILE = "fctp_Input_data.xlsx"                 # Excel data file
OUTPUT_FILE = f"fctp_gap_wo_{CPLEX_CUTS}.xlsx"     # Excel results file (name includes your input)
IP_MIPGAP = 0.0    # 0 = solve the IP to true optimality, so the OFF and ON runs give the same objective
IP_TIMELIMIT = 1500  # seconds: CPLEX stops after this and returns the best solution found so far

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
    """integer=False -> LP relaxation (y in [0,1]);  integer=True -> IP (y is 0 or 1)."""
    m = ConcreteModel()
    m.I, m.J = Set(initialize=sources), Set(initialize=sinks)
    m.x = Var(m.I, m.J, within=NonNegativeReals)                        # amount shipped
    m.y = Var(m.I, m.J, within=Binary if integer else UnitInterval)     # route open?
    m.obj = Objective(sense=maximize, expr=sum((p[j] - c[i, j]) * m.x[i, j] - f[i, j] * m.y[i, j]
                                               for i in m.I for j in m.J))
    m.supply = Constraint(m.I, rule=lambda m, i: sum(m.x[i, j] for j in m.J) <= a[i])
    m.demand = Constraint(m.J, rule=lambda m, j: sum(m.x[i, j] for i in m.I) <= b[j])
    m.link = Constraint(m.I, m.J, rule=lambda m, i, j: m.x[i, j] <= M[i, j] * m.y[i, j])
    return m


def solve(model, label, cplex_cuts=None, ip=False):
    """Solve with CPLEX and return solve time in seconds. cplex_cuts=-1 turns CPLEX cuts off."""
    solver = SolverFactory("cplex")
    if cplex_cuts is not None:
        solver.options["mip_cuts_all"] = cplex_cuts
    if ip:
        solver.options["mip_tolerances_mipgap"] = IP_MIPGAP
        solver.options["timelimit"] = IP_TIMELIMIT
    print(f"\n=== {label} ===")
    start = time.perf_counter()
    result = solver.solve(model, tee=True)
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


# ---------- RUN: LP, then IP, with your CPLEX cut setting ----------
print(f"\nCode 1 | CPLEX cuts: {CPLEX_CUTS.upper()} | input={INPUT_FILE}")

lp = build_model(integer=False)
lp_time = solve(lp, "LP relaxation")
lp_obj = value(lp.obj)

ip = build_model(integer=True)
ip_time = solve(ip, f"IP, CPLEX cuts {CPLEX_CUTS.upper()}", cplex_cuts=CUT_LEVEL, ip=True)
ip_obj = value(ip.obj)

gap = 100 * (lp_obj - ip_obj) / abs(ip_obj)      # LP >= IP for maximization, so gap >= 0
total = lp_time + ip_time                        # LP + IP as one time

print("\nRESULTS")
print(f"CPLEX cuts          = {CPLEX_CUTS.upper()}")
print(f"IP status           = {getattr(ip, 'termination_condition', 'unknown')}")
print(f"LP objective        = {lp_obj:.6f}")
print(f"IP objective        = {ip_obj:.6f}")
print(f"Gap                 = {gap:.4f}%")
print(f"LP time             = {lp_time:.4f}s")
print(f"IP time             = {ip_time:.4f}s")
print(f"LP + IP time        = {total:.4f}s")

# ---------- EXCEL ----------
summary = pd.DataFrame([
    ("CPLEX cuts", CPLEX_CUTS.upper()),
    ("IP Status", getattr(ip, "termination_condition", "unknown")),
    ("LP Objective", lp_obj), ("IP Objective", ip_obj), ("Gap (%)", gap),
    ("LP Time (s)", lp_time), ("IP Time (s)", ip_time), ("LP + IP Time (s)", total),
], columns=["Metric", "Value"])
with pd.ExcelWriter(OUTPUT_FILE) as writer:
    summary.to_excel(writer, sheet_name="Summary", index=False)
    solution(lp).to_excel(writer, sheet_name="LP", index=False)
    solution(ip).to_excel(writer, sheet_name="IP", index=False)
print(f"\nExcel results saved to: {OUTPUT_FILE}")