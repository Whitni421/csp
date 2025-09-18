from cs4300_csp_parser import parse_cs4300
from cs4300_csp import solve_backtracking, solve_backtracking_with_trace

if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        print("Usage: python run_csp.py <problem.csp>")
        sys.exit(1)
    csp = parse_cs4300(sys.argv[1])
    gen = solve_backtracking_with_trace(csp, select_mrv=True)
    try:
        sol, steps, stats = next(gen)
        print(f"Solution #1: {sol}")
        print("Steps (order of assignments leading to this solution):")
        for step_idx, var, val in steps:
            print(f"  {step_idx:02d}. {var} = {val}")
        print("\nSearch metrics:")
        print(f"  attempted assignments: {stats['tried']}")
        print(f"  failed (local):        {stats['failed_local']}")
        print(f"  failed (fwd-check):    {stats['failed_fc']}")
        print(f"  failed total/backtracks: {stats['failed_total']}")
    except StopIteration:
        print("No solutions.")
