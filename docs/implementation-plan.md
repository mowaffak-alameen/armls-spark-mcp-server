# Implementation Plan

This plan describes the remaining work to move the proof-of-approach from credential-safe demo mode to a live ARMLS Spark/FlexMLS integration for internal brokerage use.

## Phase 1: Proof-Of-Approach Baseline

Status: implemented in this repository.

- Python package with FastMCP server entrypoint.
- Streamable HTTP MCP endpoint at `/mcp`.
- Legacy SSE compatibility endpoint at `/sse`.
- Health and readiness endpoints.
- Environment-driven configuration.
- Optional bearer-token protection for MCP clients that support custom headers.
- Live Spark client abstraction with session/signature helpers.
- Mock Spark backend for demos without credentials.
- Initial MCP tools for listing search, listing lookup, comparable sales, market statistics, trends, and open houses.
- Focused automated tests.
- Railway/Render-compatible process shape.

## Phase 2: Live Credential Validation

Requires client-provided ARMLS/Spark credentials and permission to test the target endpoints.

1. Set `SPARK_MOCK_MODE=false`.
2. Configure `SPARK_API_KEY`, `SPARK_API_SECRET`, and deployment secrets.
3. Confirm session creation against the Spark API.
4. Verify the client's access to:
   - Listings.
   - Closed sales.
   - Nearby listing search.
   - Market statistics.
   - Open house data.
5. Record endpoint or permission gaps for client review.

Deliverable: a short validation note listing confirmed endpoints, blocked endpoints, and any credential/license issues.

## Phase 3: ARMLS Field Mapping

Use live Spark metadata and sample responses to confirm field names and values.

Fields to verify:

- Listing status field and allowed values.
- MLS number / public listing ID field.
- Listing key / resource ID behavior.
- City and postal code search fields.
- Property type and subtype codes.
- List price, close price, close date, list date.
- DOM and cumulative DOM fields.
- Address fields and whether `UnparsedAddress` is searchable.
- Latitude/longitude availability.
- Open house fields or related resource expansion.

Deliverable: a field mapping table added to client-facing documentation.

## Phase 4: Tool Hardening

Update tool implementations based on verified metadata.

- Replace provisional field names where ARMLS uses different searchable fields.
- Tune comparable-sale filters for property type, status, close date, and radius.
- Decide whether address resolution should use MLS data only or a licensed geocoder.
- Add explicit field allowlists per tool.
- Improve error messages for permission, missing field, and empty result cases.
- Add tests for each finalized query pattern.

Deliverable: live-compatible MCP tools with documented assumptions.

## Phase 5: Security And Deployment Readiness

Prepare the hosted service for private team usage.

- Confirm the target Claude connector authentication path before production.
- Use OAuth-compatible connector auth if Claude.ai hosted connectors are the target client.
- Use `MCP_AUTH_TOKEN` only for MCP Inspector, gateway testing, or compatible clients that can send custom bearer headers.
- Confirm HTTPS endpoint behavior.
- Limit CORS origins if browser-based clients need access.
- Review logs to avoid recording secrets or restricted MLS payloads.
- Add rate limiting or upstream gateway controls if multiple team members will use the connector.
- Define token rotation and incident response process.

Deliverable: deployment checklist and production environment variable list.

## Phase 6: Client Acceptance Testing

Run representative internal brokerage workflows through Claude.

Acceptance scenarios:

- Search active listings by area and price range.
- Look up a known listing by MLS number.
- Pull closed comps near a subject property.
- Ask for market statistics by city or ZIP.
- Compare active and sold trend counts over a requested period.
- Request upcoming open houses in a target area, if supported by credentials.

Deliverable: acceptance test notes with examples that use only license-safe fields.

## Known Assumptions

- The integration is for internal back-office use, not public IDX display.
- The client will provide valid ARMLS/Spark credentials for live testing.
- The client's license permits the specific fields returned to Claude.
- Mock mode is acceptable for pre-credential review but not for final validation.
- No database or background queue is needed for the proof-of-approach.

## Open Questions

- Which ARMLS/Spark product and permission level will be available?
- Are sold data and market statistics enabled for the client?
- Which fields must be suppressed from Claude responses?
- Should comparable-sale search accept coordinates only, or should address geocoding be added?
- Which Claude connector auth mode should be used: OAuth/DCR/CIMD, Anthropic-held credentials, gateway controls, or an approved no-auth/private boundary?
- Should the hosted endpoint be restricted further by IP allowlist, gateway policy, or SSO in production?
