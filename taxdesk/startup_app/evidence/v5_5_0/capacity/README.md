# Capacity probe reports (starter profile), 5.5.0

Produced by `startup_app/tools/load_probe.py`: standard library only, loopback only, it starts its own server with synthetic
accounts in a throw-away directory. Machine: 2 vCPU Intel Xeon 2.10 GHz, 8 GB RAM, a shared virtual machine; the load generator
runs on the same machine. No TLS, no Nginx, no MySQL. Every report carries `claims` with `capacity_for_100000_users: false`,
`production_capacity: false`, `security_test: false` and `tax_approval: false`. Read `../../../CAPACITY_BASELINE.md` for what the
numbers mean and what they do not.

| File | What it is |
|---|---|
| `5_5_0_final_jar_default_heap.json` | The shipped 5.5.0 JAR (`37ce6c3f…`), default heap, 22 Nov: load, store growth and ceilings, including the four request-limit scenarios. The tables in `CAPACITY_BASELINE.md` are this file. |
| `5_5_0_final_jar_growth_heap256.json` | The same JAR, store-growth step only, with `-Xmx256m` (the heap the cloud service unit uses). |
| `5_5_0_final_jar_request_limit_scenarios.json` | The same JAR, the four request-limit scenarios alone (`--only request_limits`): 2,300 and 9,000 distinct addresses, 75 addresses × 30 invalid user names, 2,700 receipt checks, each on a fresh server. |
| `5_4_0_jar_request_limit_scenarios_22_nov.json` | The **previous** 5.4.0 JAR (`e55481b2…`), the same four scenarios with the same probe: what they gave before the fix. The probe takes `application_version` and `jar` from the JAR's file name, and the 5.4.0 JAR was run under the 5.5.0 file name in a scratch copy of the project, so those two fields say `5.5.0`. The SHA-256 (`e55481b2…`) is the truth. |
| `paired_ab_5_4_0_vs_5_5_0.json` | Twelve runs on the same machine: 5.4.0 and 5.5.0 alternating, three rounds with 5.4.0 first and three with 5.5.0 first, plus the medians over all six runs of each JAR. Sign-up and sign-in CPU and static-file throughput. |

Reports of earlier releases are in `../../v5_4_0/capacity/` and `../../v5_3_1/capacity/` and are kept for history. Those reports
(and the earlier 5.5.0 attempts, not kept) have a cosmetic fault: `environment.java` holds the JVM's first output line
(`Picked up JAVA_TOOL_OPTIONS: …`) instead of the Java version, because the shell had that variable set. The probe now skips such
lines; the reports in this folder were made after that fix.

Each request-limit scenario was run twice on the 5.4.0 JAR and three times on the 5.5.0 JAR (twice standalone and once inside the
full probe) with identical counts; only the seconds differ. The files kept here are the later standalone run on each JAR and the
full probe.

How to read the numbers. A shared virtual machine moves from run to run and from day to day. On 22 November the machine was 15 to
25 % faster than on 18 November on paths that 5.5.0 does not touch (PBKDF2 sign-up: 181 ms of CPU on 22 Nov, 220 ms on 18 Nov), so
do not compare the 22 November tables with the 18 November ones for speed. Compare only inside the paired file: there the medians
over six runs are 193.7 ms (5.4.0) against 198.4 ms (5.5.0) of CPU for a sign-up (+2.5 %; higher for 5.5.0 in 5 of the 6 pairs, a
difference I could not attribute and cannot separate from noise), 176.3 against 178.5 ms for a sign-in one at a time, 170.5
against 171.0 ms with four at a time, and a static-file throughput with 16 clients of 3,099 against 3,029 requests/s (keep-alive)
and 2,324 against 2,315 (connection per request). Use CPU per request rather than latency when the load saturates a core.
