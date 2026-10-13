
"""Real MongoDB integration tests for jewellery product operations.

Run from the backend directory:
    pytest tests/integration/test_jewellery_products_real_db.py -v -s
"""

import json
from pathlib import Path

import pytest
import pytest_asyncio
from pymongo.errors import DuplicateKeyError

from app.db.mongo.collections import JewelleryProductsCollection
from app.models.product import Product


PREFIX = "test_product_"


@pytest_asyncio.fixture
async def collection():
    """Connect to the configured real MongoDB database."""
    db = JewelleryProductsCollection()
    await db.ping()
    await db.ensure_indexes()
    yield db
    await db.close()


def sample_products() -> list[Product]:
    """Use dedicated test IDs to avoid modifying actual catalogue products."""
    return [
        Product(
            product_id=f"{PREFIX}bangle-1",
            name="Driftstone Grace Gold Bangle [TEST]",
            category="Bangles",
            target_gender="Women",
            metal="Gold",
            metal_purity="18K",
            gemstones=[],
            styles=["Bestsellers"],
            occasion=["Modern"],
            price=73312.0,
            size="45 * 55 MM",
            weight_grams=4.889,
            image_path="Data/dataset/images/bangles/test-bangle.jpg",
            description="Test product for MongoDB visual verification.",
        ),
        Product(
            product_id=f"{PREFIX}earrings-1",
            name="Leaf Cascade Diamond Hoop Earrings [TEST]",
            category="Earrings",
            target_gender="Women",
            metal="Gold",
            metal_purity="18K",
            gemstones=["Diamond"],
            styles=["Bestsellers"],
            occasion=["Modern / Contemporary"],
            price=82904.0,
            size=None,
            weight_grams=3.984,
            image_path="Data/dataset/images/earrings/test-hoops.jpg",
            description="Test diamond hoop earrings.",
        ),
        Product(
            product_id=f"{PREFIX}earrings-2",
            name="Dainty Daisy Diamond Stud Earrings [TEST]",
            category="Earrings",
            target_gender="Women",
            metal="Gold",
            metal_purity="18K",
            gemstones=["Diamond", "Stone"],
            styles=["Bestsellers"],
            occasion=["Modern"],
            price=30231.0,
            size=None,
            weight_grams=1.322,
            image_path="Data/dataset/images/earrings/test-studs.jpg",
            description="Test floral stud earrings.",
        ),
        Product(
            product_id=f"{PREFIX}bracelet-1",
            name="Delicate Charms Bracelet [TEST]",
            category="Bracelets",
            target_gender="Women",
            metal="Gold",
            metal_purity="22K",
            gemstones=[],
            styles=["Modern Gold"],
            occasion=["Casual Wear"],
            price=61397.0,
            size="17.00 CMS",
            weight_grams=3.35,
            image_path="Data/dataset/images/bracelets/test-bracelet.jpg",
            description="Test gold charms bracelet.",
        ),
    ]


@pytest.mark.asyncio
async def test_mongodb_product_operations(collection, tmp_path):
    products = sample_products()
    ids = [product.product_id for product in products]

    # 1. Upsert multiple products. Safe to rerun with these test IDs.
    count = await collection.upsert_products(products)
    assert count == 4
    print(f"\n1. Upserted {count} test products")

    # 2. Retrieve one product.
    bangle = await collection.get_product(ids[0])
    assert bangle is not None
    assert bangle.product_id == ids[0]
    assert bangle.price == 73312.0
    print(f"2. Retrieved product: {bangle.model_dump()}")

    # 3. Retrieve multiple products by IDs.
    retrieved = await collection.get_products(
        product_ids=ids,
        limit=10,
    )
    assert len(retrieved) == 4
    print(f"3. Retrieved {len(retrieved)} products")

    # 4. Verify ranked retrieval preserves the requested ID order.
    ranked_ids = [ids[2], ids[0], ids[3]]
    ranked = await collection.get_products_by_ids(ranked_ids)
    assert [p.product_id for p in ranked] == ranked_ids
    print("4. Ranked retrieval order verified")

    # 5. Filter by category, metal and price.
    filtered = await collection.get_products(
        product_ids=ids,
        category="Earrings",
        metal="Gold",
        min_price=30000,
        max_price=85000,
        limit=10,
    )
    assert {p.product_id for p in filtered} == {ids[1], ids[2]}
    print(f"5. Filtered products: {[p.name for p in filtered]}")

    # 6. Verify sorting and pagination.
    sorted_products = await collection.get_products(
        product_ids=ids,
        sort_by="price",
        sort_order=1,
        limit=2,
    )
    assert len(sorted_products) == 2
    assert sorted_products[0].price <= sorted_products[1].price
    print(f"6. Cheapest products: {[p.name for p in sorted_products]}")

    # 7. Update an existing product.
    updated = await collection.update_product(
        ids[0],
        {"price": 75000.0, "description": "Updated during integration test."},
    )
    assert updated is True

    bangle = await collection.get_product(ids[0])
    assert bangle is not None
    assert bangle.price == 75000.0
    print(f"7. Updated bangle price: {bangle.price}")

    # 8. Check an update to a nonexistent product.
    missing_update = await collection.update_product(
        f"{PREFIX}missing",
        {"price": 1000.0},
    )
    assert missing_update is False
    print("8. Missing-product update correctly returned False")

    # 9. Verify upserting an existing ID doesn't duplicate it.
    await collection.upsert_product(products[0])
    matches = await collection.get_products(
        product_ids=[ids[0]],
        limit=10,
    )
    assert len(matches) == 1
    print("9. Single-product upsert verified")

    # 10. Import JSON using the same product IDs.
    json_path = tmp_path / "products.json"
    json_path.write_text(
        json.dumps(
            [product.model_dump(mode="json") for product in products],
            indent=2,
        ),
        encoding="utf-8",
    )

    imported = await collection.import_json(json_path)
    assert imported == 4

    after_import = await collection.get_products(
        product_ids=ids,
        limit=10,
    )
    assert len(after_import) == 4
    print(f"10. Imported {imported} JSON records without duplicates")

    # 11. Test insert-only behaviour with a separate disposable ID.
    disposable = Product(
        product_id=f"{PREFIX}insert_only",
        name="Insert-only test product",
        category="Test",
        price=1000.0,
    )
    inserted_id = await collection.insert_product(disposable)
    assert inserted_id

    try:
        with pytest.raises(DuplicateKeyError):
            await collection.insert_product(disposable)
        print("11. Duplicate insert correctly raised DuplicateKeyError")
    finally:
        # This disposable record is safe to remove.
        await collection.delete_product(disposable.product_id)

    # 12. Count products in a dedicated test category.
    # The main records have realistic categories, so count the test IDs
    # directly through the database to avoid counting unrelated products.
    test_count = await collection.database["jewellery_products"].count_documents(
        {"product_id": {"$in": ids}}
    )
    assert test_count == 4
    print(f"12. Confirmed {test_count} test records in MongoDB")

    # 13. Test delete one using a separate test-only record.
    delete_one_product = Product(
        product_id=f"{PREFIX}delete_one",
        name="Delete-one test product",
        category="Test",
        price=500.0,
    )
    await collection.upsert_product(delete_one_product)

    assert await collection.delete_product(delete_one_product.product_id)
    assert await collection.get_product(delete_one_product.product_id) is None
    print("13. Single-product deletion verified")

    # 14. Test bulk delete using separate test-only records.
    bulk_delete_products = [
        Product(
            product_id=f"{PREFIX}delete_many_{i}",
            name=f"Bulk-delete test product {i}",
            category="Test",
            price=500.0 + i,
        )
        for i in range(2)
    ]
    await collection.upsert_products(bulk_delete_products)

    deleted_count = await collection.delete_products(
        [p.product_id for p in bulk_delete_products]
    )
    assert deleted_count == 2
    print(f"14. Bulk deletion removed {deleted_count} products")

    # 15. Confirm a nonexistent single-product deletion returns False.
    assert await collection.delete_product(f"{PREFIX}does_not_exist") is False
    print("15. Nonexistent deletion correctly returned False")

    # Main four test records remain available in MongoDB Compass.
    print("\nVisual verification IDs:")
    for product_id in ids:
        print(f"  {product_id}")

    print("\nAll MongoDB product-operation checks passed.")
