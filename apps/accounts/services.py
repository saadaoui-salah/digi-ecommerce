"""Order workflow helpers.

Instant orders are delivered straight away. On-demand orders are picked up by
an admin, worked on, and every status change notifies the customer.
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction as db_transaction
from django.utils import timezone

from apps.core.time import now as algeria_now

from .models import (
    Coupon,
    Credit,
    CreditKind,
    Notification,
    NotificationKind,
    Order,
    OrderStatus,
    Referral,
    Transaction,
    TransactionKind,
)

User = get_user_model()


class InsufficientCredit(Exception):
    """The balance cannot cover the price and the customer has no free spend."""


class AlreadyClaimed(Exception):
    """A referral earning was already moved to the balance."""


def coupon_for(user, product):
    """The coupon of a customer that applies to a product, if there is one.

    The coupon that is used is the one that was made for them last, so the
    newest discount is the one they see.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return None

    return (
        Coupon.objects.filter(user=user, product=product, is_active=True)
        .order_by("-created_at", "-id")
        .first()
    )


def pay_referral(order):
    """Record what the customer who referred the buyer earned.

    The earning is only recorded here — it reaches the balance when the
    referrer moves it over from their referrals page (see
    ``claim_referral``). Nothing is paid out on its own.
    """
    referrer = order.user.referred_by
    if referrer is None:
        return None

    if not referrer.accepts_referrals:
        return None

    percentage = Decimal(referrer.referral_percentage or 0)
    if percentage <= 0:
        return None

    amount = (Decimal(order.price) * percentage / Decimal("100")).quantize(
        Decimal("0.01")
    )
    if amount <= 0:
        return None

    # The whole earning is recorded with its own type — a record only, it
    # never touches the balance.
    Credit.objects.create(
        user=referrer,
        kind=CreditKind.REFERRAL,
        amount=amount,
        order=order,
        note=f"Referral from {order.user}",
    )

    referral = Referral.objects.create(
        referrer=referrer,
        referred=order.user,
        order=order,
        amount=amount,
        percentage=percentage,
    )

    notify(
        referrer,
        NotificationKind.REFERRAL,
        "You earned a referral bonus",
        (
            f"{order.user} placed an order — you earned {amount:.2f} DA for "
            "bringing them in. Move it to your balance whenever you like."
        ),
        order=order,
    )

    return referral


@db_transaction.atomic
def claim_referral(referral, user):
    """Move one referral earning to the balance of the customer who earned it.

    What they owe is paid down first, exactly like an automatic payout used
    to do; whatever is left lands on the balance. An earning can only be
    moved once — the row lock is what stops a double click from paying twice.
    """
    locked = (
        Referral.objects.select_for_update()
        .filter(pk=referral.pk, referrer=user, claimed_at__isnull=True)
        .first()
    )
    if locked is None:
        raise AlreadyClaimed("This earning has already been moved.")

    remaining = Decimal(locked.amount)

    # What the referrer owes is paid down first.
    for debt in Credit.objects.filter(
        user=user, kind=CreditKind.DEBT
    ).order_by("created_at", "id"):
        if remaining <= 0:
            break

        paid = min(debt.amount, remaining)
        debt.amount -= paid
        remaining -= paid

        if debt.amount <= 0:
            debt.delete()
        else:
            debt.save(update_fields=["amount"])

    # What is left goes to the balance.
    if remaining > 0:
        Transaction.objects.create(
            user=user,
            kind=TransactionKind.REFERRAL,
            amount=remaining,
            method="Referral",
            note=f"Referral from {locked.referred}",
            order=locked.order,
        )

    locked.claimed_at = algeria_now()
    locked.save(update_fields=["claimed_at"])

    return locked


def notify(recipient, kind, title, body="", order=None):
    """Create one notification for a user."""
    return Notification.objects.create(
        recipient=recipient,
        kind=kind,
        title=title,
        body=body,
        order=order,
    )


def notify_admins(kind, title, body="", order=None, exclude=None):
    """Notify every admin that can take on-demand work."""
    admins = User.objects.filter(is_staff=True)
    if exclude is not None:
        admins = admins.exclude(pk=exclude.pk)

    return [
        notify(admin, kind, title, body, order) for admin in admins
    ]


def order_text(order):
    """The delivered codes of an order as one notification-friendly line.

    A quantity of three stores three lines; they are joined with a comma so
    the notification body stays a single readable sentence.
    """
    codes = getattr(order, "codes_list", None)
    if codes is None:
        return order.code or ""
    return ", ".join(codes)


@db_transaction.atomic
def charge(user, order, price):
    """Pay for an order and record the whole price as credit owed.

    The row lock is what keeps two simultaneous orders from both spending the
    same balance: the second one waits here until the first commits.

    Every purchase creates a `Credit` (debt) row and adds the full price to the
    customer's owed balance. A customer without free spend pays from their
    balance and must have the full price available: that purchase is also
    recorded as an "Order purchase" transaction, which is what takes the money
    off the balance. A free spend customer keeps their balance and only owes
    the money.
    """
    price = Decimal(price)
    account = User.objects.select_for_update().get(pk=user.pk)

    if not account.free_spend and Decimal(account.credit) < price:
        raise InsufficientCredit("Not enough credit for this purchase.")

    # The debt is recorded for every purchase, free spend or not.
    Credit.objects.create(
        user=account,
        kind=CreditKind.DEBT,
        amount=price,
        order=order,
        note=f"Order {order.pk}",
    )
    account.owed = Decimal(account.owed) + price
    account.save(update_fields=["owed"])

    if not account.free_spend:
        # Buying from the balance is a credit movement: the transaction
        # debits the balance (see Transaction.save) and shows on the ledger.
        Transaction.objects.create(
            user=account,
            kind=TransactionKind.PURCHASE,
            amount=price,
            method="Balance",
            note=f"Order {order.pk}",
            order=order,
        )

    account.refresh_from_db()
    user.credit = account.credit
    return account.credit


@db_transaction.atomic
def create_order(
    *, user, package, product, group=None, code=None, price=None,
    quantity=1, buyer_info=""
):
    """Create an order, charge the credit and notify the right people.

    ``price`` is the amount actually charged — it defaults to the package price
    but checkout passes the promoted price when a promotion is running.
    ``buyer_info`` holds whatever the buyer typed in the pre-order popup.
    """
    is_instant = package.type == "immediate"
    if price is None:
        price = package.price

    order = Order.objects.create(
        user=user,
        product=product,
        package=package,
        group=group,
        code=code,
        product_name=product.name,
        product_slug=product.slug,
        category_name=product.category.name if product.category_id else "",
        package_name=package.name,
        group_name=group.name if group else "",
        price=price,
        quantity=quantity,
        cost=package.cost,
        buyer_info=buyer_info,
        status=OrderStatus.DELIVERED if is_instant else OrderStatus.PENDING,
    )

    charge(user, order, Decimal(price) * quantity)

    if is_instant:
        notify(
            user,
            NotificationKind.ORDER_DELIVERED,
            "Your order is ready",
            f"{product.name} — your code: {order_text(order)}",
            order=order,
        )
    else:
        # The customer already sees the order-placed popup in the browser;
        # only the staff need a persisted notification about new work.
        notify_admins(
            NotificationKind.ORDER_PLACED,
            f"New on-demand order #{order.pk}",
            f"{user} ordered {product.name} ({package.name}).",
            order=order,
        )

    return order


@db_transaction.atomic
def assign_order(order, admin):
    """An admin takes the order: it is theirs and the work starts."""
    order.assigned_to = admin
    order.assigned_at = algeria_now()
    order.save(update_fields=["assigned_to", "assigned_at"])

    notify(
        order.user,
        NotificationKind.ORDER_ASSIGNED,
        "An admin is working on your order",
        f"{admin.get_full_name() or admin.username} took over order #{order.pk}.",
        order=order,
    )

    # The other admins no longer need to act on this order.
    Notification.objects.filter(
        order=order, recipient__is_staff=True, is_read=False
    ).exclude(recipient=admin).update(is_read=True)

    return order


@db_transaction.atomic
def change_status(order, status, admin=None, note=""):
    """Move an order to another status and notify the customer."""
    status = OrderStatus(status)

    previous = order.status

    # A pending on-demand order that gets refunded gives the money back. Any
    # free-spend debt is cleared first, the rest goes to the spendable balance.
    if status == OrderStatus.REFUNDED and previous == OrderStatus.PENDING:
        remaining = Decimal(order.price) * max(1, order.quantity or 1)
        User = get_user_model()
        account = User.objects.select_for_update().get(pk=order.user_id)
        changed = []
        owed = Decimal(account.owed)
        if owed > 0:
            cleared = min(owed, remaining)
            account.owed = owed - cleared
            remaining -= cleared
            changed.append("owed")
        if remaining > 0:
            account.credit = Decimal(account.credit) + remaining
            changed.append("credit")
        if changed:
            account.save(update_fields=changed)

    order.status = status
    fields = ["status"]
    if status == OrderStatus.DELIVERED and order.assigned_to is None and admin:
        order.assigned_to = admin
        fields.append("assigned_to")
    order.save(update_fields=fields)

    titles = {
        OrderStatus.PENDING: "Your order is waiting for an admin",
        OrderStatus.DELIVERED: "Your order was delivered",
        OrderStatus.REFUNDED: "Your order was refunded",
        OrderStatus.CANCELLED: "Your order was cancelled",
    }

    def label(value):
        return dict(OrderStatus.choices).get(value, value)

    notify(
        order.user,
        NotificationKind.STATUS_CHANGED,
        titles.get(status, "Your order was updated"),
        note
        or f"Order #{order.pk} moved from {label(previous)} to {label(status)}.",
        order=order,
    )

    if status == OrderStatus.DELIVERED:
        notify(
            order.user,
            NotificationKind.ORDER_DELIVERED,
            "Your order is ready",
            f"{order.product_name} — your code: {order_text(order)}",
            order=order,
        )

    return order
