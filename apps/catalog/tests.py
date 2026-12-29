from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase

from .models import (
    Category,
    ItemType,
    Package,
    PackageCode,
    PackageGroup,
    Product,
    ProductImage,
    Promotion,
)


class CatalogApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.parent = Category.objects.create(name="Software", slug="software")
        cls.child = Category.objects.create(
            name="Design Tools", slug="design-tools", parent=cls.parent
        )
        cls.product = Product.objects.create(
            category=cls.child,
            name="Design Suite",
            slug="design-suite",
            short_description="A complete design toolkit.",
            description="Design suite description.",
        )
        cls.package = Package.objects.create(
            product=cls.product,
            name="Monthly",
            price="10.00",
            stock=5,
        )
        # Instant packages are limited by their codes, not by a stock counter.
        PackageCode.objects.create(
            package=cls.package, code="monthly@example.com|monthly-pass"
        )
        cls.out_of_stock = Package.objects.create(
            product=cls.product,
            name="Annual",
            price="50.00",
            stock=0,
            type=ItemType.DEMAND,
        )
        cls.inactive_package = Package.objects.create(
            product=cls.product,
            name="Legacy",
            price="5.00",
            stock=10,
            is_active=False,
        )
        cls.unavailable_product = Product.objects.create(
            category=cls.child,
            name="Sold Out Tool",
            slug="sold-out-tool",
        )
        Package.objects.create(
            product=cls.unavailable_product,
            name="Standard",
            price="20.00",
            stock=0,
        )
        cls.inactive_product = Product.objects.create(
            category=cls.child,
            name="Hidden Tool",
            slug="hidden-tool",
            is_active=False,
        )
        cls.inactive_category = Category.objects.create(
            name="Hidden Category", slug="hidden-category", is_active=False
        )
        cls.demand_product = Product.objects.create(
            category=cls.parent,
            name="Custom Artwork",
        )
        Package.objects.create(
            product=cls.demand_product,
            name="On-demand artwork",
            type=ItemType.DEMAND,
            price="20.00",
            stock=5,
        )

    def test_category_browsing(self):
        response = self.client.get("/api/categories/?root=true")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data["results"]]
        self.assertIn(self.parent.id, ids)
        self.assertNotIn(self.child.id, ids)

        response = self.client.get(f"/api/categories/?parent={self.parent.id}")
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], self.child.id)

        response = self.client.get("/api/categories/?search=Hidden")
        self.assertEqual(response.data["count"], 0)

    def test_product_search_and_category_filter(self):
        response = self.client.get("/api/products/?search=Design")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], self.product.id)

        response = self.client.get(
            f"/api/products/?category_slug={self.child.slug}"
        )
        self.assertEqual(response.data["count"], 2)

    def test_product_availability_and_price_filters(self):
        response = self.client.get("/api/products/?available=true")
        ids = [item["id"] for item in response.data["results"]]
        self.assertIn(self.product.id, ids)
        self.assertNotIn(self.unavailable_product.id, ids)
        self.assertNotIn(self.inactive_product.id, ids)

        response = self.client.get("/api/products/?max_price=15")
        ids = [item["id"] for item in response.data["results"]]
        self.assertIn(self.product.id, ids)
        self.assertNotIn(self.unavailable_product.id, ids)

        response = self.client.get("/api/products/?min_price=20")
        ids = [item["id"] for item in response.data["results"]]
        self.assertNotIn(self.product.id, ids)

        response = self.client.get("/api/products/?ordering=price_from")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_product_type_filter(self):
        response = self.client.get("/api/products/?type=demand")
        ids = [item["id"] for item in response.data["results"]]
        self.assertIn(self.demand_product.id, ids)
        self.assertNotIn(self.product.id, ids)

        response = self.client.get("/api/products/?type=immediate")
        ids = [item["id"] for item in response.data["results"]]
        self.assertIn(self.product.id, ids)
        self.assertNotIn(self.demand_product.id, ids)

    def test_product_detail_includes_active_packages(self):
        response = self.client.get(f"/api/products/{self.product.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        package_ids = [item["id"] for item in response.data["packages"]]
        self.assertIn(self.package.id, package_ids)
        self.assertIn(self.out_of_stock.id, package_ids)
        self.assertNotIn(self.inactive_package.id, package_ids)

        out_of_stock = next(
            item
            for item in response.data["packages"]
            if item["id"] == self.out_of_stock.id
        )
        self.assertFalse(out_of_stock["is_available"])
        # The type belongs to the package now; this one is a demand package
        # with no stock left.
        self.assertEqual(out_of_stock["type"], ItemType.DEMAND)
        self.assertEqual(out_of_stock["codes_available"], 0)

    def test_inactive_category_not_listed(self):
        response = self.client.get("/api/categories/")
        ids = [item["id"] for item in response.data["results"]]
        self.assertNotIn(self.inactive_category.id, ids)

    def test_product_and_category_lookup_by_slug(self):
        response = self.client.get(f"/api/products/{self.product.slug}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.product.id)
        self.assertEqual(response.data["category_slug"], self.child.slug)

        response = self.client.get(f"/api/categories/{self.child.slug}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.child.id)

        response = self.client.get(f"/api/products/{self.product.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = self.client.get("/api/products/does-not-exist/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_grouped_packages_nested_by_country(self):
        group = PackageGroup.objects.create(
            product=self.product, name="United States", sort_order=0
        )
        one_month = Package.objects.create(
            product=self.product,
            group=group,
            name="1 Month",
            price="9.99",
        )
        Package.objects.create(
            product=self.product,
            group=group,
            name="3 Months",
            price="26.99",
            is_active=False,
        )

        response = self.client.get(f"/api/products/{self.product.slug}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        groups = response.data["package_groups"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["name"], "United States")
        package_ids = [item["id"] for item in groups[0]["packages"]]
        self.assertIn(one_month.id, package_ids)
        self.assertEqual(len(package_ids), 1)

        flat_ids = [item["id"] for item in response.data["packages"]]
        self.assertIn(one_month.id, flat_ids)
        grouped = next(
            item for item in response.data["packages"] if item["id"] == one_month.id
        )
        self.assertEqual(grouped["group"], group.id)


class PromotionTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name="Bundles", slug="bundles")
        cls.product = Product.objects.create(
            category=cls.category, name="Pro Pack", slug="pro-pack"
        )
        Package.objects.create(
            product=cls.product, name="Monthly", price="20.00", stock=3
        )
        cls.other = Product.objects.create(
            category=cls.category, name="Basic Pack", slug="basic-pack"
        )
        Package.objects.create(
            product=cls.other, name="Monthly", price="40.00", stock=3
        )

    def test_percentage_calculates_the_discounted_price(self):
        promotion = Promotion.objects.create(
            name="Spring sale", package=self.product.packages.first(), percentage=Decimal("25.00")
        )

        self.assertEqual(promotion.discounted_price, Decimal("15.00"))

    def test_discounted_price_calculates_the_percentage(self):
        promotion = Promotion.objects.create(
            name="Flash sale",
            package=self.product.packages.first(),
            discounted_price=Decimal("15.00"),
        )

        self.assertEqual(promotion.percentage, Decimal("25.00"))

    def test_product_endpoint_returns_the_discounted_price(self):
        Promotion.objects.create(
            name="Spring sale", package=self.product.packages.first(), percentage=Decimal("50.00")
        )

        response = self.client.get("/api/products/pro-pack/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["price_from"], "20.00")
        self.assertEqual(response.data["price_current"], "10.00")
        self.assertEqual(response.data["promotion"]["percentage"], "50.00")

    def test_promotion_applies_only_to_its_package(self):
        Promotion.objects.create(
            name="Package sale",
            package=self.other.packages.first(),
            percentage=Decimal("10.00"),
        )

        response = self.client.get("/api/products/?category_slug=bundles")

        prices = {
            item["slug"]: item["price_current"] for item in response.data["results"]
        }
        self.assertEqual(prices["pro-pack"], "20.00")
        self.assertEqual(prices["basic-pack"], "36.00")

    def test_expired_promotion_is_ignored(self):
        Promotion.objects.create(
            name="Old sale",
            package=self.product.packages.first(),
            percentage=Decimal("50.00"),
            is_active=False,
        )

        response = self.client.get("/api/products/pro-pack/")

        self.assertIsNone(response.data["promotion"])
        self.assertEqual(response.data["price_current"], "20.00")

    def test_package_prices_carry_the_discount(self):
        Promotion.objects.create(
            name="Spring sale", package=self.product.packages.first(), percentage=Decimal("50.00")
        )

        response = self.client.get(f"/api/packages/?product={self.product.id}")

        prices = {item["price_current"] for item in response.data["results"]}
        self.assertEqual(prices, {"10.00"})

    def test_the_promoted_filter_lists_every_promoted_product(self):
        """`promoted=true` returns all promoted products, whatever the category."""
        other_category = Category.objects.create(name="Themes", slug="themes")
        themed = Product.objects.create(
            category=other_category, name="Theme Pack", slug="theme-pack"
        )
        Package.objects.create(
            product=themed, name="Monthly", price="30.00", stock=3
        )
        Promotion.objects.create(
            name="Spring sale", package=self.product.packages.first(), percentage=Decimal("50.00")
        )
        Promotion.objects.create(
            name="Theme sale", package=themed.packages.first(), percentage=Decimal("10.00")
        )

        response = self.client.get("/api/products/?promoted=true")

        slugs = {item["slug"] for item in response.data["results"]}
        self.assertEqual(slugs, {"pro-pack", "theme-pack"})

    def test_a_product_wide_promotion_applies_to_every_package(self):
        Package.objects.create(
            product=self.product, name="Yearly", price="40.00", stock=3
        )
        Promotion.objects.create(
            name="Whole product sale",
            product=self.product,
            percentage=Decimal("50.00"),
        )

        response = self.client.get(f"/api/packages/?product={self.product.id}")

        prices = {item["price_current"] for item in response.data["results"]}
        self.assertEqual(prices, {"10.00", "20.00"})

        detail = self.client.get("/api/products/pro-pack/")
        self.assertEqual(detail.data["price_current"], "10.00")
        self.assertIsNotNone(detail.data["promotion"])

    def test_a_package_promotion_wins_over_the_product_wide_one(self):
        Promotion.objects.create(
            name="Whole product sale",
            product=self.product,
            percentage=Decimal("50.00"),
        )
        Promotion.objects.create(
            name="Package sale",
            package=self.product.packages.first(),
            percentage=Decimal("10.00"),
        )

        response = self.client.get(f"/api/packages/?product={self.product.id}")

        self.assertEqual(response.data["results"][0]["price_current"], "18.00")

    def test_a_promotion_needs_exactly_one_target(self):
        with self.assertRaises(ValidationError):
            Promotion(name="No target").full_clean()
        with self.assertRaises(ValidationError):
            Promotion(
                name="Both targets",
                package=self.product.packages.first(),
                product=self.product,
            ).full_clean()

    def test_a_category_filter_lists_the_products_of_that_category(self):
        """A category returns its own products, promoted or not."""
        other_category = Category.objects.create(name="Themes", slug="themes")
        themed = Product.objects.create(
            category=other_category, name="Theme Pack", slug="theme-pack"
        )
        Package.objects.create(
            product=themed, name="Monthly", price="30.00", stock=3
        )
        Promotion.objects.create(
            name="Spring sale", package=self.product.packages.first(), percentage=Decimal("50.00")
        )

        response = self.client.get(f"/api/products/?category={self.category.id}")

        slugs = {item["slug"] for item in response.data["results"]}
        self.assertEqual(slugs, {"pro-pack", "basic-pack"})

    def test_the_product_detail_ships_the_related_products(self):
        """The detail page needs no second request for the siblings."""
        sibling = Product.objects.create(
            category=self.category, name="Extra Pack", slug="extra-pack"
        )
        Package.objects.create(
            product=sibling, name="Monthly", price="15.00", stock=3
        )

        response = self.client.get("/api/products/pro-pack/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        related = {item["slug"] for item in response.data["related"]}
        self.assertIn("extra-pack", related)
        self.assertNotIn("pro-pack", related)


class SlugTests(TestCase):
    def test_slugs_are_generated_and_unique(self):
        category = Category.objects.create(name="Digital Art")
        self.assertEqual(category.slug, "digital-art")

        duplicate = Category.objects.create(name="Digital Art")
        self.assertEqual(duplicate.slug, "digital-art-2")

        product = Product.objects.create(
            category=category, name="Mega Bundle", slug=""
        )
        self.assertEqual(product.slug, "mega-bundle")


class SlugAdminTests(TestCase):
    """Slug stays hidden in admin forms while admin saves still generate it."""

    def setUp(self):
        user = get_user_model().objects.create_superuser(
            username="slug-admin",
            email="slug-admin@example.com",
            password="strong-password-123",
        )
        self.client.force_login(user)

    def test_slug_is_not_displayed_but_admin_still_generates_it(self):
        from apps.catalog.admin import CategoryAdmin

        self.assertNotIn("slug", CategoryAdmin.list_display)
        for url in ("/admin/catalog/category/add/", "/admin/catalog/product/add/"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("slug", response.context["adminform"].form.fields)

        category = Category.objects.create(name="Digital Art")
        response = self.client.get("/admin/catalog/product/add/")
        data = {
            "name": "Admin Generated Slug",
            "category": category.pk,
            "is_active": "on",
        }
        for inline in response.context["inline_admin_formsets"]:
            prefix = inline.formset.prefix
            data[f"{prefix}-TOTAL_FORMS"] = str(inline.formset.total_form_count())
            data[f"{prefix}-INITIAL_FORMS"] = str(inline.formset.initial_form_count())
            data[f"{prefix}-MIN_NUM_FORMS"] = "0"
            data[f"{prefix}-MAX_NUM_FORMS"] = "1000"

        response = self.client.post("/admin/catalog/product/add/", data)
        self.assertEqual(response.status_code, 302)
        product = Product.objects.get(name="Admin Generated Slug")
        self.assertEqual(product.slug, "admin-generated-slug")


class MainImageTests(APITestCase):
    """A gallery image marked as main is what cards and the detail hero show."""

    def test_main_gallery_image_is_used_on_category_page(self):
        category = Category.objects.create(name="Art")
        product = Product.objects.create(category=category, name="Brush Pack")
        ProductImage.objects.create(
            product=product, image="gallery/first.jpg", sort_order=1
        )
        chosen = ProductImage.objects.create(
            product=product, image="gallery/second.jpg", sort_order=2, is_main=True
        )

        self.assertEqual(product.main_image, chosen.image)
        first = product.gallery_images.first()
        self.assertFalse(first.is_main)

        response = self.client.get(f"/api/products/?category_slug={category.slug}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        item = next(p for p in response.data["results"] if p["id"] == product.id)
        self.assertIn("gallery/second.jpg", item["image"])

        detail = self.client.get(f"/api/products/{product.slug}/")
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertTrue(detail.data["images"][0]["is_main"])
        self.assertIn("gallery/second.jpg", detail.data["images"][0]["image"])

    def test_main_image_falls_back_to_product_image_then_first_gallery_image(self):
        category = Category.objects.create(name="Art")
        product = Product.objects.create(
            category=category, name="Solo", image="products/solo.jpg"
        )
        ProductImage.objects.create(product=product, image="gallery/extra.jpg")

        response = self.client.get(f"/api/products/?category_slug={category.slug}")
        self.assertIn("products/solo.jpg", response.data["results"][0]["image"])

        product.image = ""
        product.save()
        response = self.client.get(f"/api/products/?category_slug={category.slug}")
        self.assertIn("gallery/extra.jpg", response.data["results"][0]["image"])


class PackageAdminFieldsTests(TestCase):
    """Automatically maintained fields stay out of the package admin form."""

    def setUp(self):
        user = get_user_model().objects.create_superuser(
            username="package-admin",
            email="package-admin@example.com",
            password="strong-password-123",
        )
        self.client.force_login(user)

    def test_stock_and_code_status_fields_are_hidden(self):
        from apps.catalog.admin import (
            PackageAdmin,
            PackageCodeInline,
            PackageCodeInlineForm,
            ProductImageInline,
        )

        fields = tuple(
            field
            for _, options in PackageAdmin.fieldsets
            for field in options["fields"]
        )
        self.assertNotIn("stock", fields)
        self.assertIn("sort_order", fields)
        self.assertEqual(PackageCodeInline.fields, ("code",))
        self.assertEqual(PackageCodeInlineForm.Meta.fields, ("code",))
        self.assertIn("is_main", ProductImageInline.fields)

        response = self.client.get("/admin/catalog/package/add/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("stock", response.context["adminform"].form.fields)
        inline = next(
            i for i in response.context["inline_admin_formsets"]
            if i.opts.model is PackageCode
        )
        self.assertEqual(list(inline.formset.form.base_fields), ["code"])

    def test_stock_is_still_calculated_when_codes_are_added_in_admin(self):
        category = Category.objects.create(name="Codes")
        product = Product.objects.create(category=category, name="Key Pack")
        response = self.client.get("/admin/catalog/package/add/")
        inline = next(
            i for i in response.context["inline_admin_formsets"]
            if i.opts.model is PackageCode
        )
        prefix = inline.formset.prefix
        data = {
            "product": product.pk,
            "name": "1 Month",
            "type": ItemType.IMMEDIATE,
            "price": "100.00",
            "cost": "0.00",
            "sort_order": "0",
            "is_active": "on",
            f"{prefix}-TOTAL_FORMS": "1",
            f"{prefix}-INITIAL_FORMS": "0",
            f"{prefix}-MIN_NUM_FORMS": "0",
            f"{prefix}-MAX_NUM_FORMS": "1000",
            f"{prefix}-0-code": "alice:secret",
            f"{prefix}-0-id": "",
            f"{prefix}-0-package": "",
        }
        response = self.client.post("/admin/catalog/package/add/", data)
        self.assertEqual(response.status_code, 302)
        package = Package.objects.get(name="1 Month", product=product)
        self.assertEqual(package.stock, 1)


class StockTests(TestCase):
    """The stock of a package and the worth of the unsold stock."""

    def setUp(self):
        from django.contrib.auth import get_user_model

        self.user_model = get_user_model()
        self.staff = self.user_model.objects.create_user(
            username="root",
            email="root@example.com",
            password="strong-password-123",
            is_staff=True,
        )
        self.customer = self.user_model.objects.create_user(
            username="alice",
            email="alice@example.com",
            password="strong-password-123",
            is_approved=True,
        )

        self.category = Category.objects.create(name="Bundles", slug="bundles")
        self.product = Product.objects.create(
            category=self.category, name="Pro Pack", slug="pro-pack"
        )
        self.package = Package.objects.create(
            product=self.product,
            name="Monthly",
            price="100.00",
        )
        self.demand_product = Product.objects.create(
            category=self.category,
            name="On Demand Pack",
            slug="on-demand-pack",
        )
        self.demand_package = Package.objects.create(
            product=self.demand_product,
            name="Annual",
            type=ItemType.DEMAND,
            price="500.00",
            stock=3,
        )

    def test_a_new_code_joins_the_stock(self):
        PackageCode.objects.create(package=self.package, code="a@example.com|pass")

        self.package.refresh_from_db()
        self.assertEqual(self.package.stock, 1)

    def test_selling_a_code_leaves_the_stock(self):
        code = PackageCode.objects.create(
            package=self.package, code="a@example.com|pass"
        )
        self.package.refresh_from_db()
        self.assertEqual(self.package.stock, 1)

        code.is_used = True
        code.claimed_by = self.customer
        code.save(update_fields=["is_used", "claimed_by"])

        self.package.refresh_from_db()
        self.assertEqual(self.package.stock, 0)

    def test_deleting_a_code_leaves_the_stock(self):
        code = PackageCode.objects.create(
            package=self.package, code="a@example.com|pass"
        )
        self.package.refresh_from_db()
        self.assertEqual(self.package.stock, 1)

        code.delete()

        self.package.refresh_from_db()
        self.assertEqual(self.package.stock, 0)

    def test_the_worth_of_the_unsold_stock_follows_the_codes(self):
        PackageCode.objects.create(package=self.package, code="a@example.com|pass")

        self.staff.refresh_from_db()
        self.assertEqual(self.staff.stock_worth, Decimal("100.00"))

        code = PackageCode.objects.create(
            package=self.package, code="b@example.com|pass"
        )

        self.staff.refresh_from_db()
        self.assertEqual(self.staff.stock_worth, Decimal("200.00"))

        code.is_used = True
        code.claimed_by = self.customer
        code.save(update_fields=["is_used", "claimed_by"])

        self.staff.refresh_from_db()
        self.assertEqual(self.staff.stock_worth, Decimal("100.00"))

    def test_the_quantity_of_the_unsold_stock_follows_the_codes(self):
        PackageCode.objects.create(package=self.package, code="a@example.com|pass")

        self.staff.refresh_from_db()
        self.assertEqual(self.staff.stock_quantity, 1)

        code = PackageCode.objects.create(
            package=self.package, code="b@example.com|pass"
        )

        self.staff.refresh_from_db()
        self.assertEqual(self.staff.stock_quantity, 2)

        code.is_used = True
        code.claimed_by = self.customer
        code.save(update_fields=["is_used", "claimed_by"])

        self.staff.refresh_from_db()
        self.assertEqual(self.staff.stock_quantity, 1)

    def test_codes_of_a_demand_package_join_its_stock(self):
        PackageCode.objects.create(
            package=self.demand_package, code="a@example.com|pass"
        )

        self.demand_package.refresh_from_db()
        self.assertEqual(self.demand_package.stock, 4)

        self.staff.refresh_from_db()
        self.assertEqual(self.staff.stock_worth, Decimal("500.00"))

    def test_a_customer_never_carries_the_worth_of_the_shop(self):
        PackageCode.objects.create(package=self.package, code="a@example.com|pass")

        self.customer.refresh_from_db()
        self.assertEqual(self.customer.stock_worth, Decimal("0.00"))

    def test_a_new_staff_account_carries_the_worth_of_the_unsold_stock(self):
        PackageCode.objects.create(package=self.package, code="a@example.com|pass")

        late = self.user_model.objects.create_user(
            username="late",
            email="late@example.com",
            password="strong-password-123",
            is_staff=True,
        )

        self.assertEqual(late.stock_worth, Decimal("100.00"))
        self.assertEqual(late.stock_quantity, 1)


class CategoryDeletionTests(TestCase):
    def test_deleting_a_category_keeps_its_products(self):
        category = Category.objects.create(name="Bundles", slug="bundles")
        product = Product.objects.create(
            name="Temporary Pack", slug="temporary-pack", category=category
        )

        category.delete()
        product.refresh_from_db()

        self.assertIsNone(product.category_id)
        self.assertTrue(Product.objects.filter(pk=product.pk).exists())


class BulkPackageCodeTests(TestCase):
    def test_bulk_codes_create_one_row_each(self):
        category = Category.objects.create(name="Bulk", slug="bulk")
        product = Product.objects.create(category=category, name="Bulk", slug="bulk")
        package = Package.objects.create(product=product, name="Monthly", price="10.00")
        PackageCode.objects.create(
            package=package,
            code="a@example.com:pass1\nb@example.com:pass2\nc@example.com:pass3",
        )
        codes = list(package.codes.order_by("id"))
        self.assertEqual(len(codes), 3)
        self.assertEqual([c.email for c in codes], [
            "a@example.com",
            "b@example.com",
            "c@example.com",
        ])
        self.assertEqual([c.password for c in codes], ["pass1", "pass2", "pass3"])

    def test_blank_lines_are_ignored(self):
        category = Category.objects.create(name="Blanks", slug="blanks")
        product = Product.objects.create(
            category=category, name="Blanks", slug="blanks"
        )
        package = Package.objects.create(product=product, name="Monthly", price="10.00")
        PackageCode.objects.create(
            package=package,
            code="\n  a@example.com:pass1  \n\n\nb@example.com:pass2\n",
        )
        codes = list(package.codes.order_by("id"))
        self.assertEqual(len(codes), 2)
        self.assertEqual([c.email for c in codes], [
            "a@example.com",
            "b@example.com",
        ])

    def test_inline_form_accepts_any_non_empty_line(self):
        from .admin import PackageCodeInlineForm

        form = PackageCodeInlineForm(data={"code": "a@example.com:pass1\nplain-code"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            form.cleaned_data["code"],
            "a@example.com:pass1\nplain-code",
        )

    def test_inline_form_keeps_one_code_per_line(self):
        from .admin import PackageCodeInlineForm

        form = PackageCodeInlineForm(
            data={"code": "  first-code  \n\nsecond-code\n"}
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["code"], "first-code\nsecond-code")

    def test_code_removal_never_breaks_the_stock_constraint(self):
        staff = get_user_model().objects.create_user(
            username="stockstaff", password="pass12345", is_staff=True
        )
        staff.stock_quantity = 0
        staff.save(update_fields=["stock_quantity"])
        category = Category.objects.create(name="Stock", slug="stock")
        product = Product.objects.create(category=category, name="Stock", slug="stock")
        package = Package.objects.create(
            product=product, name="Monthly", price="10.00"
        )
        code = PackageCode.objects.create(
            package=package, code="stock@example.com|secret"
        )
        staff.refresh_from_db()
        self.assertEqual(staff.stock_quantity, 1)
        code.delete()
        staff.refresh_from_db()
        self.assertEqual(staff.stock_quantity, 0)

    def test_single_code_still_works(self):
        category = Category.objects.create(name="Single", slug="single")
        product = Product.objects.create(category=category, name="Single", slug="single")
        package = Package.objects.create(product=product, name="Monthly", price="10.00")
        code = PackageCode.objects.create(
            package=package, code="one@example.com|only",
        )
        self.assertEqual(package.codes.count(), 1)
        self.assertEqual(code.email, "one@example.com")


class ProductDescriptionTranslationTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name="Games", slug="games")
        cls.product = Product.objects.create(
            category=cls.category,
            name="Translated Pass",
            slug="translated-pass",
            short_description="Default short",
            description="Default full",
            short_description_en="English short",
            short_description_fr="French short",
            short_description_ar="Arabic short",
            description_en="English full",
            description_fr="French full",
            description_ar="Arabic full",
        )
        Package.objects.create(
            product=cls.product, name="Monthly", price="10.00", stock=1
        )

    def test_list_uses_language_param(self):
        res = self.client.get("/api/products/?lang=fr")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["results"][0]["short_description"], "French short")

    def test_detail_uses_language_param_and_exposes_all_fields(self):
        res = self.client.get("/api/products/translated-pass/?lang=ar")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["short_description"], "Arabic short")
        self.assertEqual(res.data["description"], "Arabic full")
        self.assertEqual(res.data["description_en"], "English full")
        self.assertEqual(res.data["description_fr"], "French full")
        self.assertEqual(res.data["description_ar"], "Arabic full")

    def test_falls_back_to_base_when_translation_is_empty(self):
        self.product.description_fr = ""
        self.product.save(update_fields=["description_fr"])
        res = self.client.get("/api/products/translated-pass/?lang=fr")
        self.assertEqual(res.data["description"], "Default full")

    def test_accept_language_header_is_honoured(self):
        res = self.client.get("/api/products/translated-pass/", HTTP_ACCEPT_LANGUAGE="fr-FR,fr;q=0.9")
        self.assertEqual(res.data["description"], "French full")

