# ShopSphere Playwright MCP and AI Agent

This module keeps the MCP-backed learning agent separate from ShopSphere's existing Python/Pytest dependencies. The agent uses the OpenAI Agents SDK to launch Microsoft's Playwright MCP server over stdio and run a read-only check of the local ShopSphere catalog and product endpoints.

## Requirements

- Python 3.10 or newer
- Node.js 20 or newer
- A local ShopSphere server at `http://127.0.0.1:5001` (or set `SHOPSPHERE_UI_URL`)
- An OpenAI API key available as `OPENAI_API_KEY` or in the project-root `.env` file

The agent sends its instructions and browser observations to the OpenAI API. Keep the API key in the ignored project-root `.env` file or your shell environment; never commit it.

## Install in an isolated environment

Run these commands from the repository root:

```sh
python3 -m venv mcp/.venv
source mcp/.venv/bin/activate
python -m pip install -r mcp/requirements.txt
```

The isolated environment avoids adding agent-specific packages to the existing ShopSphere test environment.

## Run the agent

Make sure ShopSphere is healthy at port 5001, then run:

```sh
python mcp/agent.py
```

The model returns structured observations from the browser. Python compares those values to the expected catalog and endpoint responses, computes the overall `PASS` or `FAIL`, and exits with status 1 if any check fails. The model does not choose the final status.

## Read-only limits

The agent exposes only `browser_navigate` and `browser_snapshot` to the model. A tool input guardrail restricts navigation to the configured local catalog URL and the two product paths. The browser also runs headless in an isolated session. No product data is changed.

## MCP client configuration

`mcp-config.json` is the portable `mcpServers` configuration for clients that support that format. Codex's CLI registration is user-level and separate from that file. To add Playwright MCP to Codex on another machine:

```sh
codex mcp add playwright npx "@playwright/mcp@latest"
codex mcp get playwright
```

## References

- [OpenAI Agents SDK MCP documentation](https://openai.github.io/openai-agents-python/mcp/)
- [Microsoft Playwright MCP](https://github.com/microsoft/playwright-mcp)
