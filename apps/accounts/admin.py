import copy
from decimal import Decimal

from django import forms
from django.contrib import admin
from django.contrib import messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db import transaction
from django.db.models import Count
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.core.exceptions import PermissionDenied
from django.utils.html import format_html, mark_safe
from unfold.admin import ModelAdmin, TabularInline
from unfold.forms import AdminPasswordChangeForm

from apps.catalog.models import ItemType, PackageCode

from .forms import UserChangeForm, UserCreationForm
from .models import (
    Daira,
    Coupon,
    Credit,
    CreditKind,
    Notification,
    NotificationKind,
    Order,
    OrderStatus,
    Referral,
    Region,
    Transaction,
    TransactionKind,
    User,
    Wilaya,
)
from .services import assign_order, change_status, notify
from .tasks import fanout_broadcast


@admin.register(User)
class UserAdmin(BaseUserAdmin, ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm
    list_display = (
        "full_name",
        "shop_name",
        "phone",
        "credit",
        "owed",
        "reset_credit",
        "is_approved",
        "stock_worth",
        "accepts_referrals",
        "referral_percentage",
        "is_active",
        "date_joined",
    )
    list_display_links = ("full_name",)

    @admin.display(description="Full name", ordering="first_name")
    def full_name(self, obj):
        return obj.get_full_name() or obj.username

    @admin.display(description="Reset credit")
    def reset_credit(self, obj):
        """A per-row button that clears what the customer owes."""
        if Decimal(obj.owed) <= 0:
            return "—"
        return format_html(
            '<a class="inline-flex items-center rounded-default border border-base-300 px-2 py-1 '
            'text-xs font-medium hover:bg-base-100 dark:border-base-700 dark:hover:bg-base-800" '
            'href="{}">Reset</a>',
            reverse("admin:accounts_user_reset", args=[obj.pk]),
        )

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "<path:object_id>/reset-credit/",
                self.admin_site.admin_view(self.reset_credit_view),
                name="accounts_user_reset",
            )
        ]
        return custom + urls

    def reset_credit_view(self, request, object_id):
        """Confirm and apply the admin payment that zeroes a user's owed credit."""
        if not self.has_change_permission(request):
            raise PermissionDenied
        account = get_object_or_404(User, pk=object_id)

        if request.method == "POST":
            with transaction.atomic():
                locked = User.objects.select_for_update().get(pk=account.pk)
                amount = Decimal(locked.owed)
                if amount > 0:
                    Transaction.objects.create(
                        user=locked,
                        kind=TransactionKind.CREDIT,
                        amount=amount,
                        method="Paid by admin",
                        note=f"Admin cleared the credit owed by {locked.username}",
                        created_by=request.user,
                    )
                    # The transaction tops the balance up; clear the debt after
                    # it has been recorded so the two movements stay together.
                    User.objects.filter(pk=locked.pk).update(owed=Decimal("0.00"))
                    messages.success(
                        request,
                        f"Reset {locked} credit: {amount:.2f} DA paid by admin.",
                    )
                else:
                    messages.info(request, "This account has no credit to reset.")
            return HttpResponseRedirect(reverse("admin:accounts_user_changelist"))

        return TemplateResponse(
            request,
            "admin/accounts/user/reset_credit.html",
            {
                **self.admin_site.each_context(request),
                "opts": self.model._meta,
                "title": f"Reset credit — {account}",
                "original": account,
                "amount": Decimal(account.owed),
                "cancel_url": reverse("admin:accounts_user_changelist"),
            },
        )

    list_filter = ("is_approved", "is_sub_admin", "is_staff", "is_superuser", "is_active")
    search_fields = (
        "username",
        "email",
        "phone",
        "first_name",
        "last_name",
        "shop_name",
    )
    autocomplete_fields = ("wilaya", "daira")
    readonly_fields = (
        "total_revenue",
        "net_profit",
        "net_profit_percentage",
        "total_benefit",
        "orders_count",
        "pending_demand_orders",
        "stock_worth",
        "stock_quantity",
        "referral_code",
    )
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        (
            "Personal info",
            {
                "fields": (
                    "first_name",
                    "last_name",
                    "email",
                    "phone",
                    "shop_name",
                    "wilaya",
                    "daira",
                    "is_approved",
                    "approved_at",
                ),
                "description": (
                    "New accounts stay unapproved until a staff member "
                    "approves them."
                ),
            },
        ),
        (
            "Billing",
            {
                "fields": ("credit", "owed", "free_spend"),
                "description": (
                    "Tick the box to let this customer buy with a zero "
                    "balance: the storefront reads Unlimited and the purchase "
                    "is recorded as credit they owe."
                ),
            },
        ),
        ("Role", {"fields": ("is_sub_admin",)}),
        (
            "Shop figures",
            {
                "fields": (
                    "total_revenue",
                    "net_profit",
                    "net_profit_percentage",
                    "total_benefit",
                    "orders_count",
                    "pending_demand_orders",
                    "stock_worth",
                    "stock_quantity",
                ),
                "description": (
                    "Kept up to date by the signals. The stock worth and the "
                    "stock quantity are figures of the shop — the codes that "
                    "are still unsold — so only the staff accounts carry them."
                ),
            },
        ),
        (
            "Referrals",
            {
                "fields": (
                    "accepts_referrals",
                    "referral_percentage",
                    "referral_code",
                    "referred_by",
                ),
                "description": (
                    "Tick the box on the customers who are willing to receive "
                    "referrals and say how much of every referred order they "
                    "earn. Their code goes in the link they share."
                ),
            },
        ),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "username",
                    "email",
                    "credit",
                    "is_sub_admin",
                    "password1",
                    "password2",
                ),
            },
        ),
    )

    def save_model(self, request, obj, form, change):
        was_approved = False
        if change:
            was_approved = (
                User.objects.filter(pk=obj.pk, is_approved=True).exists()
            )
        super().save_model(request, obj, form, change)
        # Tell the customer as soon as their account is approved.
        if obj.is_approved and not was_approved:
            notify(
                obj,
                NotificationKind.ACCOUNT_APPROVED,
                "Your account has been approved",
                "Your account is approved — you can now browse the catalog and place orders.",
            )


@admin.register(Notification)
class NotificationAdmin(ModelAdmin):
    list_display = (
        "id",
        "recipient",
        "kind",
        "title",
        "title_fr",
        "title_ar",
        "order",
        "is_read",
        "broadcast_sent",
        "created_at",
    )
    list_filter = ("kind", "is_read", "broadcast_sent")
    search_fields = (
        "title",
        "body",
        "title_fr",
        "body_fr",
        "title_ar",
        "body_ar",
        "recipient__email",
    )
    autocomplete_fields = ("recipient", "order")
    readonly_fields = ("created_at", "broadcast_sent")
    fieldsets = (
        (None, {"fields": ("kind", "recipient", "order")}),
        ("English", {"fields": ("title", "body")}),
        ("French", {"fields": ("title_fr", "body_fr")}),
        ("Arabic", {"fields": ("title_ar", "body_ar")}),
        ("Status", {"fields": ("is_read", "broadcast_sent", "created_at")}),
    )

    def save_model(self, request, obj, form, change):
        if obj.kind == NotificationKind.BROADCAST:
            obj.recipient = None
        super().save_model(request, obj, form, change)
        if obj.kind == NotificationKind.BROADCAST and not obj.broadcast_sent:
            # The task reads the row back, so queue it only after it is committed.
            transaction.on_commit(lambda: fanout_broadcast.enqueue(obj.pk))
            messages.info(request, "Broadcast queued for every user.")


@admin.register(Order)
class OrderAdmin(ModelAdmin):
    list_display = (
        "id",
        "user",
        "product_name",
        "package_name",
        "group_name",
        "price",
        "quantity",
        "sold_price",
        "status",
        "assigned_to",
        "code_with_toggle",
        "created_at_with_time",
    )
    list_filter = ("status", "assigned_to", "created_at")
    search_fields = ("user__email", "user__username", "product_name", "package_name")
    autocomplete_fields = ("user", "product", "package", "group", "assigned_to")
    readonly_fields = (
        "created_at",
        "code_masked",
        "code_state",
        "assigned_at",
        "sold_at",
    )
    actions = ("attach_code",)
    change_list_template = "admin/accounts/order/change_list.html"

    fieldsets = (
        (
            None,
            {
                "fields": (
                    "user",
                    "product",
                    "package",
                    "group",
                    "price",
                    "status",
                )
            },
        ),
        (
            "Handling",
            {
                "fields": ("assigned_to", "assigned_at", "code", "code_masked"),
            },
        ),
        (
            "Resale",
            {
                "fields": ("sold_price", "sold_at"),
                "description": (
                    "What the customer resold this order for, recorded from "
                    "their orders page."
                ),
            },
        ),
        (
            "Buyer information",
            {
                "fields": ("buyer_info",),
                "description": (
                    "Details the buyer typed into the pre-order popup for "
                    "on-demand products that require extra information."
                ),
            },
        ),
    )

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "processing/",
                self.admin_site.admin_view(self.processing_view),
                name="accounts_order_processing",
            ),
        ]
        return custom + urls

    def processing_view(self, request):
        """Custom page to work through the on-demand orders."""
        orders = (
            Order.objects.filter(
                status__in=(OrderStatus.PENDING,)
            )
            .select_related("user", "package", "group", "assigned_to")
            .order_by("status", "created_at")
        )

        if request.method == "POST":
            order_id = request.POST.get("order_id")
            action = request.POST.get("action")
            order = Order.objects.filter(pk=order_id).first()
            if order is None:
                messages.error(request, "Order not found.")
            elif action == "take":
                assign_order(order, request.user)
                messages.success(request, f"Order #{order.pk} is yours now.")
            elif action == "status":
                status = request.POST.get("status")
                try:
                    change_status(
                        order,
                        status,
                        admin=request.user,
                        note=(request.POST.get("note") or "").strip(),
                    )
                    messages.success(request, f"Order #{order.pk} updated.")
                except ValueError as error:
                    messages.error(request, str(error))
            return HttpResponseRedirect("../processing/")

        context = {
            **self.admin_site.each_context(request),
            "title": "On-demand orders",
            "orders": orders,
            "statuses": OrderStatus.choices,
            "opts": self.model._meta,
        }
        return TemplateResponse(request, "admin/accounts/order/processing.html", context)

    @admin.display(description="Code")
    def code_state(self, obj):
        if obj.status == OrderStatus.REFUNDED:
            return "Money is refunded"
        if obj.status == OrderStatus.CANCELLED:
            return "Order is cancelled"
        return obj.code or "—"

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        if obj is not None and obj.status in (
            OrderStatus.REFUNDED,
            OrderStatus.CANCELLED,
        ):
            fieldsets = copy.deepcopy(fieldsets)
            for _, options in fieldsets:
                fields = options.get("fields", ())
                options["fields"] = tuple(
                    "code_state" if field == "code" else field for field in fields
                )
        return fieldsets

    def get_form(self, request, obj=None, change=False, **kwargs):
        form = super().get_form(request, obj, change=change, **kwargs)

        # The code is typed for on-demand orders; keep it a big textarea.
        code_field = form.base_fields.get("code")
        if code_field is not None:
            code_field.widget = forms.Textarea(
                attrs={
                    "rows": 25,
                    "cols": 80,
                    "style": (
                        "width:100%;box-sizing:border-box;"
                        "border:1px solid #94a3b8 !important;border-radius:8px;"
                        "padding:10px;background:transparent;color:inherit"
                    ),
                }
            )

        # A newly picked-up order defaults to the staff member handling it.
        assigned = form.base_fields.get("assigned_to")
        if assigned is not None and obj is not None and obj.assigned_to_id is None:
            assigned.initial = request.user.pk

        status_field = form.base_fields.get("status")
        if status_field is not None:
            if obj is not None and obj.package_id and obj.package.type != ItemType.DEMAND:
                status_field.choices = [(OrderStatus.DELIVERED, "Delivered")]
            else:
                status_field.choices = [
                    (value, label)
                    for value, label in OrderStatus.choices
                    if value in (
                        OrderStatus.PENDING,
                        OrderStatus.DELIVERED,
                        OrderStatus.REFUNDED,
                        OrderStatus.CANCELLED,
                    )
                ]
        return form

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        # A filled code means the customer can receive it: mark delivered.
        if obj.code and obj.code.strip() and obj.status != OrderStatus.DELIVERED:
            change_status(obj, OrderStatus.DELIVERED, admin=request.user)

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("user", "product", "package", "group")
        )

    @admin.display(description="Created at", ordering="created_at")
    def created_at_with_time(self, obj):
        value = obj.created_at
        if value is None:
            return "—"
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return value.strftime("%Y-%m-%d %H:%M:%S")

    @admin.display(description="Code")
    def code_with_toggle(self, obj):
        codes = obj.codes_list
        if not codes:
            return "—"

        # A quantity of three stores three lines; each gets its own mask,
        # reveal toggle and copy button so the column stays one row tall.
        # The mask and the full code live on ONE <code>: the toggle swaps its
        # text, so the full code is never a second visible node.
        parts = []
        for index, code in enumerate(codes):
            masked = (
                "•" * len(code) if len(code) <= 8 else f"{code[:4]}…{code[-4:]}"
            )
            label = f"code {index + 1}" if len(codes) > 1 else "code"
            parts.append(
                format_html(
                    '<span class="order-code-wrap">'
                    '<code class="order-code" data-mask="{}" data-full="{}" data-revealed="false">{}</code>'
                    '<button type="button" class="order-code-toggle" title="Show or hide {}" aria-label="Show or hide {}" aria-pressed="false">'
                    '<span class="material-symbols-outlined md-18">visibility</span></button>'
                    '<button type="button" class="copy-btn button" data-copy-code="{}" title="Copy {}" aria-label="Copy {}" style="cursor:pointer;line-height:0;padding:4px 8px">'
                    '<span class="material-symbols-outlined md-18">content_copy</span></button>'
                    "</span>",
                    masked,
                    code,
                    masked,
                    label,
                    label,
                    code,
                    label,
                    label,
                )
            )
        return format_html('<div class="order-code-list">{}</div>', mark_safe("<br>".join(parts)))

    @admin.display(description="Code")
    def code_masked(self, obj):
        return obj.code_masked

    @admin.action(description="Attach the next available code")
    def attach_code(self, request, queryset):
        attached = 0
        for order in queryset.filter(code="").select_related("package"):
            code = (
                PackageCode.objects.filter(
                    package=order.package, is_used=False
                )
                .order_by("created_at", "id")
                .first()
            )
            if code is None:
                continue
            code.is_used = True
            code.claimed_by = order.user
            code.claimed_at = order.created_at
            code.save(update_fields=["is_used", "claimed_by", "claimed_at"])
            order.code = code.code
            order.status = OrderStatus.DELIVERED
            order.save(update_fields=["code", "status"])
            attached += 1

        self.message_user(request, f"{attached} order(s) got a code.")


class DairaInline(TabularInline):
    model = Daira
    extra = 1
    fields = ("name", "is_active")
    autocomplete_fields = ()


class WilayaInline(TabularInline):
    model = Wilaya
    extra = 1
    fields = ("name", "is_active")
    autocomplete_fields = ()


@admin.register(Region)
class RegionAdmin(ModelAdmin):
    """The regions of the country and the dairas they hold.

    Dairas are attached one by one in the search box: the picked daira gets
    this region as its FK. The current members are loaded as a separate HTML
    fragment so a region with many dairas stays fast.
    """

    change_form_template = "admin/accounts/region/change_form.html"
    dairas_per_page = 5

    list_display = ("name", "dairas_count", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(dairas_count=Count("dairas"))

    @admin.display(ordering="dairas_count")
    def dairas_count(self, obj):
        return obj.dairas_count

    # --- AJAX endpoints for the daira picker ----------------------------------

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "<int:object_id>/dairas/",
                self.admin_site.admin_view(self.dairas_view),
                name="accounts_region_dairas",
            ),
            path(
                "<int:object_id>/search-dairas/",
                self.admin_site.admin_view(self.search_dairas),
                name="accounts_region_search_dairas",
            ),
            path(
                "<int:object_id>/add-daira/",
                self.admin_site.admin_view(self.add_daira),
                name="accounts_region_add_daira",
            ),
            path(
                "<int:object_id>/remove-daira/",
                self.admin_site.admin_view(self.remove_daira),
                name="accounts_region_remove_daira",
            ),
        ]
        return custom + urls

    def _region(self, request, object_id):
        region = get_object_or_404(Region, pk=object_id)
        if not self.has_change_permission(request, region):
            raise PermissionDenied
        return region

    def dairas_view(self, request, object_id):
        if request.method != "GET":
            raise PermissionDenied
        region = self._region(request, object_id)

        # One row per daira: a region holds dairas, so adding one shows one
        # row and removing it drops only that row.
        rows = list(
            region.dairas.select_related("wilaya").order_by("wilaya__name", "name")
        )

        html = render_to_string(
            "admin/accounts/region/dairas_fragment.html",
            {
                "region": region,
                "rows": rows,
                "per_page": self.dairas_per_page,
                "hidden_count": max(0, len(rows) - self.dairas_per_page),
            },
            request=request,
        )
        return HttpResponse(html)

    def search_dairas(self, request, object_id):
        if request.method != "GET":
            raise PermissionDenied
        region = self._region(request, object_id)
        term = request.GET.get("q", "").strip()

        results = []
        if len(term) >= 2:
            queryset = Daira.objects.filter(name__icontains=term).select_related(
                "wilaya"
            ).order_by("name")[:10]
            for daira in queryset:
                results.append(
                    {
                        "id": daira.id,
                        "name": daira.name,
                        "wilaya_id": daira.wilaya_id,
                        "wilaya": daira.wilaya.name,
                        "assigned": daira.region_id == region.id,
                    }
                )
        return JsonResponse({"results": results})

    def add_daira(self, request, object_id):
        if request.method != "POST":
            raise PermissionDenied
        region = self._region(request, object_id)
        daira = get_object_or_404(Daira, pk=request.POST.get("daira_id"))

        already = daira.region_id == region.id
        if not already:
            daira.region = region
            daira.save(update_fields=["region"])

        self.message_user(
            request,
            (
                f"{daira.name} is already in {region.name}."
                if already
                else f"Added {daira.name} to {region.name}."
            ),
            level=messages.INFO,
        )
        return JsonResponse({"ok": True, "already": already, "daira": daira.name})

    def remove_daira(self, request, object_id):
        if request.method != "POST":
            raise PermissionDenied
        region = self._region(request, object_id)
        daira = get_object_or_404(
            Daira, pk=request.POST.get("daira_id"), region=region
        )
        daira.region = None
        daira.save(update_fields=["region"])

        self.message_user(
            request, f"Removed {daira.name} from {region.name}.", level=messages.INFO
        )
        return JsonResponse({"ok": True})


@admin.register(Wilaya)
class WilayaAdmin(ModelAdmin):
    list_display = ("name", "dairas_count", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)
    inlines = (DairaInline,)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            dairas_count=Count("dairas")
        )

    @admin.display(ordering="dairas_count")
    def dairas_count(self, obj):
        return obj.dairas_count


@admin.register(Daira)
class DairaAdmin(ModelAdmin):
    list_display = ("name", "wilaya", "region", "is_active")
    list_filter = ("is_active", "wilaya", "region")
    search_fields = ("name", "wilaya__name", "region__name")
    autocomplete_fields = ("wilaya", "region")


@admin.register(Coupon)
class CouponAdmin(ModelAdmin):
    """The coupons of the customers.

    The staff fill in **either** a percentage **or** a discounted price: the
    other one is filled in for them, from the price of the product.
    """

    list_display = (
        "code",
        "user",
        "product",
        "percentage",
        "discount_price",
        "max_orders",
        "used_orders",
        "is_active",
        "expires_at",
        "created_at",
    )
    list_filter = ("is_active", "product")
    search_fields = ("code", "user__email", "user__username", "product__name")
    autocomplete_fields = ("user", "product")
    readonly_fields = ("code", "used_orders", "created_at")
    fieldsets = (
        (
            None,
            {
                "fields": ("user", "product", "code", "max_orders", "is_active"),
                "description": (
                    "The code is generated on its own. The coupon can be used "
                    "for as many orders as the limit says."
                ),
            },
        ),
        (
            "The discount",
            {
                "fields": ("percentage", "discount_price"),
                "description": (
                    "Fill in the percentage or the price the customer pays — "
                    "the other one is filled in for you."
                ),
            },
        ),
        ("Details", {"fields": ("expires_at", "used_orders", "created_at")}),
    )

    class Media:
        css = {"all": ("admin/css/coupon.css",)}
        js = ("admin/js/coupon.js",)


@admin.register(Referral)
class ReferralAdmin(ModelAdmin):
    """What the customers earned from the customers they referred."""

    list_display = (
        "referrer",
        "referred",
        "order",
        "amount",
        "percentage",
        "created_at",
    )
    list_filter = ("created_at",)
    search_fields = ("referrer__email", "referred__email", "order__product_name")
    autocomplete_fields = ("referrer", "referred", "order")
    readonly_fields = ("created_at",)

    def has_add_permission(self, request):
        # The rows are written by the order signal, never by hand.
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Credit)
class CreditAdmin(ModelAdmin):
    list_display = ("id", "user", "kind", "amount", "note", "order", "created_by", "created_at")
    list_filter = ("kind", "created_at")
    search_fields = ("user__email", "user__username", "note")
    autocomplete_fields = ("user", "order", "created_by")
    readonly_fields = ("created_at",)

    fieldsets = (
        (
            None,
            {
                "fields": ("user", "kind", "amount", "note"),
                "description": (
                    "More credit adds to the balance; Credit payment takes it "
                    "away (never below zero). Free spend increases what the "
                    "customer owes and leaves the balance alone. Free spend, "
                    "Top-up and Referral rows are written by the app itself "
                    "and are not offered here."
                ),
            },
        ),
        # order / created_by / created_at stay on the model and in the list,
        # they are just not part of this form.
    )

    def get_form(self, request, obj=None, change=False, **kwargs):
        form = super().get_form(request, obj, change=change, **kwargs)

        # Free spend is written by checkout, Top-up by the grant signal and
        # Referral by the referral program, so an admin never picks them by
        # hand. Rows that already carry one keep it in the list, otherwise
        # saving them would fail.
        kind_field = form.base_fields.get("kind")
        if kind_field is not None:
            automatic = {CreditKind.DEBT, CreditKind.TOPUP, CreditKind.REFERRAL}
            current = obj.kind if obj is not None else None
            kind_field.choices = [
                (value, label)
                for value, label in CreditKind.choices
                if value not in automatic or value == current
            ]

        return form

    def save_model(self, request, obj, form, change):
        if obj.created_by_id is None:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("user", "order", "created_by")


class TransactionKindFilter(admin.SimpleListFilter):
    """Only the two transaction kinds the staff work with by hand.

    The other kinds are written by the app (an order purchase, a referral
    payout): their rows stay in the database but are hidden from this admin.
    """

    title = "kind"
    parameter_name = "kind"

    def lookups(self, request, model_admin):
        return (
            (TransactionKind.ORDER, TransactionKind.ORDER.label),
            (TransactionKind.REFUND, TransactionKind.REFUND.label),
        )

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(kind=self.value())
        return queryset


@admin.register(Transaction)
class TransactionAdmin(ModelAdmin):
    list_display = (
        "id",
        "user",
        "kind",
        "amount",
        "balance_after",
        "method",
        "created_by",
        "created_at",
    )
    list_filter = (TransactionKindFilter, "method")
    search_fields = ("user__email", "user__username", "note")
    autocomplete_fields = ("user", "created_by")
    readonly_fields = ("balance_after", "created_at")

    fieldsets = (
        (
            None,
            {
                "fields": ("user", "kind", "amount", "method", "note"),
                "description": (
                    "Only the topup and refund kinds are handled here; the "
                    "other kinds are written by the app."
                ),
            },
        ),
        ("Details", {"fields": ("balance_after", "created_by", "created_at")}),
    )

    def get_form(self, request, obj=None, change=False, **kwargs):
        form = super().get_form(request, obj, change=change, **kwargs)

        # The other kinds are written by the app, so an admin never picks
        # them by hand. Rows that already carry one keep it in the form.
        kind_field = form.base_fields.get("kind")
        if kind_field is not None:
            allowed = {TransactionKind.ORDER, TransactionKind.REFUND}
            current = obj.kind if obj is not None else None
            kind_field.choices = [
                (value, label)
                for value, label in TransactionKind.choices
                if value in allowed or value == current
            ]

        return form

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .filter(kind__in=(TransactionKind.ORDER, TransactionKind.REFUND))
            .select_related("user", "created_by")
        )

    @admin.display(ordering="-created_at")
    def created_at(self, obj):
        if obj.created_at is None:
            return "—"
        return obj.created_at.strftime("%Y-%m-%d %H:%M:%S")
