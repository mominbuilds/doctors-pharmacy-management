from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import render
from django.utils import timezone

from accounts.permissions import pharmacy_admin_required
from billing.models import Sale, Payment, SaleBatchAllocation
from purchases.models import Purchase


@login_required
@pharmacy_admin_required
def financial_reports(request):
    today = timezone.localdate()
    period = request.GET.get("period", "month")

    # Calculate the selected reporting period.
    if period == "today":
        start_date = end_date = today
        period_label = "Today"

    elif period == "yesterday":
        start_date = end_date = today - timedelta(days=1)
        period_label = "Yesterday"

    elif period == "week":
        start_date = today - timedelta(days=today.weekday())
        end_date = today
        period_label = "This Week"

    elif period == "last_week":
        this_monday = today - timedelta(days=today.weekday())
        start_date = this_monday - timedelta(days=7)
        end_date = this_monday - timedelta(days=1)
        period_label = "Last Week"

    elif period == "month":
        start_date = today.replace(day=1)
        end_date = today
        period_label = "This Month"

    elif period == "last_month":
        first_day_this_month = today.replace(day=1)
        end_date = first_day_this_month - timedelta(days=1)
        start_date = end_date.replace(day=1)
        period_label = "Last Month"

    elif period == "year":
        start_date = today.replace(month=1, day=1)
        end_date = today
        period_label = "This Year"

    elif period == "last_year":
        start_date = today.replace(year=today.year - 1, month=1, day=1)
        end_date = today.replace(year=today.year - 1, month=12, day=31)
        period_label = "Last Year"

    elif period == "custom":
        try:
            start_date = datetime.strptime(
                request.GET.get("start", ""), "%Y-%m-%d"
            ).date()
            end_date = datetime.strptime(
                request.GET.get("end", ""), "%Y-%m-%d"
            ).date()

            if start_date > end_date or end_date > today:
                raise ValueError("Invalid date range")

            period_label = "Custom Range"

        except (TypeError, ValueError):
            period = "month"
            start_date = today.replace(day=1)
            end_date = today
            period_label = "This Month"

    else:
        period = "month"
        start_date = today.replace(day=1)
        end_date = today
        period_label = "This Month"

    sales = Sale.objects.filter(
        status=Sale.Status.COMPLETED,
        sold_at__date__gte=start_date,
        sold_at__date__lte=end_date,
    )

    sales_totals = sales.aggregate(
        subtotal=Sum("subtotal"),
        discounts=Sum("discount"),
        net_sales=Sum("total_amount"),
    )

    subtotal = sales_totals["subtotal"] or Decimal("0.00")
    discounts = sales_totals["discounts"] or Decimal("0.00")
    net_sales = sales_totals["net_sales"] or Decimal("0.00")

    allocations = SaleBatchAllocation.objects.filter(
        sale_item__sale__in=sales
    )
    cogs = allocations.aggregate(
        total=Sum("total_cost")
    )["total"] or Decimal("0.00")

    gross_profit = net_sales - cogs

    payments = Payment.objects.filter(
        received_at__date__gte=start_date,
        received_at__date__lte=end_date,
        sale__status=Sale.Status.COMPLETED,
    )

    payments_total = payments.aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")

    payment_methods = payments.values("method").annotate(
        total=Sum("amount")
    ).order_by("method")

    method_labels = dict(Payment.Method.choices)

    payment_breakdown = [
        {
            "label": method_labels.get(item["method"], item["method"]),
            "total": item["total"],
        }
        for item in payment_methods
    ]

    outstanding = Decimal("0.00")
    unpaid_invoice_count = 0

    for sale in sales.prefetch_related("payments"):
        balance = max(
            sale.total_amount - sum(
                (payment.amount for payment in sale.payments.all()),
                Decimal("0.00"),
            ),
            Decimal("0.00"),
        )

        if balance > 0:
            outstanding += balance
            unpaid_invoice_count += 1

    purchases = Purchase.objects.filter(
        status=Purchase.Status.POSTED,
        posted_at__date__gte=start_date,
        posted_at__date__lte=end_date,
    ).prefetch_related("items")

    purchase_expenditure = sum(
        (purchase.total_amount for purchase in purchases),
        Decimal("0.00"),
    )

    context = {
        "period": period,
        "today": today,
        "period_label": period_label,
        "start_date": start_date,
        "end_date": end_date,
        "subtotal": subtotal,
        "discounts": discounts,
        "net_sales": net_sales,
        "payments_total": payments_total,
        "payment_breakdown": payment_breakdown,
        "cogs": cogs,
        "gross_profit": gross_profit,
        "outstanding": outstanding,
        "unpaid_invoice_count": unpaid_invoice_count,
        "purchase_expenditure": purchase_expenditure,
        "sales_count": sales.count(),
        "payment_count": payments.count(),
        "purchase_count": purchases.count(),
    }

    return render(request, "reports/financial_reports.html", context)
