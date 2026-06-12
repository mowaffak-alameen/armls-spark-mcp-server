# Architecture

This document describes the technical architecture for a Python MCP server that connects Claude to ARMLS Spark/FlexMLS data for internal brokerage back-office use.

The current repository is a proof-of-approach. It is safe to share before live credentials are available because it keeps credentials in environment variables and supports mock mode with synthetic Spark-shaped responses.

## Goals

- Expose read-only real estate data tools to Claude through MCP.
- Keep the remote server compatible with modern Streamable HTTP MCP clients.
- Support local demonstration without ARMLS credentials.
- Keep Spark authentication and request signing isolated from tool logic.
- Return compact, normalized responses that are useful in Claude context.
- Prepare for Railway/Render deployment without adding unnecessary databases, queues, or UI.

## Non-Goals

- Public IDX display.
- Consumer-facing listing search.
- Persisting listing data.
- Replacing ARMLS/FBS compliance review.
- Claiming live ARMLS integration before credentials and metadata are validated.

## Runtime Components

### ASGI Server

`src/armls_mcp/server.py` creates a Starlette application and mounts FastMCP transports:

- `/mcp`: Streamable HTTP endpoint for modern MCP clients.
- `/sse`: legacy SSE compatibility endpoint.
- `/health`: simple health probe.
- `/ready`: lightweight readiness response.

Bearer-token middleware can protect non-health endpoints when `MCP_AUTH_TOKEN` is set
and the MCP client can send custom `Authorization` headers. This is useful for MCP
Inspector, gateway testing, and compatible non-Claude clients. Claude.ai hosted custom
connectors currently require OAuth-compatible auth or no-auth mode, so the bearer guard
should not be treated as the final Claude connector auth design without validation.

### MCP Tool Layer

`src/armls_mcp/tools.py` registers Claude-callable tools through FastMCP. Tools validate typed inputs, build Spark query parameters, call the Spark backend abstraction, and normalize results before returning them.

Current tools:

- `search_active_listings`
- `lookup_listing_by_mls_number`
- `pull_comparable_sales`
- `get_market_statistics`
- `pull_active_vs_sold_trend`
- `open_house_data_by_area`

### Spark Backend Abstraction

The tool layer depends on a small `SparkBackend` protocol with `get()` and `aclose()` methods.

Two implementations are available:

- `SparkClient`: live Spark/FlexMLS client with signed-session authentication.
- `MockSparkClient`: synthetic Spark-shaped responses for demos and tests.

The server selects the backend using `SPARK_MOCK_MODE`.

### Configuration

`src/armls_mcp/config.py` reads environment variables through Pydantic Settings. Secrets are never hardcoded. Live Spark credentials are required only when `SPARK_MOCK_MODE=false` and live Spark calls are made.

### Filters And Normalization

`src/armls_mcp/filters.py` contains small SparkQL helper functions for equality, comparisons, ranges, limits, and clean query params.

`src/armls_mcp/normalize.py` compacts Spark listing payloads to a controlled field set before returning data to Claude. This avoids sending large raw MLS payloads into model context.

## Request Flow

1. An MCP client, such as Claude or MCP Inspector, calls the remote `/mcp` endpoint.
2. If `MCP_AUTH_TOKEN` is configured and the client sends custom headers, bearer middleware checks `Authorization: Bearer <token>`.
3. FastMCP dispatches the requested tool.
4. The tool validates input and builds Spark query params.
5. The selected Spark backend returns a Spark-shaped payload.
6. The tool normalizes output and returns a compact JSON response to Claude.

## Live Spark Authentication

The live client implements Spark's signed session flow:

1. Create a session with `ApiKey` and `ApiSig`.
2. Store the returned `AuthToken` and expiry.
3. Sign subsequent requests with API key, service path, request params, auth token, and optional body.
4. Refresh the session after expiry or on an authentication error.

The implementation keeps signing logic in `SparkClient` so MCP tools do not need to handle authentication details.

## Mock Mode

Mock mode is enabled with:

```text
SPARK_MOCK_MODE=true
```

Mock responses use synthetic listing IDs and include `MockData=true` plus an explicit message stating that the data is not live ARMLS data.

Mock mode is intended for:

- Local demos.
- MCP connector setup.
- Tool schema review.
- Automated tests.

Mock mode is not evidence that live ARMLS endpoint access, field mappings, or license permissions have been validated.

## Deployment Shape

The app is deployable as a simple web process:

```text
web: armls-mcp
```

Expected hosting targets:

- Railway
- Render
- Any Python-compatible ASGI host with HTTPS support

Public deployments should set:

- `SPARK_MOCK_MODE`
- `SPARK_API_KEY` and `SPARK_API_SECRET` when live mode is enabled
- `PORT`

For generic MCP clients or gateway testing, deployments can also set `MCP_AUTH_TOKEN`.
For Claude.ai hosted custom connectors, validate OAuth-compatible auth or an approved
no-auth/private access boundary before production.

## Security Boundaries

- Credentials are environment-only.
- `.env` and `developer/` are ignored by Git.
- Optional bearer-token middleware is included for clients that support custom headers.
- Claude.ai hosted connector auth should be validated separately; static user-pasted bearer tokens are not the assumed production path.
- Tool outputs are read-only.
- MLS field exposure must be reviewed against the client's ARMLS/FBS permissions before production.

## Live Validation Needed

Before production use, validate:

- Exact ARMLS status field and values.
- MLS number / `ListingId` behavior.
- Property type codes.
- Address search fields and geocoding strategy.
- Closed-sale fields and availability.
- Market statistics endpoint permissions.
- Open-house endpoint or expansion behavior.
- License-safe output fields for internal Claude use.
