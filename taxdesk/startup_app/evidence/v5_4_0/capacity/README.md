# Capacity probe reports (starter profile), 5.4.0

Produced by `startup_app/tools/load_probe.py`: standard library only, loopback only, it starts its own server with synthetic
accounts in a throw-away directory. Machine: 2 vCPU Intel Xeon 2.10 GHz, 8 GB RAM, a shared virtual machine; the load generator
runs on the same machine. No TLS, no Nginx, no MySQL. Every report carries `claims` with `capacity_for_100000_users: false`,
`production_capacity: false`, `security_test: false` and `tax_approval: false`. Read `../../../CAPACITY_BASELINE.md` for what the
numbers mean and what they do not.

| File | What it is |
|---|---|
| `5_4_0_final_jar_default_heap.json` | The shipped 5.4.0 JAR (`e55481b2…`), default heap, 18 Nov: load, store growth and ceilings, including the three new scenarios `anonymous_crowd`, `signed_in_fill` and `request_limit_table`. The tables in `CAPACITY_BASELINE.md` are this file. |
| `5_4_0_final_jar_growth_heap256.json` | The same JAR, store-growth step only, with `-Xmx256m` (the heap the cloud service unit uses). |
| `5_3_1_jar_new_ceilings_18_nov.json` | The **previous** 5.3.1 JAR (`e9c9ef81…`), ceilings only, run on 18 Nov with the same probe: what the three new scenarios gave before the fix. The probe takes `application_version` and `jar` from the JAR's file name, and the 5.3.1 JAR was run under the 5.4.0 file name in a scratch copy of the project, so those two fields say `5.4.0`. The SHA-256 (`e9c9ef81…`) is the truth. |
| `5_3_1_veteran_check_replay.txt` | Why that file shows `signed_in_person_from_before_the_crowd_still_works: false`: the person was refused with 429 `REQUEST_LIMIT` (the request-limit table was full), not dropped. Three replays and the script. |
| `paired_ab_5_3_1_vs_5_4_0.json` | Twelve runs on the same machine: 5.3.1 and 5.4.0 alternating, three rounds with 5.3.1 first and three with 5.4.0 first, plus the medians over all six runs of each JAR. Sign-up and sign-in CPU and static-file throughput. |

Reports of earlier releases are in `../../v5_3_1/capacity/` and are kept for history.

How to read the numbers. A shared virtual machine moves from run to run and from day to day. On 18 November the machine was
15 to 25 % slower than on 15 November on paths that 5.4.0 does not touch (PBKDF2 sign-up: 181 ms of CPU on 15 Nov, 220 ms on
18 Nov), so do not compare the 18 November table with the 15 November table for speed. Compare only inside the paired file: there
sign-up CPU is 230.7 ms (5.3.1) against 231.5 ms (5.4.0), sign-in 206.9 against 203.4 ms (one at a time) and 209.2 against
204.5 ms (four at a time), and the static-file throughput of 5.4.0 is lower by 8 % (keep-alive) and 2.5 % (connection per
request) on a path that the change never runs. The gap changed with the run order (7 % when 5.3.1 ran first, 2 % when 5.4.0 ran
first), which points to machine drift rather than to the build; with three runs per order that is an indication, not a proof.
Use CPU per request rather than latency when the load saturates a core.
