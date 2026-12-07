"""Resolving which promotion applies to a package.

Kept outside the views so checkout prices an order the same way the storefront
displays it.
"""

from django.db.models import Q

from .models import Package, Promotion


def current_promotions(package_ids):
    """Map each package id to its current promotion, if any.

    A promotion targets either one package or a whole product. A product-wide
    promotion applies to every package of that product; a promotion set on a
    single package wins over it.
    """
    package_ids = list(package_ids)
    if not package_ids:
        return {}

    product_of = dict(
        Package.objects.filter(pk__in=package_ids).values_list("pk", "product_id")
    )
    product_ids = set(product_of.values())

    promotions = [
        promotion
        for promotion in Promotion.objects.filter(
            Q(package_id__in=package_ids) | Q(product_id__in=product_ids),
            is_active=True,
        ).order_by("created_at", "id")
        if promotion.is_current
    ]

    result = {}
    # Product-wide promos first, then package promos override them. Later
    # (newer) promos win inside each pass.
    for promotion in promotions:
        if promotion.product_id is None:
            continue
        for package_id, product_id in product_of.items():
            if product_id == promotion.product_id:
                result[package_id] = promotion
    for promotion in promotions:
        if promotion.package_id is not None:
            result[promotion.package_id] = promotion
    return result


def promotion_price_for_package(package, price=None):
    """The price of a package after its running promotion."""
    if price is None:
        price = package.price
    promotion = current_promotions([package.pk]).get(package.pk)
    if promotion is None:
        return price
    return promotion.price_for(price)
