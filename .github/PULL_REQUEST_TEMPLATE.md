## What changed
<!-- design / check / generator / agent / knowledge -->

## Checklist
- [ ] `python -m unittest discover -s tests -v` passes
- [ ] `python tools/build_plugin.py` run (plugin in sync)
- [ ] `python hw.py bench` passes and `python hw.py kb lint` is clean
- [ ] New checks have a test and a rule ID (S0xx / P0xx / X0xx / B0xx)
- [ ] IC pin numbers taken from datasheets (URL in the spec `datasheet` field)
- [ ] CHANGELOG.md updated (and `__version__` for a release)
