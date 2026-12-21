from decimal import Decimal

from django.db import models
import uuid


class Destination(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200, unique=True)
    description = models.TextField()
    map_url = models.URLField(
        max_length=500,
        blank=True,
        null=True,
        help_text="Google Maps or any map embed/share URL",
    )
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        blank=True,
        null=True,
        help_text="Decimal latitude, e.g. 5.603717",
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        blank=True,
        null=True,
        help_text="Decimal longitude, e.g. -0.186964",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class DestinationImage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    destination = models.ForeignKey(
        Destination,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image = models.ImageField(upload_to="destinations/images/")
    caption = models.CharField(max_length=200, blank=True, null=True)
    is_cover = models.BooleanField(default=False, help_text="Mark as the hero/cover image")
    order = models.PositiveIntegerField(default=0, help_text="Display order (lower = first)")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "uploaded_at"]

    def __str__(self):
        return f"Image for {self.destination.name} ({'cover' if self.is_cover else f'order {self.order}'})"

    def save(self, *args, **kwargs):
        # Ensure only one cover image per destination
        if self.is_cover:
            DestinationImage.objects.filter(destination=self.destination, is_cover=True).exclude(pk=self.pk).update(is_cover=False)
        super().save(*args, **kwargs)


class TravelPackage(models.Model):
    class Category(models.TextChoices):
        LUXURY_TRAVEL = "luxury_travel", "Luxury Travel"
        NIGHTLIFE = "nightlife", "Nightlife & Entertainment"
        CULTURAL = "cultural", "Cultural Immersion"
        CULINARY = "culinary", "Culinary Experiences"
        FASHION = "fashion", "Fashion & Lifestyle"
        CORPORATE = "corporate", "Corporate & Group"
        BESPOKE = "bespoke", "Bespoke Concierge"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    category = models.CharField(max_length=30, choices=Category.choices)
    description = models.TextField()
    highlights = models.JSONField(default=list, help_text="List of key highlights")
    whats_included = models.JSONField(
        default=list,
        blank=True,
        help_text="What is included in the package, e.g. ['Beverages', 'Lunch', 'Hotel pickup']",
    )
    destinations = models.ManyToManyField(
        Destination,
        related_name="packages",
        blank=True,
    )
    duration_days = models.PositiveIntegerField()
    max_guests = models.PositiveIntegerField(
        default=10, help_text="Most guests a single booking can hold.",
    )
    min_group_size = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="Minimum planning group for the tour to run (display only, e.g. 30). "
                  "Leave empty to hide.",
    )
    capacity = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="Total guests this tour can take across all bookings. Checkout refuses "
                  "once reached. Leave empty for unlimited. (Day tours use per-departure seats.)",
    )

    # ── Pricing ───────────────────────────────────────────────────────────────
    # Each option has a min price; max is optional (null = exact / "from" price).
    # Shared is required — it is the entry-level / best-value option.
    # Nullable: packages that sell through PackageOptions (hotel × occupancy)
    # don't use the flat tier columns at all.
    price_shared = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="Shared / Couples price (Best Value). Leave empty for option-based packages.",
    )
    price_private = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="Private (Solo) price",
    )
    price_vip = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="VIP price",
    )

    whats_excluded = models.JSONField(
        default=list,
        blank=True,
        help_text="What is NOT included, e.g. ['International flights', 'Travel insurance']",
    )

    currency = models.CharField(max_length=3, default="GHS")

    # For option-based packages these are the TOUR DATES (start / end) —
    # the single place event dates live.
    available_from = models.DateField(null=True, blank=True, help_text="Tour start date (first bookable date for legacy packages)")
    available_to = models.DateField(null=True, blank=True, help_text="Tour end date (last bookable date for legacy packages)")

    # ── Commercial terms for option-based packages ────────────────────────────
    early_bird_deadline = models.DateTimeField(
        null=True, blank=True,
        help_text="Early-bird option prices apply to bookings created before this moment.",
    )
    allow_installments = models.BooleanField(
        default=False,
        help_text="Allow customers to secure a booking with a deposit and pay the balance later.",
    )
    deposit_minimum = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="Minimum deposit (in package currency) that confirms an installment booking.",
    )

    class DepositUnit(models.TextChoices):
        PER_BOOKING = "per_booking", "Per booking (one deposit, whatever the guest count)"
        PER_TRAVELLER = "per_traveller", "Per traveller (× guests, each capped at their share)"

    deposit_unit = models.CharField(
        max_length=14, choices=DepositUnit.choices, default=DepositUnit.PER_BOOKING,
        help_text="How the minimum deposit scales with guests. Per traveller charges "
                  "the minimum for each guest, capped at that guest's share of the "
                  "total (so a $878 guest pays $878, never the $1,000 minimum).",
    )
    accommodation_deposit_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=50,
        help_text="Component pricing only: share of each room's price paid at booking to secure it. "
                  "Core tickets, experiences and transfers are always paid in full.",
    )
    final_payment_deadline = models.DateField(
        null=True, blank=True,
        help_text="Installment balances must be fully paid by this date. "
                  "Editing this applies to ALL bookings without a per-booking override.",
    )

    # ── Charging (Paystack Ghana settles GHS only) ────────────────────────────
    # Non-GHS packages (e.g. USD) convert every gateway charge to GHS at
    # PAYMENT time. The booking ledger stays in the package currency — only
    # the charge converts, and the applied rate is snapshotted per payment.
    class FxMode(models.TextChoices):
        LIVE = "live", "Live market rate (+ margin)"
        MANUAL = "manual", "Manual rate only"

    fx_mode = models.CharField(
        max_length=10,
        choices=FxMode.choices,
        default=FxMode.LIVE,
        help_text="Live: fetch the current market rate automatically (manual rate is the "
                  "emergency fallback). Manual: always use the rate below.",
    )
    fx_margin_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("1.50"),
        help_text="Percent added on top of the live market rate to absorb volatility "
                  "between charge and settlement. Defaults to 1.50. Ignored in manual mode.",
    )
    charge_exchange_rate = models.DecimalField(
        max_digits=12, decimal_places=4, null=True, blank=True,
        help_text="GHS per 1 unit of the package currency (e.g. 15.5000 for USD→GHS). "
                  "In live mode this is only the fallback when the rate feed is down.",
    )

    # ── Visa add-on (non-refundable third-party cost) ─────────────────────────
    visa_addon_enabled = models.BooleanField(default=False)
    visa_fee = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="Visa-on-arrival fee per guest, in package currency.",
    )
    visa_info = models.TextField(
        blank=True, null=True,
        help_text="Guidance shown to guests about the visa process.",
    )

    # ── Refund policy tiers ───────────────────────────────────────────────────
    # Ordered list of {"min_days": int, "percent": int}: the first tier whose
    # min_days <= days-before-departure applies... tiers are matched from most
    # to least days. Snapshotted onto each booking at creation — editing this
    # never changes existing customers' contractual terms.
    refund_tiers = models.JSONField(
        default=list, blank=True,
        help_text='Refund tiers, e.g. [{"min_days": 60, "percent": 90}, '
                  '{"min_days": 30, "percent": 60}, {"min_days": 14, "percent": 40}, '
                  '{"min_days": 0, "percent": 0}]',
    )
    # ── Day tours ─────────────────────────────────────────────────────────────
    # Flat per-person, single-day experiences that run on scheduled Saturdays
    # (see TourDeparture). They reuse the legacy flat-price booking flow; the
    # chosen departure date becomes the booking's travel_date.
    is_day_tour = models.BooleanField(
        default=False,
        help_text="Flat per-person single-day tour with scheduled departure dates.",
    )
    price_usd_estimate = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="Optional ~USD figure shown alongside the GHS price (display only, "
                  "never charged). e.g. 65 to show 'GHS 750 / ~$65'.",
    )

    # ── Pricing model ─────────────────────────────────────────────────────────
    # How this package is priced/booked. Existing packages keep their behaviour:
    #   option_based  → base price comes from the chosen PackageOption (flagship)
    #   flat          → base price is price_shared (day tours / legacy tiers)
    #   core_plus_addons → mandatory base_price_per_person + configurable add-ons
    #                      (PackageAddon) with rule-based, non-stacking discounts
    #                      (PackageDiscountRule). e.g. the Michael Blackson package.
    class PricingModel(models.TextChoices):
        OPTION_BASED = "option_based", "Option-based (hotel × occupancy)"
        FLAT = "flat", "Flat per-person (day tour / legacy)"
        CORE_PLUS_ADDONS = "core_plus_addons", "Core tour + optional add-ons"
        COMPONENT = "component", "Core per traveller + rooms per unit + experiences per guest"

    pricing_model = models.CharField(
        max_length=20, choices=PricingModel.choices, default=PricingModel.FLAT,
        help_text="option_based = priced by hotel option; flat = price_shared; "
                  "core_plus_addons = mandatory base + configurable add-ons + bundle discounts.",
    )
    base_price_per_person = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="Mandatory Core Tour price per person — used only by the "
                  "'core_plus_addons' pricing model (e.g. 878.00).",
    )

    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_featured", "-created_at"]

    def __str__(self):
        return self.title

    def upcoming_departures(self):
        """Active, not-yet-past departures with seats left, soonest first."""
        from django.utils import timezone
        return [
            d for d in self.departures.filter(is_active=True, date__gte=timezone.now().date()).order_by("date")
            if not d.is_full
        ]

    def guests_booked(self) -> int:
        """Guests holding a place: confirmed/completed bookings, plus pending
        ones that are paid or still inside the checkout window."""
        from datetime import timedelta
        from django.conf import settings
        from django.db.models import Q, Sum
        from django.utils import timezone

        ttl = timedelta(hours=getattr(settings, "PENDING_BOOKING_TTL_HOURS", 24))
        holding = Q(status__in=("confirmed", "completed")) | (
            Q(status="pending") & (Q(amount_paid__gt=0) | Q(created_at__gte=timezone.now() - ttl))
        )
        return self.bookings.filter(holding).aggregate(n=Sum("num_guests"))["n"] or 0

    @property
    def spots_left(self):
        """None = unlimited."""
        if self.capacity is None:
            return None
        return max(self.capacity - self.guests_booked(), 0)

    @property
    def has_options(self):
        """Option-based packages use the new hotel/occupancy booking flow."""
        return self.options.filter(is_active=True).exists()

    @property
    def early_bird_active(self):
        from django.utils import timezone
        return bool(self.early_bird_deadline and timezone.now() <= self.early_bird_deadline)

    @property
    def from_price(self):
        """Cheapest current entry price — option-based, core base, or legacy tier."""
        prices = [
            (o.early_bird_price_per_person if self.early_bird_active and o.early_bird_price_per_person else o.price_per_person)
            for o in self.options.all() if o.is_active
        ]
        if prices:
            return min(prices)
        if self.pricing_model in (self.PricingModel.CORE_PLUS_ADDONS, self.PricingModel.COMPONENT) and self.base_price_per_person is not None:
            return self.base_price_per_person
        return self.price_shared


class PackageOption(models.Model):
    """
    A bookable variant of an option-based package: hotel × occupancy with its
    own standard and early-bird per-person prices. Edited inline on the
    package admin page — for the flagship tour this is 4 rows
    (Four Points/Marriott × single/double).
    """

    class Occupancy(models.TextChoices):
        SINGLE = "single", "Single Occupancy"
        DOUBLE = "double", "Couple / Double Occupancy"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(
        TravelPackage,
        on_delete=models.CASCADE,
        related_name="options",
    )
    hotel_name = models.CharField(max_length=200, help_text="e.g. 'Four Points by Sheraton'")
    star_rating = models.PositiveSmallIntegerField(default=4, help_text="Hotel star rating, e.g. 4 or 5")
    hotel_image = models.ImageField(upload_to="packages/hotels/", null=True, blank=True)
    occupancy = models.CharField(max_length=10, choices=Occupancy.choices)
    price_per_person = models.DecimalField(
        max_digits=12, decimal_places=2,
        help_text="Standard price per person, in the package currency.",
    )
    early_bird_price_per_person = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="Discounted per-person price while the package's early-bird deadline has not passed.",
    )
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0, help_text="Display order (lower = first)")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "hotel_name", "occupancy"]
        constraints = [
            models.UniqueConstraint(
                fields=["package", "hotel_name", "occupancy"],
                name="unique_option_per_hotel_occupancy",
            ),
        ]

    def __str__(self):
        return f"{self.hotel_name} ({self.star_rating}★) — {self.get_occupancy_display()}"

    @property
    def guests_per_booking(self):
        return 2 if self.occupancy == self.Occupancy.DOUBLE else 1

    def effective_price(self, at=None):
        """(per-person price, early_bird_applied) at the given moment."""
        from django.utils import timezone
        at = at or timezone.now()
        early_bird_ok = (
            self.early_bird_price_per_person is not None
            and self.package.early_bird_deadline is not None
            and at <= self.package.early_bird_deadline
        )
        if early_bird_ok:
            return self.early_bird_price_per_person, True
        return self.price_per_person, False


class TourDeparture(models.Model):
    """
    A scheduled date a day tour runs. A package has many — this is how
    'every other Saturday' and one-off Saturdays are expressed: the operator
    adds each bookable date (optionally with a seat cap). The chosen departure
    becomes the booking's travel_date; `seats_taken` is incremented at booking
    time under a row lock so a departure never oversells.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(
        TravelPackage,
        on_delete=models.CASCADE,
        related_name="departures",
    )
    date = models.DateField(help_text="The Saturday (or any day) this tour runs.")
    capacity = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="Maximum guests for this departure. Leave blank for unlimited.",
    )
    seats_taken = models.PositiveIntegerField(default=0, editable=False)
    is_active = models.BooleanField(default=True)
    note = models.CharField(max_length=200, blank=True, null=True,
                            help_text="Optional label, e.g. 'Limited spots' or 'Holiday special'.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(fields=["package", "date"], name="unique_departure_per_package_date"),
        ]

    def __str__(self):
        return f"{self.package.title} — {self.date:%b %d, %Y}"

    @property
    def seats_left(self):
        if self.capacity is None:
            return None  # unlimited
        return max(self.capacity - self.seats_taken, 0)

    @property
    def is_full(self):
        return self.capacity is not None and self.seats_taken >= self.capacity


class PackageImage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(
        TravelPackage,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image = models.ImageField(upload_to="packages/images/")
    caption = models.CharField(max_length=200, blank=True, null=True)
    is_cover = models.BooleanField(default=False, help_text="Mark as the hero/cover image")
    order = models.PositiveIntegerField(default=0, help_text="Display order (lower = first)")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "uploaded_at"]

    def __str__(self):
        return f"Image for {self.package.title} ({'cover' if self.is_cover else f'order {self.order}'})"

    def save(self, *args, **kwargs):
        # Ensure only one cover image per package
        if self.is_cover:
            PackageImage.objects.filter(package=self.package, is_cover=True).exclude(pk=self.pk).update(is_cover=False)
        super().save(*args, **kwargs)


class PackageVideo(models.Model):
    """A promotional video for a package: either an uploaded file or an external
    embed URL (YouTube/Vimeo). A poster image shows before playback."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(
        TravelPackage,
        on_delete=models.CASCADE,
        related_name="videos",
    )
    video = models.FileField(
        upload_to="packages/videos/", blank=True, null=True,
        help_text="Upload an MP4/WebM. Leave blank if using an external URL instead.",
    )
    video_url = models.URLField(
        blank=True, null=True,
        help_text="Optional external video URL (YouTube/Vimeo) — used when no file is uploaded.",
    )
    poster = models.ImageField(
        upload_to="packages/video-posters/", blank=True, null=True,
        help_text="Optional thumbnail shown before the video plays.",
    )
    caption = models.CharField(max_length=200, blank=True, null=True)
    order = models.PositiveIntegerField(default=0, help_text="Display order (lower = first)")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "uploaded_at"]

    def __str__(self):
        return f"Video for {self.package.title} (order {self.order})"


class PackageAddonGroup(models.Model):
    """A set of add-ons the customer chooses from, e.g. 'Accra Accommodation'
    (pick one) or 'Experiences' (pick any). Used by the core_plus_addons
    pricing model. Ungrouped add-ons are independent multi-selects."""

    class Selection(models.TextChoices):
        SINGLE = "single", "Pick one (mutually exclusive)"
        MULTI = "multi", "Pick any"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(TravelPackage, on_delete=models.CASCADE, related_name="addon_groups")
    name = models.CharField(max_length=120, help_text="e.g. 'Accra Accommodation'")
    selection = models.CharField(max_length=10, choices=Selection.choices, default=Selection.SINGLE)
    required = models.BooleanField(
        default=False,
        help_text="Must the customer choose one? Leave off for optional groups "
                  "(include a $0 'No Hotel' default add-on so a null choice stays valid).",
    )
    pick_count = models.PositiveSmallIntegerField(
        null=True, blank=True,
        help_text="Pick-any groups only: the customer must choose exactly this many "
                  "(e.g. 4 Enzo events). Leave empty for any number.",
    )
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return f"{self.package.title} — {self.name} ({self.selection})"


class PackageAddon(models.Model):
    """A configurable, optional line item added on top of a package's base price.
    Supersedes the hard-coded visa add-on. Grouped add-ons follow their group's
    single/multi selection rule; ungrouped add-ons are independent."""

    class Unit(models.TextChoices):
        PER_PERSON = "per_person", "Per person (× guests)"
        PER_BOOKING = "per_booking", "Per booking (flat)"
        PER_VEHICLE = "per_vehicle", "Per vehicle (component model: guests share up to vehicle capacity)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(TravelPackage, on_delete=models.CASCADE, related_name="addons")
    group = models.ForeignKey(
        PackageAddonGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name="addons",
    )
    code = models.SlugField(help_text="Stable machine code, e.g. 'hotel_mid', 'enzo_vip'.")
    name = models.CharField(max_length=200, help_text="Customer-facing label.")
    description = models.CharField(max_length=300, blank=True, null=True)
    price = models.DecimalField(max_digits=12, decimal_places=2, help_text="In the package currency.")
    unit = models.CharField(max_length=12, choices=Unit.choices, default=Unit.PER_PERSON)
    is_default = models.BooleanField(
        default=False, help_text="Pre-selected in its group (e.g. a $0 'No Hotel').",
    )
    refundable = models.BooleanField(
        default=True, help_text="Untick for non-refundable components (excluded from refunds).",
    )
    adults_only = models.BooleanField(default=False, help_text="Guests must confirm they are 18 or over.")
    requires_stay = models.BooleanField(
        default=False, help_text="Only for guests staying in Azura accommodation (e.g. airport transfers).",
    )
    vehicle_capacity = models.PositiveSmallIntegerField(default=2, help_text="Per vehicle unit only: guests per vehicle.")
    needs_date = models.BooleanField(
        default=False,
        help_text="Core + add-ons only: the customer picks the date for this experience, inside the "
                  "tour dates and never sooner than the day after tomorrow.",
    )
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["package", "code"], name="unique_addon_code_per_package"),
        ]

    def __str__(self):
        return f"{self.package.title} — {self.name} ({self.price} {self.get_unit_display()})"


class StayType(models.Model):
    """An accommodation product for the component pricing model, priced per
    unit per night: a unit is charged once whatever its occupancy, for a fixed
    block of nights (Change Request v4: Airbnb 5, Four Points 4)."""

    class Kind(models.TextChoices):
        AIRBNB = "airbnb", "Airbnb"
        HOTEL = "hotel", "Hotel"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(TravelPackage, on_delete=models.CASCADE, related_name="stay_types")
    code = models.SlugField(help_text="Stable machine code, e.g. 'airbnb_1bed'.")
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    capacity = models.PositiveSmallIntegerField(help_text="Maximum occupants per unit.")
    min_occupancy = models.PositiveSmallIntegerField(
        default=1, help_text="e.g. 2 for a couple room that must be shared.",
    )
    price_per_night = models.DecimalField(max_digits=12, decimal_places=2, help_text="Per unit, package currency.")
    nights = models.PositiveSmallIntegerField(
        default=4, help_text="Fixed package block; no single-night sales. Stay-only: the minimum nights.",
    )
    on_sale = models.BooleanField(default=False, help_text="Off until the rate and inclusions are confirmed.")
    note = models.CharField(max_length=300, blank=True, help_text="Customer-facing status, e.g. 'Rate awaiting confirmation'.")
    # Stay only (client, 26 and 28 Oct 2026): Airbnbs without the event, from
    # their own units, on dates the guest chooses inside a window.
    stay_only = models.BooleanField(default=False, help_text="Sold only as a stay without the event, never with Core.")
    check_in = models.DateField(null=True, blank=True,
                                help_text="Stay-only: the earliest check-in. Blank = the tour start date.")
    check_out_by = models.DateField(null=True, blank=True, help_text="Stay-only: the latest check-out.")
    # Shown on the Stays page (Change Request v4 §1). Display only: not part of the price list.
    bedding = models.CharField(max_length=200, blank=True, help_text="e.g. 'One king bed' or '2 queen beds'.")
    amenities = models.TextField(blank=True, help_text="One per line, e.g. Wi-Fi, air conditioning, pool.")
    breakfast = models.CharField(max_length=200, blank=True, help_text="e.g. 'Not included' or 'Buffet breakfast included'.")
    location = models.CharField(max_length=200, blank=True, help_text="Area and what's nearby, e.g. 'Airport Residential, 10 min to Osu'.")
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["package", "code"], name="unique_stay_code_per_package"),
        ]

    def __str__(self):
        return f"{self.name} ({self.price_per_night}/night, max {self.capacity})"

    def units_available(self, now=None, hold_token=""):
        """Free units, plus any this checkout already holds (its own hold is not competition)."""
        from django.utils import timezone
        now = now or timezone.now()
        free = RoomUnit.objects.available(now).filter(stay_type=self).count()
        if not hold_token or self.stay_only:  # stay-only units are always free here; dates decide
            return free
        return free + self.units.filter(hold_token=hold_token, booking__isnull=True, held_until__gt=now).count()


class StayImage(models.Model):
    """An approved property photo for the Stays page; alt text is required (accessibility)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    stay_type = models.ForeignKey(StayType, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="stays/images/")
    alt_text = models.CharField(max_length=200, help_text="What the photo shows, e.g. 'Bedroom with king bed and city view'.")
    order = models.PositiveIntegerField(default=0, help_text="Lower first; the first photo is the card cover.")

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.alt_text


class RoomUnitQuerySet(models.QuerySet):
    def available(self, now=None):
        """Free = not blocked, not sold, and any hold has run out. An expired
        hold needs no sweeper to stop blocking a sale."""
        from django.utils import timezone
        now = now or timezone.now()
        # Dated rows are stay-only bookings of a unit, never a unit to sell.
        return self.filter(blocked=False, check_in__isnull=True).filter(
            models.Q(booking__isnull=True) | models.Q(held_until__isnull=False)
        ).exclude(held_until__gt=now)


class RoomUnit(models.Model):
    """One sellable room/apartment, allocated for the whole stay.

    State lives on the row: booking set + held_until empty = sold; held_until
    in the future = held (checkout hold, or an unpaid booking's window);
    otherwise free. Claims lock the row (select_for_update)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    stay_type = models.ForeignKey(StayType, on_delete=models.CASCADE, related_name="units")
    label = models.CharField(max_length=60, help_text="e.g. 'Airbnb 1-bed A'.")
    blocked = models.BooleanField(default=False, help_text="Stop selling this unit.")
    booking = models.ForeignKey(
        "bookings.Booking", on_delete=models.SET_NULL, null=True, blank=True, related_name="room_units",
    )
    hold_token = models.CharField(max_length=40, blank=True, db_index=True)
    held_until = models.DateTimeField(null=True, blank=True)
    # Stay-only Airbnbs are booked by date: the unit itself stays undated and
    # each stay is its own row with the same label (bookings.services.claim_dated).
    check_in = models.DateField(null=True, blank=True)
    check_out = models.DateField(null=True, blank=True)

    objects = RoomUnitQuerySet.as_manager()

    class Meta:
        ordering = ["stay_type__order", "label"]

    def __str__(self):
        return self.label


class PackageDiscountRule(models.Model):
    """A bundle discount: applies `percent` off the subtotal when EVERY add-on in
    `required_addons` is in the cart. Discounts never stack — the pricing engine
    applies only the single highest qualifying rule (max percent wins). This
    reproduces the doc's 5/7/10/12/15% ladder with no negative conditions.

    Component model: GROUP_ACCOMMODATION rules take `percent` off the whole
    price (Core, rooms, experiences, transfers) once the group has
    `min_travellers`, linked bookings counted together; the highest
    qualifying rule wins (client decision 26 Oct 2026, replacing v4 §5's
    accommodation-only scope). The code name is kept for existing rows."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(TravelPackage, on_delete=models.CASCADE, related_name="discount_rules")
    class Scope(models.TextChoices):
        CART = "cart", "Whole cart, highest rule wins (core + add-ons model)"
        GROUP_ACCOMMODATION = "group_accommodation", "Group size, whole price (component model)"

    name = models.CharField(max_length=200, help_text="e.g. 'Core + Mid-Tier Hotel + all extras'")
    scope = models.CharField(max_length=20, choices=Scope.choices, default=Scope.CART)
    percent = models.DecimalField(max_digits=5, decimal_places=2, help_text="e.g. 10.00 for 10%.")
    min_travellers = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Group accommodation rules: smallest qualifying group.",
    )
    required_addons = models.ManyToManyField(
        PackageAddon, related_name="discount_rules", blank=True,
        help_text="Whole-cart rules: ALL of these must be in the cart for the rule to qualify.",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-percent"]

    def __str__(self):
        return f"{self.package.title} — {self.name} ({self.percent}%)"


class PackageFAQ(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(
        TravelPackage,
        on_delete=models.CASCADE,
        related_name="faqs",
    )
    topic = models.CharField(max_length=40, blank=True, help_text="Groups the FAQ page, e.g. 'Trip', 'Stays', 'Payments'.")
    question = models.CharField(max_length=300)
    answer = models.TextField()
    order = models.PositiveIntegerField(default=0, help_text="Display order (lower = first)")

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"FAQ: {self.question[:60]}"


class Itinerary(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(
        TravelPackage,
        on_delete=models.CASCADE,
        related_name="itineraries",
    )
    day = models.PositiveIntegerField(help_text="Day number in the trip, e.g. 1, 2, 3")
    title = models.CharField(max_length=200, help_text="e.g. 'Arrival & Welcome Dinner'")
    description = models.TextField(help_text="Full narrative of the day's experience")
    activities = models.JSONField(
        default=list,
        help_text="Ordered list of activities, e.g. ['Airport pickup', 'Hotel check-in']",
    )
    notes = models.TextField(
        blank=True,
        null=True,
        help_text="Optional tips or special instructions for the day",
    )

    class Meta:
        ordering = ["package", "day"]
        unique_together = ("package", "day")

    def __str__(self):
        return f"{self.package.title} — Day {self.day}: {self.title}"


class TripUpdate(models.Model):
    """
    An announcement for booked guests (schedule changes, travel info…),
    surfaced on the customer dashboard. Publishing is explicit — drafts are
    invisible to the API.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(
        TravelPackage,
        on_delete=models.CASCADE,
        related_name="trip_updates",
    )
    title = models.CharField(max_length=200)
    body = models.TextField()
    is_published = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-published_at", "-created_at"]

    def __str__(self):
        return f"{self.package.title}: {self.title}"

    def save(self, *args, **kwargs):
        if self.is_published and self.published_at is None:
            from django.utils import timezone
            self.published_at = timezone.now()
        super().save(*args, **kwargs)


class PriceListVersion(models.Model):
    """A published, immutable snapshot of a component package's prices (Core,
    stays, experiences, bundles). Staff edit the catalogue tables as a draft;
    publishing snapshots them as the next live version. Quotes, checkout and
    receipts price from the live snapshot, and each booking records the version
    it was sold under. Deposit rules and deadlines stay live on the package."""

    class Status(models.TextChoices):
        LIVE = "live", "Live"
        RETIRED = "retired", "Retired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = models.ForeignKey(TravelPackage, on_delete=models.CASCADE, related_name="price_lists")
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.LIVE)
    snapshot = models.JSONField()
    note = models.CharField(max_length=300, blank=True, help_text="What changed, e.g. 'Couple room confirmed at $380'.")
    published_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )
    published_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-number"]
        constraints = [models.UniqueConstraint(fields=["package", "number"], name="unique_price_list_number")]

    def __str__(self):
        return f"{self.package.title} · price list v{self.number} ({self.status})"
