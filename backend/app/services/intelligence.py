"""Intelligence services for F01 (Fraud Ring Graph), F02 (Customer Behavior), F03 (AI Assistant), F06 (Geo), and F07 (Device)."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.models.case import FraudCase
from app.models.transaction import Transaction

CITY_COORDS: dict[str, tuple[float, float]] = {
    "delhi": (28.6139, 77.2090),
    "mumbai": (19.0760, 72.8777),
    "bengaluru": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "pune": (18.5204, 73.8567),
    "chennai": (13.0827, 80.2707),
    "london": (51.5072, -0.1276),
    "dubai": (25.2048, 55.2708),
    "singapore": (1.3521, 103.8198),
    "frankfurt": (50.1109, 8.6821),
    "lagos": (6.5244, 3.3792),
    "toronto": (43.6532, -79.3832),
}


def resolve_coords(
    location: str | None,
    latitude: float | None = None,
    longitude: float | None = None,
    quality: str | None = None,
) -> tuple[float | None, float | None, str]:
    if latitude is not None and longitude is not None:
        return float(latitude), float(longitude), quality or "gps"
    if location and location.strip().lower() in CITY_COORDS:
        lat, lon = CITY_COORDS[location.strip().lower()]
        return lat, lon, quality or "city_centroid"
    return None, None, quality or "unknown"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def compute_geo_assessment(
    db: Session,
    *,
    account_id: str,
    workspace_id: str,
    current_location: str | None,
    current_lat: float | None,
    current_lon: float | None,
    current_quality: str | None,
    as_of_time: datetime,
    exclude_txn_id: int | None = None,
) -> dict[str, Any]:
    """F06: Compare consecutive trusted geo observations for implausible travel speed."""
    lat, lon, qual = resolve_coords(current_location, current_lat, current_lon, current_quality)
    stmt = (
        select(Transaction)
        .where(
            Transaction.workspace_id == workspace_id,
            Transaction.name_orig == account_id,
            Transaction.created_at <= as_of_time,
        )
        .order_by(desc(Transaction.created_at), desc(Transaction.id))
        .limit(10)
    )
    prior_rows = db.scalars(stmt).all()
    prev = next(
        (
            r
            for r in prior_rows
            if r.id != exclude_txn_id and resolve_coords(r.location, r.latitude, r.longitude, r.location_quality)[0] is not None
        ),
        None,
    )
    if prev is None or lat is None or lon is None:
        return {
            "current_location": current_location,
            "location_quality": qual,
            "previous_location": prev.location if prev else None,
            "distance_km": None,
            "elapsed_hours": None,
            "implied_speed_kmh": None,
            "implausible_travel": False,
            "note": "Insufficient trusted coordinate history for travel-speed check.",
        }

    plat, plon, pqual = resolve_coords(prev.location, prev.latitude, prev.longitude, prev.location_quality)
    if plat is None or plon is None:
        return {
            "current_location": current_location,
            "location_quality": qual,
            "previous_location": prev.location,
            "distance_km": None,
            "elapsed_hours": None,
            "implied_speed_kmh": None,
            "implausible_travel": False,
            "note": "Previous observation lacks coordinates.",
        }

    dist = round(haversine_km(plat, plon, lat, lon), 1)
    t_prev = prev.event_time or prev.created_at
    if t_prev.tzinfo is None:
        t_prev = t_prev.replace(tzinfo=UTC)
    t_cur = as_of_time.replace(tzinfo=UTC) if as_of_time.tzinfo is None else as_of_time
    elapsed_sec = (t_cur - t_prev).total_seconds()
    if elapsed_sec <= 0:
        return {
            "current_location": current_location,
            "location_quality": qual,
            "previous_location": prev.location,
            "previous_quality": pqual,
            "distance_km": dist,
            "elapsed_hours": 0.0,
            "implied_speed_kmh": None,
            "implausible_travel": False,
            "note": "Non-positive elapsed time (possible clock skew or out-of-order event).",
        }

    elapsed_hrs = round(elapsed_sec / 3600.0, 3)
    speed = round(dist / max(elapsed_hrs, 0.01), 1)
    implausible = dist > 150.0 and speed > 900.0 and qual != "unknown" and pqual != "unknown"
    return {
        "current_location": current_location,
        "location_quality": qual,
        "previous_location": prev.location,
        "previous_quality": pqual,
        "distance_km": dist,
        "elapsed_hours": elapsed_hrs,
        "implied_speed_kmh": speed,
        "implausible_travel": implausible,
        "note": (
            f"Implied {speed:,.0f} km/h over {dist:,.0f} km in {elapsed_hrs:.2f}h ({prev.location} -> {current_location}); geography is advisory only."
            if implausible
            else f"Travel {dist:,.0f} km in {elapsed_hrs:.2f}h ({speed:,.0f} km/h)."
        ),
    }


def compute_customer_profile(
    db: Session,
    *,
    account_id: str,
    workspace_id: str,
    as_of_time: datetime,
    exclude_txn_id: int | None = None,
) -> dict[str, Any]:
    """F02: Past-only customer behavioral profile with cold-start confidence."""
    rows = db.scalars(
        select(Transaction)
        .where(
            Transaction.workspace_id == workspace_id,
            Transaction.name_orig == account_id,
            Transaction.created_at <= as_of_time,
        )
        .order_by(desc(Transaction.created_at), desc(Transaction.id))
        .limit(200)
    ).all()
    history = [r for r in rows if r.id != exclude_txn_id]
    n = len(history)
    if n == 0:
        return {
            "account_id": account_id,
            "history_size": 0,
            "confidence": "none",
            "velocity_10m": 0,
            "count_24h": 0,
            "typical_amount_7d": None,
            "typical_amount_30d": None,
            "usual_locations": [],
            "known_devices": [],
            "known_payees_count": 0,
        }

    t_ref = as_of_time.replace(tzinfo=UTC) if as_of_time.tzinfo is None else as_of_time
    c_10m = 0
    c_24h = 0
    amts_7d: list[float] = []
    amts_30d: list[float] = []
    locs: Counter[str] = Counter()
    devs: set[str] = set()
    payees: set[str] = set()

    for r in history:
        rt = r.event_time or r.created_at
        if rt.tzinfo is None:
            rt = rt.replace(tzinfo=UTC)
        delta = t_ref - rt
        if delta <= timedelta(minutes=10):
            c_10m += 1
        if delta <= timedelta(hours=24):
            c_24h += 1
        if delta <= timedelta(days=7):
            amts_7d.append(float(r.amount))
        if delta <= timedelta(days=30):
            amts_30d.append(float(r.amount))
        if r.location:
            locs[r.location] += 1
        if r.device_id:
            devs.add(r.device_id)
        payees.add(r.name_dest)

    confidence = "high" if n >= 10 else ("medium" if n >= 4 else "low")
    return {
        "account_id": account_id,
        "history_size": n,
        "confidence": confidence,
        "velocity_10m": c_10m,
        "count_24h": c_24h,
        "typical_amount_7d": round(sum(amts_7d) / len(amts_7d), 2) if amts_7d else None,
        "typical_amount_30d": round(sum(amts_30d) / len(amts_30d), 2) if amts_30d else None,
        "usual_locations": [loc for loc, _ in locs.most_common(5)],
        "known_devices": sorted(devs)[:10],
        "known_payees_count": len(payees),
    }


def compute_device_profile(
    db: Session,
    *,
    device_id: str | None,
    account_id: str,
    workspace_id: str,
) -> dict[str, Any]:
    """F07: Pseudonymous device intelligence within a single workspace."""
    if not device_id or not device_id.strip():
        return {
            "device_id": None,
            "known": False,
            "account_count": 0,
            "accounts": [],
            "is_shared_device": False,
            "first_seen": None,
            "last_seen": None,
            "tx_count": 0,
        }
    clean = device_id.strip()
    rows = db.scalars(
        select(Transaction)
        .where(Transaction.workspace_id == workspace_id, Transaction.device_id == clean)
        .order_by(Transaction.created_at.asc())
        .limit(200)
    ).all()
    if not rows:
        return {
            "device_id": clean,
            "known": False,
            "account_count": 0,
            "accounts": [],
            "is_shared_device": False,
            "first_seen": None,
            "last_seen": None,
            "tx_count": 0,
        }
    accounts = sorted({r.name_orig for r in rows})
    return {
        "device_id": clean,
        "known": account_id in accounts,
        "account_count": len(accounts),
        "accounts": accounts[:15],
        "is_shared_device": len(accounts) > 1,
        "first_seen": rows[0].created_at.isoformat() if rows[0].created_at else None,
        "last_seen": rows[-1].created_at.isoformat() if rows[-1].created_at else None,
        "tx_count": len(rows),
    }


def build_entity_network(
    db: Session,
    *,
    seed_account: str,
    workspace_id: str,
    visibility_filter: str | None = None,
    max_hops: int = 2,
    limit_edges: int = 80,
) -> dict[str, Any]:
    """F01: Bounded 1-hop / 2-hop directed transfer & device graph with fan-in/cash-out & cycle detection."""
    clean_seed = seed_account.strip()
    base_filters = [Transaction.workspace_id == workspace_id]
    if visibility_filter:
        base_filters.append(Transaction.visibility == visibility_filter)

    hop1_txns = db.scalars(
        select(Transaction)
        .where(*base_filters, or_(Transaction.name_orig == clean_seed, Transaction.name_dest == clean_seed))
        .order_by(desc(Transaction.created_at))
        .limit(limit_edges)
    ).all()

    seen_ids = {t.id for t in hop1_txns}
    all_txns = list(hop1_txns)

    if max_hops >= 2 and hop1_txns:
        frontier = sorted({t.name_orig for t in hop1_txns} | {t.name_dest for t in hop1_txns} - {clean_seed})[:25]
        if frontier:
            hop2_txns = db.scalars(
                select(Transaction)
                .where(
                    *base_filters,
                    or_(Transaction.name_orig.in_(frontier), Transaction.name_dest.in_(frontier)),
                )
                .order_by(desc(Transaction.created_at))
                .limit(limit_edges)
            ).all()
            for t in hop2_txns:
                if t.id not in seen_ids and len(all_txns) < limit_edges * 2:
                    seen_ids.add(t.id)
                    all_txns.append(t)

    nodes_map: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    incoming_by_node: dict[str, list[Transaction]] = defaultdict(list)
    outgoing_by_node: dict[str, list[Transaction]] = defaultdict(list)
    adj: dict[str, set[str]] = defaultdict(set)

    def ensure_node(nid: str, ntype: str) -> dict[str, Any]:
        if nid not in nodes_map:
            nodes_map[nid] = {
                "id": nid,
                "label": nid,
                "node_type": ntype,
                "is_seed": nid == clean_seed,
                "tx_count": 0,
                "flagged_count": 0,
                "total_in": 0.0,
                "total_out": 0.0,
            }
        return nodes_map[nid]

    for t in all_txns:
        orig_node = ensure_node(t.name_orig, "merchant" if t.name_orig.startswith("M") else "account")
        dest_node = ensure_node(t.name_dest, "merchant" if t.name_dest.startswith("M") else "account")
        orig_node["tx_count"] += 1
        dest_node["tx_count"] += 1
        orig_node["total_out"] = round(float(orig_node["total_out"]) + float(t.amount), 2)
        dest_node["total_in"] = round(float(dest_node["total_in"]) + float(t.amount), 2)
        if t.is_flagged:
            orig_node["flagged_count"] += 1
            dest_node["flagged_count"] += 1

        incoming_by_node[t.name_dest].append(t)
        outgoing_by_node[t.name_orig].append(t)
        adj[t.name_orig].add(t.name_dest)

        edges.append(
            {
                "id": f"tx-{t.id}",
                "source": t.name_orig,
                "target": t.name_dest,
                "txn_id": t.id,
                "txn_ref": t.txn_ref,
                "tx_type": t.tx_type,
                "amount": round(float(t.amount), 2),
                "is_flagged": t.is_flagged,
                "risk_level": t.risk_level,
                "timestamp": (t.event_time or t.created_at).isoformat() if (t.event_time or t.created_at) else None,
            }
        )

        if t.device_id:
            dev_node = ensure_node(f"DEV:{t.device_id}", "device")
            dev_node["tx_count"] += 1
            edges.append(
                {
                    "id": f"dev-{t.id}",
                    "source": t.name_orig,
                    "target": f"DEV:{t.device_id}",
                    "txn_id": t.id,
                    "txn_ref": t.txn_ref,
                    "tx_type": "DEVICE_USED",
                    "amount": 0.0,
                    "is_flagged": False,
                    "risk_level": "low",
                    "timestamp": (t.event_time or t.created_at).isoformat() if (t.event_time or t.created_at) else None,
                }
            )

    # Evidence-based pattern detection: rapid fan-in + cash-out, fan-out, and cycles
    alerts: list[dict[str, Any]] = []
    for node_id, inc_txns in incoming_by_node.items():
        senders = {t.name_orig for t in inc_txns}
        total_in = sum(float(t.amount) for t in inc_txns)
        cashouts = [t for t in outgoing_by_node.get(node_id, []) if t.tx_type in ("CASH_OUT", "TRANSFER")]
        total_cashout = sum(float(t.amount) for t in cashouts)

        if len(senders) >= 2 and total_in > 0 and cashouts:
            times = [(t.event_time or t.created_at) for t in inc_txns + cashouts if (t.event_time or t.created_at)]
            window_min = round((max(times) - min(times)).total_seconds() / 60.0, 1) if len(times) >= 2 else None
            withdrawn_pct = round((total_cashout / total_in) * 100.0, 1)
            if withdrawn_pct >= 70.0:
                alerts.append(
                    {
                        "pattern": "rapid_fan_in_cash_out",
                        "node": node_id,
                        "severity": "high" if withdrawn_pct >= 85.0 else "medium",
                        "sender_count": len(senders),
                        "total_incoming": round(total_in, 2),
                        "total_withdrawn": round(total_cashout, 2),
                        "withdrawn_pct": withdrawn_pct,
                        "window_minutes": window_min,
                        "summary": f"{len(senders)} senders routed ₹{total_in:,.0f} into {node_id} with {withdrawn_pct:.1f}% withdrawn via {len(cashouts)} cash-out/transfer(s)"
                        + (f" within {window_min} min." if window_min is not None else "."),
                    }
                )
        elif len(senders) >= 3 and not cashouts:
            alerts.append(
                {
                    "pattern": "high_fan_in_merchant_or_hub",
                    "node": node_id,
                    "severity": "info",
                    "sender_count": len(senders),
                    "total_incoming": round(total_in, 2),
                    "total_withdrawn": 0.0,
                    "withdrawn_pct": 0.0,
                    "window_minutes": None,
                    "summary": f"{node_id} received {len(inc_txns)} payments from {len(senders)} senders with no rapid cash-out drain (consistent with a normal merchant/hub).",
                }
            )

    for node_id, out_txns in outgoing_by_node.items():
        receivers = {t.name_dest for t in out_txns}
        if len(receivers) >= 3:
            alerts.append(
                {
                    "pattern": "fan_out",
                    "node": node_id,
                    "severity": "medium",
                    "receiver_count": len(receivers),
                    "total_outgoing": round(sum(float(t.amount) for t in out_txns), 2),
                    "summary": f"{node_id} dispersed funds to {len(receivers)} distinct destinations.",
                }
            )

    # Bounded 3-node / 2-node cycle check
    for u, nbrs in adj.items():
        for v in nbrs:
            if u in adj.get(v, set()):
                alerts.append(
                    {
                        "pattern": "circular_transfer",
                        "node": u,
                        "severity": "high",
                        "summary": f"Direct circular transfer loop detected between {u} and {v}.",
                    }
                )
                break

    return {
        "seed": clean_seed,
        "max_hops": max_hops,
        "nodes": list(nodes_map.values()),
        "edges": edges,
        "pattern_alerts": alerts,
    }


def generate_case_assistant_summary(
    db: Session,
    fraud_case: FraudCase,
    *,
    question: str | None = None,
) -> dict[str, Any]:
    """F03: Evidence-linked local investigation assistant (works without paid API keys)."""
    txn = fraud_case.transaction
    rules = txn.triggered_rules or []
    shap_items = txn.shap_explanation or []
    profile = compute_customer_profile(
        db,
        account_id=txn.name_orig,
        workspace_id=txn.workspace_id,
        as_of_time=txn.created_at,
        exclude_txn_id=txn.id,
    )
    network = build_entity_network(
        db,
        seed_account=txn.name_orig,
        workspace_id=txn.workspace_id,
        max_hops=2,
        limit_edges=40,
    )

    drivers = [f"{r.get('name')} (+{r.get('points')} pts; {txn.txn_ref})" for r in rules if int(r.get("points", 0)) > 0][:5]
    shap_pos = [f"{s.get('label')} (SHAP {s.get('impact'):+.3f}; {txn.txn_ref})" for s in shap_items if float(s.get("impact", 0)) > 0][:3]
    counter_ev = [f"{s.get('label')} reduces risk (SHAP {s.get('impact'):+.3f})" for s in shap_items if float(s.get("impact", 0)) < 0][:3]
    if (
        profile["history_size"] >= 4
        and profile["typical_amount_30d"]
        and txn.amount <= profile["typical_amount_30d"] * 1.5
    ):
        counter_ev.append(f"Amount ₹{txn.amount:,.0f} is near 30d typical ₹{profile['typical_amount_30d']:,.0f}")

    missing_info: list[str] = []
    if not txn.device_id:
        missing_info.append("Pseudonymous device_id was not supplied.")
    if txn.usual_amount is None and profile["typical_amount_30d"] is None:
        missing_info.append("Insufficient prior customer spend baseline (cold start).")
    if txn.scoring_mode == "pre_payment":
        missing_info.append("Post-payment ledger settlement balances are not yet observed.")

    suggested_steps = [
        f"Verify customer authorization for {txn.txn_ref} (₹{txn.amount:,.2f} {txn.tx_type}).",
        f"Inspect 2-hop entity network around {txn.name_orig} and destination {txn.name_dest}.",
        "Check whether destination account exhibits rapid fan-in followed by cash-out.",
    ]

    answer = None
    if question and question.strip():
        q_low = question.lower()
        if "network" in q_low or "ring" in q_low or "linked" in q_low:
            answer = (
                f"Network around {txn.name_orig} contains {len(network['nodes'])} nodes and {len(network['edges'])} edges "
                f"with {len(network['pattern_alerts'])} pattern alert(s)."
            )
        elif "shap" in q_low or "why" in q_low or "driver" in q_low:
            answer = f"Top drivers for {txn.txn_ref}: " + ("; ".join(drivers + shap_pos) or "No high-risk drivers.")
        else:
            answer = (
                f"Case {fraud_case.case_ref} ({txn.txn_ref}) scored {txn.combined_score:.1f}/100 ({txn.risk_level} risk, "
                f"mode={txn.scoring_mode}). Key evidence: {'; '.join(drivers[:3]) or 'baseline score'}."
            )

    return {
        "mode": "local_evidence_engine",
        "advisory_only": True,
        "case_ref": fraud_case.case_ref,
        "txn_ref": txn.txn_ref,
        "summary": (
            f"Transaction {txn.txn_ref} ({txn.tx_type} ₹{txn.amount:,.2f}) scored {txn.combined_score:.1f}/100 "
            f"({txn.risk_level.upper()} risk, ML {txn.ml_probability * 100:.1f}%, {len(rules)} rule hit(s))."
        ),
        "main_risk_drivers": drivers + shap_pos,
        "counter_evidence": counter_ev or ["No strong mitigating factors observed."],
        "missing_information": missing_info or ["All core PaySim and contextual signals present."],
        "network_alerts": network["pattern_alerts"],
        "suggested_steps": suggested_steps,
        "question_answer": answer,
    }
