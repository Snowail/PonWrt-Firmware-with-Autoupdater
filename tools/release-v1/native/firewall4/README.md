# Graphite native firewall4 integration

`996-graphite-mwan-guard.patch` modifies the native firewall4 package at its original file path. `native-fw4.sha256` pins the exact upstream script before patching. Build the matching package and preserve its package ownership and firmware lock. `fw4 graphite-mwan-guard-version` must report `graphite-fw4-mwan-guard-v1`.

The managed dual-WAN controller synchronizes flowtable eligibility, route changes and firewall reload under its existing controller lock. Read-only firewall CLI operations retain normal behavior. Unsupported device profiles use native forwarding paths. Do not manually alter policy-owned flows or bypass the controller during managed dual-WAN operation.

Verification scripts: `tests/test-mwan-fw4-native.py` and `tests/test-multiwan-engine.py`. Native package and device QA are part of the [Graphite 1.0 release build](../../../../docs/build/GRAPHITE-1.0-NATIVE.md).
