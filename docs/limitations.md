# Limitations and troubleshooting

## Limitations
- Local, single-GPU testing; not a production load generator.
- Per-request energy in concurrent waves is an equal share, not a measurement.
- GPU sampling (250 ms benchmark, 1 s exporter) can miss short peaks.
- Chunk intervals are not necessarily token intervals.
- Failed requests are not written to CSV/JSON; check exporter counters.
- Server settings in metadata must be checked against the launch command.
- Goodput depends on the configured thresholds.
