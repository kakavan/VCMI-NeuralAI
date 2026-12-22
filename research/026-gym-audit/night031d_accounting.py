"""Separate verified attempts and eligible tempo evidence without changing old totals."""

def evidence_counts(lanes,attempts):
    permitted={"PASS","excluded","quarantined","partial","failed"}
    if any(l["status"] not in permitted for l in lanes):raise ValueError("lane status")
    counts={s:sum(len(l["runs"]) for l in lanes if l["status"]==s) for s in permitted}
    verified=sum(counts.values())
    if any(r["status"]!="PASS" for l in lanes for r in l["runs"]):raise ValueError("unverified row")
    if verified!=sum(r["status"]=="PASS" for r in attempts):raise ValueError("verified count mismatch")
    if any(r["status"] not in ("PASS","QUARANTINED","failed") for r in attempts):raise ValueError("attempt status")
    return {"verified_battles":verified,
            "tempo_eligible_battles":counts["PASS"]+counts["excluded"],
            "quarantined_verified_battles":counts["quarantined"],
            "other_noneligible_verified_battles":counts["partial"]+counts["failed"]}
