# HEMS Echonet Lite discovery and recovery

The recovery branch extends v0.9.3 using the shipped dependency `pyhems==0.9.2`. Home Assistant Core 2026.12.0 is the test target. The integration remains a single `echonet_lite` hub entry supporting the upstream entities and device classes.

- Discover nodes automatically over multicast and manually by IPv4 over UDP port 3610. Read EPC 0x83 and 0xD6 and initialize objects through the shared property-map path.
- Store the node identifier, last verified IP, latest successful communication time and original discovery method per config entry.
- Restore saved nodes after restart or reload. Recover unavailable objects by verified unicast, resume polling promptly and throttle multicast fallback.
- Add a diagnostic reconnect button for each device. It can be used while control entities are unavailable.
- Match moves by the identification number, retain the existing HA registrations and clear obsolete runtime routes.
- Provide English, Japanese and Simplified Chinese text for recovery controls and errors.
- Distribute a HACS-compatible prerelease and document isolated installation and rollback.

- Show the last verified and bound addresses on the device page. Allow saving or clearing a fallback without changing automatic discovery.
