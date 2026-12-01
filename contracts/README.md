# Cross-repository contracts

These schemas define the first shared metadata and event envelope for the 110we repository group.

## Component manifest

Every component integrated into `COXVBN-system` should publish a manifest validated against `component-manifest.schema.json`. Record the exact source repository/ref and distinguish planned, unverified, partial, and verified interfaces.

## Event envelope

Cross-component asynchronous events should use `event-envelope.schema.json`. Events must carry producer identity, schema version, correlation ID, and classification. Payloads must not contain passwords, API keys, private keys, session cookies, or other secret values.

## Transport mapping

- HTTP: versioned REST endpoints described by OpenAPI; use the manifest to register endpoint specifications.
- WebSocket: exchange the shared event envelope and define authentication, heartbeat, backpressure, and reconnect behavior in the transport-specific contract.
- CLI: document command, arguments, exit codes, timeout, and optional JSON output.
- Kernel ABI: version separately from user-space APIs; never infer ABI compatibility from matching names.
- Artifacts: record source ref, SHA-256, signature fingerprint where applicable, and build provenance.

## Compatibility policy

Breaking changes require a new major contract version or a documented migration window. Consumers must reject unsupported schema versions explicitly. No component is considered integrated until a contract test and an end-to-end test have evidence tied to a commit.

This is a foundation contract, not proof that adapters or runtime connections already exist.
