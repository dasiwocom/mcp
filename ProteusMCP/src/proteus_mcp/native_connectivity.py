"""Check expected electrical connections against a native simulator netlist."""

def verify_connections(nets, checks):
    if not checks:
        raise ValueError("Supply at least one connection requirement.")
    index = {}
    for name, members in nets.items():
        for ref, pin in members:
            endpoint = f"{ref}.{pin}".replace("$", "").casefold()
            index.setdefault(endpoint, set()).add(name)
    results = []
    for number, check in enumerate(checks, 1):
        a, b = check.get("a"), check.get("b")
        expected = check.get("expected", "connected")
        if not all(isinstance(pin, str) and "." in pin for pin in (a, b)):
            raise ValueError(f"Check {number}: give both endpoints as REF.PIN.")
        if expected not in ("connected", "separate"):
            raise ValueError(f"Check {number}: expected must be connected or separate.")
        ak, bk = (pin.strip().replace("$", "").casefold() for pin in (a, b))
        if ak == bk:
            raise ValueError(f"Check {number}: give two different endpoints.")
        an, bn = index.get(ak, set()), index.get(bk, set())
        if not an or not bn:
            actual = "pin_not_found"
        elif len(an) > 1 or len(bn) > 1:
            actual = "ambiguous_pin"
        else:
            actual = "connected" if an == bn else "separate"
        results.append({"a": a, "b": b, "expected": expected, "actual": actual,
                        "a_nets": sorted(an), "b_nets": sorted(bn), "passed": actual == expected})
    return {"passed": all(result["passed"] for result in results), "checks": results}
