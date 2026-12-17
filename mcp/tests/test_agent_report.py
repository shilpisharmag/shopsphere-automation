import sys
from pathlib import Path

# Import agent.py as a top-level module so it doesn't conflict with the
# separate Python package named "mcp".

MCP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(MCP_DIR))

from agent import (
    AgentObservations,
    AgentReport,
    MissingProductObservation,
    ProductBody,
    ProductNotFoundBody,
    ProductObservation,
    build_report,
    CatalogProduct
)

def make_observations(*,laptop_price = 75000, 
                      product_1_status=200,
                      product_999_status=404,
                    missing_error="Product not found",):
    return AgentObservations(
        catalog=[
            CatalogProduct(name="Laptop", price=laptop_price, stock=10),
            CatalogProduct(name="Headphones", price=2500, stock=20),
        ],
        product_1=ProductObservation(status_code=product_1_status,body=
                                     ProductBody( 
                                         id=1,
                                         name="Laptop",
                                         price=laptop_price,
                                        stock=10,),
                                        ),
        product_999=MissingProductObservation(status_code=product_999_status, 
                                              body=ProductNotFoundBody(error=missing_error),)
    )

def test_matching_observations_produce_pass():
    report = build_report(make_observations())

    assert report.status == "PASS"
    assert all(check.passed for check in report.checks)

def test_catalog_mismatch_produces_fail():
    report = build_report(make_observations(laptop_price=76000))

    assert report.status == "FAIL"
    assert not next(check for check in report.checks if check.name == "Catalog").passed

def test_product_1_status_mismatch_produces_fail():
    report = build_report(make_observations(product_1_status=202))

    assert report.status == "FAIL"
    assert not next(check for check in report.checks if check.name == "Product 1").passed

def test_product_999_mismatch_produces_fail():
    report = build_report(make_observations( product_999_status=200, missing_error="Unexpected"))

    assert report.status == "FAIL"
    assert not next(check for check in report.checks if check.name == "Product 999").passed
    



                          


