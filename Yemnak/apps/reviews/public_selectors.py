from django.db.models import Avg, Count

from .models import Review
from .services import RatingSummary


def get_visible_service_reviews(*, service):

    return (
        Review.objects.filter(
            booking__service=service,
            is_visible=True,
        )
        .only(
            "rating",
            "comment",
            "created_at",
        )
        .order_by("-created_at", "-pk")
    )


def get_service_rating_summaries(*, service_ids):

    service_ids = list(dict.fromkeys(service_ids))

    summaries = {
        service_id: RatingSummary()
        for service_id in service_ids
    }

    if not service_ids:
        return summaries

    rows = (
        Review.objects.filter(
            booking__service_id__in=service_ids,
            is_visible=True,
        )
        .order_by()
        .values("booking__service_id")
        .annotate(
            average=Avg("rating"),
            count=Count("pk"),
        )
    )

    for row in rows:

        summaries[row["booking__service_id"]] = RatingSummary(
            average=round(row["average"], 1),
            count=row["count"],
        )

    return summaries
