"""Capacity model on paper (S1). Pure functions plus a report. Every input is a TARGET or an ASSUMPTION unless a MEASURED value
says otherwise, and every measurement here is NOT_REPRESENTATIVE of the target VM. Usage: python3 -I app/tools/capacity_model.py"""
import json, math, pathlib, sys

APP = pathlib.Path(__file__).resolve().parent.parent


def _num(x, name, positive=True):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValueError("%s must be a finite number" % name)
    if positive and x <= 0:
        raise ValueError("%s must be > 0" % name)
    if not positive and x < 0:
        raise ValueError("%s must be >= 0" % name)
    return float(x)  # not money: capacity/latency model scalar


def little_residence_ms(n, service_ms, servers):
    """Closed loop, zero think time, FIFO admission: R = max(S, N*S/c)."""
    n, s, c = _num(n, "n"), _num(service_ms, "service_ms"), _num(servers, "servers")
    return max(s, n * s / c)


def max_service_ms(target_ms, n, servers, tail_factor=1.0):  # not money: latency tail factor
    """Largest per-request service time that keeps the closed-loop p95 under target, with p95 = tail_factor * mean."""
    t, n, c, tf = _num(target_ms, "target_ms"), _num(n, "n"), _num(servers, "servers"), _num(tail_factor, "tail_factor")
    return t / tf if n <= c else t * c / (n * tf)


def session_rps(n_sessions, think_s, response_s):
    """Open loop: every session issues one request per (think + response) seconds."""
    return _num(n_sessions, "n_sessions") / (_num(think_s, "think_s", False) + _num(response_s, "response_s", False))


def peak_rps(n_sessions, think_s, response_s, peak_factor):
    return session_rps(n_sessions, think_s, response_s) * _num(peak_factor, "peak_factor")


def db_size_gib(users, per_user_kib, index_factor):
    return _num(users, "users", False) * _num(per_user_kib, "per_user_kib") * _num(index_factor, "index_factor") / 1024.0 / 1024.0  # not money: KiB to GiB


def retained_db_gib(users, active_fraction, seasons_kept, per_user_kib, index_factor):
    return db_size_gib(users * _num(active_fraction, "active_fraction") * _num(seasons_kept, "seasons_kept"), per_user_kib, index_factor)


def memory_total_gib(components):
    return sum(_num(v, k) for k, v in components.items())


def memory_headroom_gib(total_ram_gib, components):
    return _num(total_ram_gib, "total_ram_gib") - memory_total_gib(components)


def pbkdf2_cost_ms(iterations, us_per_iteration):
    return _num(iterations, "iterations") * _num(us_per_iteration, "us_per_iteration") / 1000.0  # not money: us to ms


def login_capacity_per_s(slots, cost_ms):
    return _num(slots, "slots") * 1000.0 / _num(cost_ms, "cost_ms")  # not money: ms to seconds


def pool_size(rps, db_ms, safety, min_pool):
    return max(int(_num(min_pool, "min_pool")), math.ceil(_num(rps, "rps") * _num(db_ms, "db_ms") / 1000.0 * _num(safety, "safety")))  # not money: ms to seconds


def queue_wait_ms(queue_max, service_ms, servers):
    """Worst wait of a request that joins a full bounded queue."""
    return _num(queue_max, "queue_max") * _num(service_ms, "service_ms") / _num(servers, "servers")


def policy(p, pid):
    for e in p["product_policy"]:
        if e["id"] == pid:
            return e["value"]
    raise KeyError(pid)


def legal(p, pid):
    for e in p["legal_parameters"]:
        if e["id"] == pid:
            return e
    raise KeyError(pid)


def report(p=None, bench=None):
    p = p or json.loads((APP / "config" / "params.json").read_text(encoding="utf-8"))
    a = p["capacity_assumptions"]
    n, c, target, tail, s = a["target_concurrent_sessions"], a["vm_ocpu"], a["target_p95_compute_ms"], a["tail_factor"], a["design_service_ms"]
    per_user = sum(a["per_user_kib"].values())
    rps_avg = session_rps(n, a["think_time_s"], a["response_s_assumed"])
    rps_peak = rps_avg * a["peak_factor"]
    r = {
        "per_user_kib": per_user,
        "db_all_users_active_gib": db_size_gib(a["target_registered_users"], per_user, a["index_overhead_factor"]),
        "db_half_active_gib": retained_db_gib(a["target_registered_users"], a["active_fraction_per_season"], 1, per_user, a["index_overhead_factor"]),
        "db_retained_default_gib": retained_db_gib(a["target_registered_users"], a["active_fraction_per_season"], legal(p, "retention.client_working_papers_years")["value"], per_user, a["index_overhead_factor"]),
        "db_retained_alt_gib": retained_db_gib(a["target_registered_users"], a["active_fraction_per_season"], legal(p, "retention.client_working_papers_years")["alternative_value"], per_user, a["index_overhead_factor"]),
        "memory_total_gib": memory_total_gib(a["memory_gib"]),
        "memory_headroom_gib": memory_headroom_gib(a["vm_ram_gib"], a["memory_gib"]),
        "rps_avg": rps_avg, "rps_peak": rps_peak, "compute_rps_peak": rps_peak * a["compute_fraction_of_requests"],
        "closed_loop_residence_ms": little_residence_ms(n, s, c),
        "closed_loop_p95_ms": little_residence_ms(n, s, c) * tail,
        "max_service_ms": max_service_ms(target, n, c, tail),
        "queue_worst_wait_ms": queue_wait_ms(policy(p, "compute.queue_max"), max_service_ms(target, n, c, tail), policy(p, "compute.max_concurrency")),
        "pbkdf2_cost_ms_assumed": pbkdf2_cost_ms(policy(p, "auth.pbkdf2.iterations"), a["pbkdf2_us_per_iteration_assumed"]),
        "login_capacity_per_s": login_capacity_per_s(policy(p, "auth.hash_concurrency"), pbkdf2_cost_ms(policy(p, "auth.pbkdf2.iterations"), a["pbkdf2_us_per_iteration_assumed"])),
        "login_peak_arrival_per_s": rps_peak * a["login_fraction_of_requests"],
        "db_pool_needed": pool_size(rps_peak, a["db_ms_per_request"], a["db_pool_safety"], a["db_pool_min"]),
    }
    r["memory_headroom_pct"] = 100.0 * r["memory_headroom_gib"] / a["vm_ram_gib"]  # not money: RAM percentage
    r["doc_tokens"] = [
        "%.2f GiB" % r["db_all_users_active_gib"], "%.2f GiB" % r["db_half_active_gib"], "%.2f GiB" % r["db_retained_default_gib"],
        "%.2f GiB" % r["db_retained_alt_gib"], "%.1f GiB" % r["memory_total_gib"], "%.1f GiB" % r["memory_headroom_gib"],
        "%.1f ms" % r["closed_loop_residence_ms"], "%.1f ms" % r["max_service_ms"], "%.1f req/s" % r["rps_peak"],
        "%.1f ms" % r["pbkdf2_cost_ms_assumed"], "%.2f logins/s" % r["login_capacity_per_s"],
    ]
    return r


if __name__ == "__main__":
    for k, v in report().items():
        if k != "doc_tokens":
            print("%-28s %s" % (k, round(v, 4) if isinstance(v, float) else v))
