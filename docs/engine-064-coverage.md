# Engine 0.6.4 scenario coverage

All conditions below are synthetic generator stimuli, not observed faults or verified vehicle health. Names are canonical lower-case CLI equivalents of the required ENGINE_* IDs. Existing generator and five communication scenarios are reused. Time parameter in encode_frame is deterministic; server clock uses monotonic elapsed time. Values below are candidate-layout expectations, not proof of VDIAG29 mapping. Unfilled fields are not validated. Actual Android decoding/BT SPP integration remains pending.

| Scenario | Input / expected response | Candidate decode or boundary | Expected finding / forbidden inference | Recovery |
|---|---|---|---|---|
| engine_healthy_idle | 21AA positive, RPM near 920 | finite RPM; no verified health | information only; never NORMAL engine verdict | normal polling |
| engine_cold_start | 21AA at 0/6/9 s | 0/230/950 RPM; no idle inference during start | observation; no start-failure diagnosis | normal polling; independent voltage guard |
| engine_warmup | 21A9 at 0/310 s | synthetic 20/82 C | describe curve; no thermostat diagnosis | normal |
| engine_injector_imbalance | 21B4 signed corrections -2/-1/+4/-1 | candidate hundredths, sum zero | information; no injector failure | normal |
| engine_cylinder_3_positive_correction | 21B4 signed -0.5/-0.5/+1.5/-0.5 | positive C3 | no failure from sign | normal |
| engine_pilot_injection_active | 21B1 nonzero duration | status unenumerated, raw 0xFFFF | UNKNOWN status, no active assertion | normal |
| engine_pilot_injection_disabled | 21B1 zero duration | zero is not proof of disabled state | UNKNOWN, no malfunction inference | normal |
| engine_rail_pressure_undershoot | 21B2 actual target minus 50000 hPa | signed error negative, target nonzero | descriptive only; no pump diagnosis | normal |
| engine_rail_pressure_overshoot | 21B2 actual target plus 60000 hPa | signed error positive | descriptive only; no regulator diagnosis | normal |
| engine_boost_deviation | 21B0 actual 850 vs target 1030 hPa | deviation negative | no turbo failure diagnosis | normal |
| engine_egr_deviation | 21B3 synthetic 2.2 vs 1.3 V | sensor voltage, not opening percentage | no stuck-valve verdict | normal |
| engine_sync_lost | 21AA raw sync 0 during first 10 s of 30 s phase | status remains provisional | no verified synchronization loss | generator returns to nominal raw status |
| engine_low_battery_voltage | ATRV 11.0 V | below existing 11.5 V capture guard | recording interruption, not battery failure | scanner stops; no override |
| engine_communication_lost | positive identity then repeated NO DATA | no valid sample | communication lost, no component diagnosis | bounded attempts then stop |
| engine_communication_recovery | NO DATA until second initialization | positive after reinit | gap retained; no fabricated continuity | bounded reinit |
| engine_invalid_mapping | identity VDIAG 35 | reference VDIAG29 mismatch | reject identity; no verified data | no blind reads |
| engine_unsupported_parameter | 21B1 returns 7F 21 31 | unsupported request | UNKNOWN/insufficient, not zero | other reads continue |
| engine_before_repair | imbalance generator | candidate full-session statistics | no causal diagnosis | normal |
| engine_after_repair | nominal idle generator | separate session; no verified joint context | no repair-success delta under current mapping | normal |

Existing tests cover legacy ABS/climate/OBD and transport, newly added tests enumerate all 19 endpoints and distinct raw stimuli. App-side false-positive and historical comparison tests are separate from host emulator tests. No end-to-end decoded fixture comparison, actual Bluetooth endpoint or physical test is claimed.
