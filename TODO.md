# Remaining work

- Revisit the test-only JSON replacement when HA and webrtc-models no longer require orjson, before the temporary fork's planned end of maintenance (2027-05-31).

- If a GitHub-native fork is required, move the recovery branch and prerelease into a repository created with GitHub’s Fork action.
- Perform the real-device matrix in TEST_REPORT.md on an isolated HA instance, including a packet capture when recreating the original air-conditioner failure.
- Compare the adapter with pyhems when updating the pinned dependency.
- Verify bound-address fallback on physical equipment after a DHCP address change.
