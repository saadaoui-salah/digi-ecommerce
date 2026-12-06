"""Resolving which promotion applies to a package.

Kept outside the views so checkout prices an order the same way the storefront
displays it.
"""

from .models import Promotion


def current_promotions(package_ids):
    """Map each package id to its current promotion, if any."""
    package_ids = list(package_ids)
    if not package_ids:
        return {}

    promotions = Promotion.objects.filter(
        is_active=True, package_id__in=package_ids
    )
    result = {}
    for promotion in promotions:
        if not promotion.is_current:
            continue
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
