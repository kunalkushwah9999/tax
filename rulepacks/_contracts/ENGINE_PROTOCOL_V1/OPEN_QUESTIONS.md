# ENGINE_PROTOCOL_V1 Open Questions

- **OQ-EP-01:** Should `max_frame_bytes` (`1048576` = 1 MiB per ADR-013) be bumped (e.g. to 2 MiB or 4 MiB) if a full ITR-3 return with large workings hits >1 MiB when `include_workings=true`? Parameterized cleanly in `engine_protocol.schema.json` (`x-parameters.max_frame_bytes`).
- **OQ-EP-02:** Exact worker startup flags (`PR_SET_PDEATHSIG` on Linux, `RLIMIT_AS` 512 MiB, unprivileged UID) belong to the S4/S5 Java supervisor on the target Linux VM (`Windows` dev sandbox tests pipe framing cleanly without POSIX `resource` limits).
