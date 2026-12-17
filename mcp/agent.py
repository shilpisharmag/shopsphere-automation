"""Read-only ShopSphere checks using the OpenAI Agents SDK and Playwright MCP."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from agents import Agent, Runner, ToolGuardrailFunctionOutput
from agents.decorators import tool_input_guardrail
from agents.mcp import MCPServerStdio, create_static_tool_filter
from dotenv import load_dotenv
from pydantic import BaseModel


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")
BASE_URL = os.getenv("SHOPSPHERE_UI_URL", "http://127.0.0.1:5001").rstrip("/")


class CatalogProduct(BaseModel):
    name: str
    price: float
    stock: int


class ProductBody(BaseModel):
    id: int
    name: str
    price: float
    stock: int


class ProductNotFoundBody(BaseModel):
    error: str


class ProductObservation(BaseModel):
    status_code: int
    body: ProductBody


class MissingProductObservation(BaseModel):
    status_code: int
    body: ProductNotFoundBody


class AgentObservations(BaseModel):
    """Facts the model reports from its browser observations; no pass flag."""

    catalog: list[CatalogProduct]
    product_1: ProductObservation
    product_999: MissingProductObservation


class CheckResult(BaseModel):
    name: str
    passed: bool
    expected: str
    actual: str
    evidence: str


class AgentReport(BaseModel):
    status: Literal["PASS", "FAIL"]
    checks: list[CheckResult]
    summary: str


EXPECTED_CATALOG = [
    {"name": "Headphones", "price": 2500, "stock": 20},
    {"name": "Laptop", "price": 75000, "stock": 10},
]
EXPECTED_PRODUCT_1 = {
    "status_code": 200,
    "body": {"id": 1, "name": "Laptop", "price": 75000, "stock": 10},
}
EXPECTED_PRODUCT_999 = {
    "status_code": 404,
    "body": {"error": "Product not found"},
}


def _allowed_paths() -> set[str]:
    base_path = urlsplit(BASE_URL).path.rstrip("/")
    prefix = base_path
    return {
        prefix or "/",
        f"{prefix}/product/1",
        f"{prefix}/product/999",
    }


def _json_text(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def build_report(observations: AgentObservations) -> AgentReport:
    """Compute PASS/FAIL in Python from the model's structured observations."""
    actual_catalog = sorted(
        [item.model_dump() for item in observations.catalog],
        key=lambda item: item["name"],
    )
    actual_product_1 = observations.product_1.model_dump()
    actual_product_999 = observations.product_999.model_dump()

    checks = [
        CheckResult(
            name="Catalog",
            passed=actual_catalog == EXPECTED_CATALOG,
            expected=_json_text(EXPECTED_CATALOG),
            actual=_json_text(actual_catalog),
            evidence="Structured catalog values reported from the Playwright MCP snapshot.",
        ),
        CheckResult(
            name="Product 1",
            passed=actual_product_1 == EXPECTED_PRODUCT_1,
            expected=_json_text(EXPECTED_PRODUCT_1),
            actual=_json_text(actual_product_1),
            evidence="Structured status and JSON body reported from the Playwright MCP result.",
        ),
        CheckResult(
            name="Product 999",
            passed=actual_product_999 == EXPECTED_PRODUCT_999,
            expected=_json_text(EXPECTED_PRODUCT_999),
            actual=_json_text(actual_product_999),
            evidence="Structured status and JSON body reported from the Playwright MCP result.",
        ),
    ]

    all_passed = all(check.passed for check in checks)
    return AgentReport(
        status="PASS" if all_passed else "FAIL",
        checks=checks,
        summary=(
            "All three read-only checks matched expected values."
            if all_passed
            else "One or more read-only checks did not match expected values."
        ),
    )


@tool_input_guardrail
def restrict_navigation_to_shop_sphere(data):
    """Allow browser navigation only to the local ShopSphere check URLs."""
    try:
        arguments = json.loads(data.context.tool_arguments or "{}")
    except json.JSONDecodeError:
        return ToolGuardrailFunctionOutput.reject_content(
            "Navigation blocked: could not read the requested URL."
        )

    target = arguments.get("url")
    if target is None:
        return ToolGuardrailFunctionOutput.allow()

    base = urlsplit(BASE_URL)
    requested = urlsplit(target)
    if (
        requested.scheme != base.scheme
        or requested.netloc != base.netloc
        or (requested.path.rstrip("/") or "/") not in _allowed_paths()
        or requested.query
        or requested.fragment
    ):
        return ToolGuardrailFunctionOutput.reject_content(
            "Navigation blocked: only the configured ShopSphere page and the "
            "two approved product paths are allowed."
        )

    return ToolGuardrailFunctionOutput.allow()


async def main() -> None:
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit(
            "OPENAI_API_KEY is required. Set it in the environment or in the "
            "project-root .env file."
        )

    base = urlsplit(BASE_URL)
    if base.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise SystemExit("SHOPSPHERE_UI_URL must point to a local ShopSphere server.")

    async with MCPServerStdio(
        name="ShopSphere Playwright",
        params={
            "command": "npx",
            "args": [
                "--yes",
                "@playwright/mcp@latest",
                "--headless",
                "--isolated",
            ],
        },
        client_session_timeout_seconds=60,
        tool_filter=create_static_tool_filter(
            allowed_tool_names=["browser_navigate", "browser_snapshot"]
        ),
        tool_input_guardrails=[restrict_navigation_to_shop_sphere],
    ) as server:
        agent = Agent(
            name="ShopSphere Read-Only QA Agent",
            instructions=(
                "You are a read-only QA agent. Use only the available browser "
                "navigation and snapshot tools. Inspect the ShopSphere catalog, "
                "then check the existing product and missing-product endpoints. "
                "Never click, type, submit forms, change data, or navigate to any "
                "URL other than the configured catalog and the two requested "
                "product endpoints. Base your observations only on browser tool "
                "evidence. Return the observed catalog entries and the status code "
                "and JSON body for product 1 and product 999. Do not decide PASS/FAIL; "
                "Python will compare your observations to expected values."
            ),
            mcp_servers=[server],
            output_type=AgentObservations,
        )

        task = f"""
Collect structured observations for these read-only checks.

1. Open {BASE_URL} and inspect the rendered catalog. Record each product's
   name, numeric price, and integer stock.
2. Open {BASE_URL}/product/1. Record the HTTP status code and JSON body.
3. Open {BASE_URL}/product/999. Record the HTTP status code and JSON body.

Do not infer a status code or body if the browser output does not show it.
Return only the observed values in the requested schema. Do not return a
PASS/FAIL decision.
""".strip()

        result = await Runner.run(agent, task, max_turns=8)
        observations = result.final_output
        if not isinstance(observations, AgentObservations):
            raise SystemExit("The agent did not return observations in the expected format.")

        report = build_report(observations)
        print(report.model_dump_json(indent=2))
        if report.status == "FAIL":
            raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
