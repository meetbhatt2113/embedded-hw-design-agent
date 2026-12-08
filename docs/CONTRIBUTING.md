# Contributing to the hardware agent

Anyone on the team can improve the checks, the generators or the agents. Keep these rules so everyone's setup
keeps working.

## Ground rules
1. **Sources only.** Edit `hwtool/`, `hw.py`, `.claude/agents/`, `.claude/skills/`. Never edit `plugin/`: it is
   generated.
2. **Tests must pass** before you push: `python -m unittest discover -s tests -v`.
3. **Rebuild the plugin** after any change to the sources: `python tools/build_plugin.py`. A test fails if you
   forget (`TestPackaging.test_plugin_is_up_to_date`).
4. **Standard library only** in `hwtool/` (no pip dependencies), Python 3.10+, Windows/macOS/Linux.
5. **Never guess IC pin numbers** in specs or examples; record the datasheet URL in the `datasheet` field.

## Adding a check
- Rule IDs: `S0xx` schematic, `P0xx` PCB, `X0xx` schematic vs PCB, `B0xx` BOM.
- Put it in `hwtool/checks/schematic.py`, `pcb.py` or `cross.py`. Every finding needs a problem, why it matters,
  and a concrete fix.
- Add a test in `tests/test_hwtool.py`: a design where it must fire, and one where it must not.
- Run it on the examples to make sure it doesn't add noise to clean designs:
  `hwtool review examples/esp32_sensor/output` should stay at 0 errors.

## The parts library (`parts/library.json`)
- `hwtool parts import <spec.json>` adds a design's parts as **unverified**.
- A part becomes trustworthy only when a named engineer has checked pin numbers, pin functions and footprint
  against the datasheet: `hwtool parts approve <MPN> --by "<name>"` (records who and when). Add `ratings`
  (`v_max`, `i_max`, `p_max`) and `second_source` while you are there.
- Mark parts `nrnd`, `eol` or `banned` (with a `notes` reason) instead of deleting them, so old designs get flagged.

## Datasheet pin maps (`datasheets/pinmaps/`)
- One JSON per part: `mpn`, `aliases` (ordering codes), `package`, `datasheet` URL and revision, `source` (page and
  table), `pins`, `ratings`, `extracted_by`, `checked_by`. Agents may write them; only a person fills `checked_by`.
- When a pin map is checked, copy the pins into the parts library entry and approve the part.

## The reviewer benchmark (`bench/`)
- Every bug that escaped to a real board should become a case: `bench/<name>/expect.json` plus the design
  files (or a path to them), with `must_find` describing the finding that would have caught it.
- `hwtool bench` must stay at 100 % detection and 0 unexpected findings; CI runs it. If a new check adds noise to
  a clean case, fix the check (or justify an `allow` entry).

## The knowledge base (`knowledge/`)
- One topic per file (a part family, an interface or a layout subject). Header `<!-- kb {...} -->` with
  `topic`, `applies_to` (regex matched against part values, MPNs, footprints and net names) and `sources`
  (id, title, url, retrieved date, `verified`). Rules are bullets `- [S|L|P] text (src: ID sec. ...)`.
- A rule only counts as verified when someone read it in the cited document. Otherwise write `(unverified)`.
  `hwtool kb lint` (run in tests and CI) refuses rules without a source and unmarked rules from unverified
  sources. Fix unverified rules by reading the document, then remove the marker.
- Datasheets and standards come first, vendor app notes and reference designs second, forums never count as a
  source. Paywalled standards: cite the clause and keep the rule `(unverified)` until checked against the
  company copy.

## Lessons learned
Every bug found on a built board: `hwtool lesson add ...` (title, board + rev, symptom, cause, fix, keywords,
rule id if a check catches it). Then complete the generated `bench/lesson_*` case (design files + `must_find`,
remove `todo`) and, if no check catches it yet, add one.

## Circuit blocks (`blocks/`)
`hwtool blocks extract <spec> --block "<title>" --name <name>` saves a block as `draft`. Only mark it proven
(`hwtool blocks prove <name> --board ... --rev ... --by ...`) after the board was built and that block was
tested; the record is kept in `proven_on`. Add the knowledge topics and datasheets it follows to `sources`.

## Waivers and sign-off
- Accepting a finding is a recorded decision: `hwtool waive <folder> --rule ... --reason ... --by ...`. Never
  waive to make CI green without a real reason; reviewers check the "Waived findings" table.

## Changing the schematic or PDF generators
- The generated schematic must read back to exactly the spec's netlist; `TestGenerateRoundTrip` and
  `TestSchematicDrawing.test_multi_sheet_round_trip` check this. Look at the PDFs too: `hwtool generate` on
  `examples/esp32_sensor/spec.json` (one sheet) and on a large design (several sheets).

## Changing agents or skills
- Keep the `<!-- engine --> ... <!-- /engine -->` block at the top of every agent and skill. The plugin build
  swaps it for the plugin's own engine instructions.
- Write commands as `hwtool <command>`, never `python -m hwtool`; a test enforces this.
- Paths like `designs/<project>/` are relative to the user's working folder, so they work in this repo and in
  other projects using the plugin.

## CI
`.github/workflows/hw-ci.yml` (GitHub) and `.gitlab-ci.yml` (GitLab) run the tests, the plugin sync check, the
benchmark, and `tools/review_changed.py`, which reviews every `designs/<project>` folder the change touches and
fails on unwaived errors. Reports are uploaded as the `design-reviews` artifact. Unrouted boards fail P006 by
design: waive it with a reason while the layout is in progress.

## Recommended Claude Code permissions
To avoid a permission prompt for every engine run, each engineer can add this to their own
`.claude/settings.local.json` in this repo (or to `~/.claude/settings.json` for the plugin). The team can also
agree to commit it as `.claude/settings.json`:
```json
{
  "permissions": {
    "allow": [
      "Bash(hwtool:*)",
      "Bash(python hw.py:*)",
      "Bash(python -m unittest:*)",
      "Bash(python tools/build_plugin.py:*)",
      "Bash(python tools/review_changed.py:*)"
    ]
  }
}
```

## Releasing a new version
1. Bump `__version__` in `hwtool/__init__.py` (semantic versioning: new checks/features = minor, fixes = patch).
2. Add an entry to `CHANGELOG.md`.
3. `python tools/build_plugin.py` (copies the version into the plugin and marketplace manifests).
4. Run the tests, then commit and push. Engineers update with `git pull` (Option A) or
   `/plugin marketplace update hw-tools` (Option B).
