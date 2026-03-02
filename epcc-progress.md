# EPCC Progress Log

## Session 4: 2026-02-25 — Cost Optimization Exploration

### Summary
Deep exploration of cost optimization opportunities for the PII Redaction Tool. Empirically measured Guardrails text unit pricing (1 text unit = 1000 chars), tested API limits (reliable up to 100-150K chars/call), discovered multi-content batching capability, and compared engine costs (Guardrails ~13x faster than Haiku, Kimi K2 Thinking times out at 300s).

### What Was Done
1. **Git housekeeping**: Synced fork with upstream, tagged `v2.1.0`, created `br-guardrails` branch to preserve current state
2. **Empirical Guardrails pricing analysis**: Tested text unit scaling from 100 to 170K chars
3. **API limit testing**: Found reliable max ~100-150K chars/call (intermittent failures above)
4. **Multi-content batching discovery**: `apply_guardrail()` accepts multiple content items in one call
5. **Engine comparison**: Guardrails vs Haiku vs Kimi K2 on same inputs
6. **Identified 8 cost inefficiencies** ranked by impact

### Key Findings
- **1 text unit = 1,000 characters** (ceiling) — cost is identical whether chunked or not
- **Kimi K2 Thinking (default LLM) times out** on 1.2K char input (>300s) — critical issue
- **Guardrails handles 100K+ chars/call** but current chunk size is only 3K
- **Multi-content batching**: can send all chunks in 1 API call
- **boto3 client created per call** — wasteful for multi-chunk files
- **All Guardrails units currently free** (free tier or promotional)

### Files Modified This Session
- `../EPCC_EXPLORE.md` — Cost optimization exploration report

### Current State
- Version: 2.1.0 (tagged)
- Tests: 69 passing
- Git: on `main` branch, synced with upstream, `br-guardrails` preserves current code
- Branch `br-guardrails`: snapshot of v2.1.0 guardrails implementation

### Handoff Notes
- Ready for: PLAN phase (cost optimization implementation plan)
- Top 3 optimizations: switch default LLM to Haiku, increase Guardrails chunk size, reuse boto3 client
- Blockers: None
- Follow-up: Exact Guardrails $/text-unit pricing not retrievable (dynamic AWS page)

## Session 3: 2026-02-25 — Excalidraw MCP Setup + Pending Diagram

### Summary
Completed code review of v2.1.0 changes, fixed `setup_guardrail.py` to support `--update` flag, added comprehensive "How It Works" ASCII flow diagrams to README, and configured Excalidraw MCP server for visual diagram generation.

### What Was Done
1. **Reviewed 14-file changeset** (+659/-67) covering:
   - Canonical language codes (`zh-hans`/`zh-hant`/`pt-br`) + alias normalization
   - Deterministic language detection (seed + script heuristics)
   - Guardrails operational controls (`--guardrails-error-mode`, `--discover-guardrail-by-name`)
   - Hardened regexes (Dutch BSN context guard, Spanish DNI+NIE)
   - `{AGE}` → `[AGE]` semantic fix
   - Removed hardcoded default guardrail ID
   - 69 tests all passing

2. **Fixed `setup_guardrail.py`** — added `--update` flag:
   - Calls `update_guardrail()` API to push config changes to existing guardrail
   - Publishes new version via `create_guardrail_version()`
   - Extracted `_sensitive_info_policy()` shared helper
   - Renamed `create_guardrail` → `create_or_update_guardrail`

3. **Updated README.md** — added `--update` to setup examples + explanation

4. **Updated CHANGELOG.md** — added guardrail update support entry

5. **Added "How It Works" section to README** with ASCII diagrams:
   - End-to-End Flow (one-time setup + runtime pipeline)
   - Engine Selection table
   - Error Handling decision tree

6. **Configured Excalidraw MCP** — created `.mcp.json` with `excalidraw-mcp-server`

### Pending: Next Session
- **Restart Claude Code** to pick up the new `.mcp.json` Excalidraw MCP server
- **Generate Excalidraw diagram** for the "How It Works" section as a proper visual diagram (SVG/PNG) to embed in README alongside or replacing the ASCII art
- **Optional**: Git commit all v2.1.0 changes

### Files Modified This Session
- `setup_guardrail.py` — added `--update` flag, `_update_guardrail()`, `_sensitive_info_policy()`
- `README.md` — added "How It Works" section with flow diagrams, `--update` in setup examples
- `CHANGELOG.md` — added guardrail update support entry
- `.mcp.json` — NEW: Excalidraw MCP server configuration

### Current State
- Version: 2.1.0
- Tests: 69 passing
- Git: uncommitted changes (all v2.1.0 work)
- Branch: main
- Excalidraw MCP: configured in `.mcp.json`, needs restart to activate

### Key Context for Resume
- The ASCII diagrams in README "How It Works" section (lines ~124-238) should be replaced or supplemented with an Excalidraw-generated visual diagram
- The diagram should show: one-time setup flow, runtime pipeline (language detection → chunking → routing → guardrails/LLM → tag remap → output), and the fallback error handling
- Export as SVG or PNG and reference from README with `![How It Works](docs/architecture.svg)` or similar
