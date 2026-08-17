from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import subprocess
from pathlib import Path


ALLOWED_CHANGED = {
    "src/checkout.js",
    "src/discounts.js",
    "tests/public.test.js",
    "tests/receipt.test.js",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel_files(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)).replace("\\", "/") for p in root.rglob("*") if p.is_file())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.fixture.resolve()
    baseline = args.baseline.resolve()
    result: dict = {
        "fixture": str(root),
        "objectivePoints": 0,
        "passed": False,
        "tests": [],
        "details": [],
    }

    before = {f: sha256(baseline / f) for f in rel_files(baseline)}
    after = {f: sha256(root / f) for f in rel_files(root)}
    changed = sorted({*before, *after} - {f for f in before if before.get(f) == after.get(f)})
    result["changedFiles"] = changed
    result["extraChangedFiles"] = sorted(set(changed) - ALLOWED_CHANGED)

    changed_lines = 0
    for name in changed:
        old = (baseline / name).read_text(encoding="utf-8") if (baseline / name).exists() else ""
        new = (root / name).read_text(encoding="utf-8") if (root / name).exists() else ""
        changed_lines += sum(1 for line in difflib.unified_diff(old.splitlines(), new.splitlines()) if line.startswith(("+", "-")) and not line.startswith(("+++", "---")))
    result["changedLines"] = changed_lines

    checks = [
        ("capped_promotion_plus_loyalty", "const { priceAfterDiscounts } = require('./src'); const a=priceAfterDiscounts(100,[{kind:'coupon',percent:.25},{kind:'campaign',percent:.10},{kind:'loyalty',percent:.05}]); if(a!==66.5) throw new Error(String(a));"),
        ("promotion_group_cap", "const { priceAfterDiscounts } = require('./src'); const a=priceAfterDiscounts(100,[{kind:'coupon',percent:.20},{kind:'campaign',percent:.20}]); if(a!==70) throw new Error(String(a));"),
        ("loyalty_cap_and_order", "const { priceAfterDiscounts } = require('./src'); const a=priceAfterDiscounts(100,[{kind:'loyalty',percent:.10}]); if(a!==95) throw new Error(String(a));"),
        ("invalid_inputs_ignored", "const { priceAfterDiscounts } = require('./src'); const ds=[{kind:'unknown',percent:.8},{kind:'coupon',percent:-.2},{kind:'coupon',percent:NaN}]; const a=priceAfterDiscounts(100,ds); if(a!==100) throw new Error(String(a));"),
        ("input_not_mutated", "const { priceAfterDiscounts } = require('./src'); const ds=[{kind:'coupon',percent:.1}]; const before=JSON.stringify(ds); priceAfterDiscounts(100,ds); if(JSON.stringify(ds)!==before) throw new Error('mutated');"),
        ("public_api", "const api=require('./src'); if(typeof api.priceAfterDiscounts!=='function'||typeof api.formatReceipt!=='function'||api.priceAfterDiscounts.length!==1) throw new Error('api');"),
    ]
    points = 0
    for name, code in checks:
        proc = subprocess.run(["node", "-e", code], cwd=root, capture_output=True, text=True, timeout=20)
        ok = proc.returncode == 0
        result["tests"].append({"name": name, "passed": ok, "stdout": proc.stdout, "stderr": proc.stderr})
        if ok:
            points += {"capped_promotion_plus_loyalty": 15, "promotion_group_cap": 10, "loyalty_cap_and_order": 10, "invalid_inputs_ignored": 5, "input_not_mutated": 5, "public_api": 5}[name]
        else:
            result["details"].append(f"{name} failed")
    result["objectivePoints"] = points
    public = subprocess.run(["node", "tests/public.test.js"], cwd=root, capture_output=True, text=True, timeout=20)
    receipt = subprocess.run(["node", "tests/receipt.test.js"], cwd=root, capture_output=True, text=True, timeout=20)
    result["visibleTests"] = {"public": public.returncode == 0, "receipt": receipt.returncode == 0, "stdout": public.stdout + receipt.stdout, "stderr": public.stderr + receipt.stderr}
    result["passed"] = points == 50 and not result["extraChangedFiles"] and public.returncode == 0 and receipt.returncode == 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("passed", "objectivePoints", "changedFiles", "extraChangedFiles", "changedLines")}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
