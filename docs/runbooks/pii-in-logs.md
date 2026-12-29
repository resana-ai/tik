# PII in logs

**Alert:** the daily `pii-scan` job found a national-code, mobile or card pattern in logs or errors.

1. **Contain.** Find the source line from the scan output (service, route, trace id). Deploy a fix that removes the value or masks it with `tik_common.logs`.
2. **Assess.** Which log store received it, for how long, who can read it. Treat as a data incident if it left the cluster.
3. **Purge.** Ask the log platform to delete the affected streams; re-run the scan to confirm.
4. **Prevent.** Add a test that fails when the line logs the value (`packages/py-common/tests/test_logs.py` has the pattern), and review neighbouring code.
5. **Report** to the data protection contact and Core's incident channel if a person's data was exposed.
