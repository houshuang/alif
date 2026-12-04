import json, sys, importlib.util
spec = importlib.util.spec_from_file_location("eq", "" + __import__("os").path.join(__import__("os").path.dirname(__file__), "compare_funcs.py") + "")
eq = importlib.util.module_from_spec(spec); spec.loader.exec_module(eq)

res = json.load(open(sys.argv[1]))
models = list(res[0]["hyp"].keys())
for model in models:
    tot = {"words": 0, "skeleton": 0, "internal": 0, "final_nonlast": 0, "final_n": 0}
    print(f"\n===== {model}")
    for r in res:
        hyp = r["hyp"][model]
        if hyp.startswith("ERROR"):
            print(r["name"], hyp[:120]); continue
        cmp = eq.compare(r["text"], hyp)
        if r["kind"] == "app sentence":
            for c in cmp:
                tot["words"] += 1
                if c["skeleton_ok"]:
                    tot["skeleton"] += 1
                    tot["internal"] += c["internal_ok"]
                    if not c["is_last"]:
                        tot["final_n"] += 1; tot["final_nonlast"] += c["final_ok"]
        bad = [c for c in cmp if not c["skeleton_ok"] or not c["internal_ok"] or (not c["final_ok"] and not c["is_last"])]
        if r["kind"] != "app sentence" or bad:
            print(f"-- {r['name']} [{r['kind']}]")
            print("   said:", r["text"])
            print("   heard:", hyp)
            if r["original"]:
                ocmp = eq.compare(r["original"], hyp)
                agree_orig = sum(1 for c in ocmp if c.get("final_ok") and not c["is_last"])
                agree_said = sum(1 for c in cmp if c.get("final_ok") and not c["is_last"])
                print(f"   final vowels matching spoken(wrong)={agree_said} matching grammatical={agree_orig}")
            for c in bad[:6]:
                print("   ", c["ref"], "->", c["hyp"])
    s = tot
    print(f"\nAPP SENTENCES {model}: words={s['words']} skeleton_ok={s['skeleton']} "
          f"internal_vowels_ok={s['internal']}/{s['skeleton']} final_vowels_ok(non-final words)={s['final_nonlast']}/{s['final_n']}")
