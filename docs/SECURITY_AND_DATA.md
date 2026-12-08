# Design data and confidentiality

Schematics, boards and BOMs are company-confidential. Know where they go.

## What stays on your computer
- **hwtool** (the engine) runs locally. Reviews, generation, PDFs, Gerbers, pin checks and benchmarks read
  and write local files only.
- **Downloads hwtool makes**: KiCad footprint and symbol *library* files from gitlab.com/kicad (requests name
  only the library file, e.g. `RF_Module.kicad_sym`), and nothing else, unless you opt in below.
- **Opt-in only**: `hwtool bom-check --online` sends **manufacturer part numbers** (no design data) to the Mouser
  API, using your `MOUSER_API_KEY`.

## What Claude sees
Inside Claude Code, the agents read your design files and send their contents to Anthropic's API to reason
about them, as for any file you open with Claude. Before using it on company designs:
1. Get your company's approval for using Claude with design data (check its AI/IT policy and your Claude plan's
   data-handling terms, e.g. commercial/enterprise terms with no training on your data).
2. Don't use designs covered by a customer NDA or export control unless that approval explicitly covers them.
3. The agents may use web search and web fetch to read **public datasheets**. They should never paste your
   design into a web tool or upload it anywhere; say so if you see one try.

## Good practice
- Keep design repositories private; review access when people leave.
- Don't put API keys (e.g. `MOUSER_API_KEY`) in files that get committed; use environment variables or a local
  `.env` that `.gitignore` excludes.
- Generated Gerbers and BOMs are as sensitive as the design: share them only with your fab/assembler.
