---
id: system.envelope
part: system
stage: envelope
status: experimental
track: core
owner: codex
inputs: [hangar map, installation, measurements]
outputs: [envelope]
depends_on: [system.envelope.carve]
spec: ../../../../docs/design.md#stages-pass-1
serves: [ENV, ENV.RUN, ENV.RUN.sum, ENV.RUN.reg]
tests: []
---
# Envelope

Up: [system](../README.md) · Spec: [design § Stages](../../../../docs/design.md#stages-pass-1)

**Purpose.** Given only the measurements, where could the object be?

| Child | Method |
|---|---|
| [carve](carve/README.md) | Conservative silhouette carve with map-aware evidence |
