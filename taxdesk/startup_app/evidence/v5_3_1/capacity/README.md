# Capacity probe reports (starter profile)

> Superseded by `../../v5_4_0/capacity/` (the 5.4.0 JAR and the new session scenarios); kept for history. The speed numbers of
> 15 November and 18 November must not be compared: the machine was 15 to 25 % slower on 18 November.

Produced by `startup_app/tools/load_probe.py`: standard library only, loopback only, it starts its own server with synthetic
accounts in a throw-away directory. Machine: 2 vCPU Intel Xeon 2.10 GHz, 8 GB RAM, a shared virtual machine; the load generator
runs on the same machine. No TLS, no Nginx, no MySQL. Every report carries `claims` with `capacity_for_100000_users: false`,
`production_capacity: false`, `security_test: false` and `tax_approval: false`. Read `../../../CAPACITY_BASELINE.md` for what the
numbers mean and what they do not.

| File | What it is |
|---|---|
| `5_3_1_final_jar_default_heap.json` | The shipped 5.3.1 JAR (`e9c9ef81…`), default heap, 15 Nov: load, store growth and ceilings. The table in `CAPACITY_BASELINE.md` is this file. |
| `5_3_1_final_jar_growth_heap256.json` | The same JAR, store-growth step only, with `-Xmx256m` (the heap the cloud service unit uses). |
| `5_3_1_earlier_build_full.json` | An earlier build of the same 5.3.1 sources (`94c07ada…`; two builds of the same sources are not byte-identical), 14 Nov, full run. |
| `5_3_1_earlier_build_growth_repeat.json`, `5_3_1_earlier_build_growth_heap256.json` | The same earlier build: a repeat of the store-growth step and the `-Xmx256m` run. The repeat shows the run-to-run spread. |
| `5_3_0_full_14_nov.json` | 5.3.0 (`407f8329…`), 14 Nov, full run, the reference before the fix. The machine image differs from the later runs (kernel build string). |
| `5_3_0_ceilings_15_nov.json` | 5.3.0, 15 Nov, ceilings only, with the final probe; it includes the "one visitor behind the proxy" scenario that the first 5.3.0 run did not have. |
| `paired_1_5_3_0_growth.json` … `paired_4_5_3_1_growth.json` | The store-growth step run in turn on 5.3.0, 5.3.1, 5.3.0, 5.3.1 on the same machine within a few minutes. They show that 5.3.0 and 5.3.1 do not differ beyond run-to-run noise. |

Numbers on a shared virtual machine move a lot (the same save at 600 cases took 173 to 852 ms in eight runs); compare only
within the paired files, and use CPU per request rather than latency when the load saturates a core.
