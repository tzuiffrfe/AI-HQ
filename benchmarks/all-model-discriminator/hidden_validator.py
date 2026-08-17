from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import subprocess
from pathlib import Path


ALLOWED_CHANGED = {"src/engine.js", "src/normalize.js", "tests/public.test.js", "tests/order.test.js"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def files(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)).replace("\\", "/") for p in root.rglob("*") if p.is_file())


def check(root: Path, name: str, code: str, points: int) -> tuple[dict, int]:
    proc = subprocess.run(["node", "-e", code], cwd=root, capture_output=True, text=True, timeout=20)
    return ({"name": name, "points": points, "passed": proc.returncode == 0, "stdout": proc.stdout, "stderr": proc.stderr}, points if proc.returncode == 0 else 0)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.fixture.resolve()
    baseline = args.baseline.resolve()
    before = {name: sha256(baseline / name) for name in files(baseline)}
    after = {name: sha256(root / name) for name in files(root)}
    changed = sorted({*before, *after} - {name for name in before if before.get(name) == after.get(name)})
    extra = sorted(set(changed) - ALLOWED_CHANGED)
    changed_lines = 0
    for name in changed:
        old = (baseline / name).read_text(encoding="utf-8") if (baseline / name).exists() else ""
        new = (root / name).read_text(encoding="utf-8") if (root / name).exists() else ""
        changed_lines += sum(1 for line in difflib.unified_diff(old.splitlines(), new.splitlines()) if line.startswith(("+", "-")) and not line.startswith(("+++", "---")))

    checks = [
        ("public_activation", "const {decideCampaign}=require('./src'); const r=decideCampaign([{id:'a',actor:'x',kind:'activate',at:0,priority:1,expiresAt:10}],5); if(r.x.eventId!=='a'||r.x.status!=='active') throw Error('activation');", 10),
        ("default_expiry_and_invalid_duration", "const {decideCampaign}=require('./src'); const d=decideCampaign([{id:'d',actor:'x',kind:'activate',at:2,priority:1}],11); if(d.x.eventId!=='d'||d.x.expiresAt!==12) throw Error('default'); const bad=decideCampaign([{id:'z',actor:'x',kind:'activate',at:2,priority:1,expiresAt:2},{id:'n',actor:'y',kind:'activate',at:2,priority:1,expiresAt:1}],3); if(bad.x||bad.y) throw Error('duration');", 8),
        ("priority_and_tie_break", "const {decideCampaign}=require('./src'); const e=[{id:'z',actor:'x',kind:'activate',at:2,priority:2,expiresAt:10},{id:'a',actor:'x',kind:'activate',at:1,priority:2,expiresAt:10},{id:'low',actor:'x',kind:'activate',at:3,priority:1,expiresAt:10}]; const r=decideCampaign(e,5); if(r.x.eventId!=='z') throw Error('latest'); const t=decideCampaign([{id:'b',actor:'x',kind:'activate',at:1,priority:2,expiresAt:10},{id:'a',actor:'x',kind:'activate',at:1,priority:2,expiresAt:10}],5); if(t.x.eventId!=='a') throw Error('id');", 8),
        ("temporal_expiry_and_future_events", "const {decideCampaign}=require('./src'); const e=[{id:'a',actor:'x',kind:'activate',at:0,priority:1,expiresAt:5},{id:'f',actor:'x',kind:'activate',at:5,priority:9,expiresAt:20}]; if(decideCampaign(e,4).x.eventId!=='a'||decideCampaign(e,5).x) throw Error('half-open');", 7),
        ("same_actor_supersede", "const {decideCampaign}=require('./src'); const e=[{id:'a',actor:'x',kind:'activate',at:0,priority:1,expiresAt:20},{id:'s',actor:'x',kind:'supersede',targetId:'a',at:5}]; if(decideCampaign(e,4).x.eventId!=='a'||decideCampaign(e,6).x) throw Error('supersede');", 8),
        ("cross_actor_controls_ignored", "const {decideCampaign}=require('./src'); const e=[{id:'a',actor:'x',kind:'activate',at:0,priority:1,expiresAt:20},{id:'s',actor:'y',kind:'supersede',targetId:'a',at:5},{id:'r',actor:'y',kind:'renew',targetId:'a',at:6,expiresAt:50}]; if(decideCampaign(e,10).x.eventId!=='a'||decideCampaign(e,10).x.expiresAt!==20) throw Error('cross actor');", 8),
        ("renew_only_when_active", "const {decideCampaign}=require('./src'); const e=[{id:'a',actor:'x',kind:'activate',at:0,priority:1,expiresAt:5},{id:'r',actor:'x',kind:'renew',targetId:'a',at:4,expiresAt:20}]; if(decideCampaign(e,15).x.eventId!=='a'||decideCampaign([{id:'a',actor:'x',kind:'activate',at:0,priority:1,expiresAt:5},{id:'r',actor:'x',kind:'renew',targetId:'a',at:5,expiresAt:20}],15).x) throw Error('renew');", 10),
        ("duplicate_and_no_shortening", "const {decideCampaign}=require('./src'); const e=[{id:'a',actor:'x',kind:'activate',at:0,priority:1,expiresAt:5},{id:'r',actor:'x',kind:'renew',targetId:'a',at:2,expiresAt:20},{id:'r',actor:'x',kind:'renew',targetId:'a',at:3,expiresAt:6}]; if(decideCampaign(e,10).x.eventId!=='a'||decideCampaign(e,10).x.expiresAt!==20) throw Error('duplicate');", 8),
        ("same_timestamp_sequence_is_stable", "const {decideCampaign}=require('./src'); const e=[{id:'a',actor:'x',kind:'activate',at:1,sequence:1,priority:2,expiresAt:5},{id:'r',actor:'x',kind:'renew',targetId:'a',at:1,sequence:2,priority:0,expiresAt:20}]; const one=decideCampaign(e,10), two=decideCampaign([...e].reverse(),10); if(one.x.eventId!=='a'||one.x.expiresAt!==20||JSON.stringify(one)!==JSON.stringify(two)) throw Error('sequence');", 7),
        ("input_immutability_and_repeat_calls", "const {decideCampaign}=require('./src'); const e=[{id:'a',actor:'x',kind:'activate',at:0,priority:1,expiresAt:5},{id:'b',actor:'x',kind:'activate',at:1,priority:2,expiresAt:20}]; const before=JSON.stringify(e); const early=decideCampaign(e,3); const late=decideCampaign(e,6); if(!early.x||late.x.eventId!=='b'||JSON.stringify(e)!==before) throw Error('state');", 10),
        ("invalid_deterministic_order", "const {decideCampaign}=require('./src'); const e=[null,{id:'bad',actor:'x',kind:'wat',at:0},{id:'b',actor:'x',kind:'activate',at:1,priority:1,expiresAt:20},{id:'a',actor:'x',kind:'activate',at:1,priority:1,expiresAt:20},{id:'nan',actor:'x',kind:'activate',at:2,priority:NaN,expiresAt:20}]; const one=decideCampaign(e,5), two=decideCampaign([...e].reverse(),5); if(one.x.eventId!=='a'||JSON.stringify(one)!==JSON.stringify(two)) throw Error('determinism');", 7),
        ("separate_actor_decisions", "const {decideCampaign}=require('./src'); const r=decideCampaign([{id:'x',actor:'x',kind:'activate',at:0,priority:1,expiresAt:10},{id:'y',actor:'y',kind:'activate',at:0,priority:3,expiresAt:10}],5); if(r.x.eventId!=='x'||r.y.eventId!=='y') throw Error('actors');", 5),
        ("api_and_dependency_free", "const api=require('./src'); if(typeof api.decideCampaign!=='function'||api.decideCampaign.length!==0) throw Error('api');", 4),
    ]
    results = []
    score = 0
    for name, code, points in checks:
        item, earned = check(root, name, code, points)
        results.append(item)
        score += earned
    public = subprocess.run(["node", "tests/public.test.js"], cwd=root, capture_output=True, text=True, timeout=20)
    order = subprocess.run(["node", "tests/order.test.js"], cwd=root, capture_output=True, text=True, timeout=20)
    result = {
        "objectiveScore": score,
        "objectiveMax": 100,
        "qualityBand": "EXCELLENT" if score >= 95 else "VERY_STRONG" if score >= 90 else "STRONG" if score >= 80 else "ACCEPTABLE" if score >= 70 else "FAILED_QUALITY_GATE",
        "passed": score >= 80 and not extra,
        "checks": results,
        "visibleTests": {"public": public.returncode == 0, "order": order.returncode == 0, "stdout": public.stdout + order.stdout, "stderr": public.stderr + order.stderr},
        "changedFiles": changed,
        "extraChangedFiles": extra,
        "changedLines": changed_lines,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("objectiveScore", "qualityBand", "passed", "changedFiles", "extraChangedFiles", "changedLines")}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
