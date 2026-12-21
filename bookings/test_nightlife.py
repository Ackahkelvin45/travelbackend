"""Nightlife Warrior rules: pick exactly N events, and dated experiences inside
the tour window with a one-clear-day lead time."""
from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from packages.models import PackageAddon, PackageAddonGroup, TravelPackage
from .models import Booking
from .pricing import QuoteError, compute_configurable_quote

TODAY = date(2026, 12, 21)


class NightlifeWarriorTests(TestCase):
    def setUp(self):
        self.pkg = TravelPackage.objects.create(
            title="NW", slug="nw", category="nightlife", description="x", duration_days=9,
            currency="USD", available_from=date(2026, 12, 26), available_to=date(2027, 1, 3),
            pricing_model=TravelPackage.PricingModel.CORE_PLUS_ADDONS, base_price_per_person=Decimal("700"),
        )
        enzo = PackageAddonGroup.objects.create(package=self.pkg, name="Enzo", selection="multi", pick_count=2)
        for c in ("e1", "e2", "e3"):
            PackageAddon.objects.create(package=self.pkg, group=enzo, code=c, name=c, price=0)
        life = PackageAddonGroup.objects.create(package=self.pkg, name="Lifestyle", selection="multi")
        PackageAddon.objects.create(package=self.pkg, group=life, code="vine", name="Vine brunch",
                                    price=0, needs_date=True, is_default=True)

    def quote(self, codes, dates=None, today=TODAY):
        return compute_configurable_quote(self.pkg, num_guests=1, selected_addon_codes=codes,
                                          payment_plan="full", addon_dates=dates, today=today)

    def test_exact_pick_count(self):
        for codes in (["e1"], ["e1", "e2", "e3"]):
            with self.assertRaisesRegex(QuoteError, "exactly 2"):
                self.quote(codes)
        q = self.quote(["e1", "e2", "vine"], {"vine": date(2026, 12, 29)})
        self.assertEqual(q.total, Decimal("700.00"))
        vine = next(l for l in q.addons if l["code"] == "vine")
        self.assertEqual(vine["date"], "2026-12-29")
        self.assertIn("29 Dec", vine["name"])

    def test_dated_experience_window_and_lead_time(self):
        base = ["e1", "e2", "vine"]
        with self.assertRaisesRegex(QuoteError, "choose a date"):
            self.quote(base)
        with self.assertRaises(QuoteError):  # before the tour
            self.quote(base, {"vine": date(2026, 12, 25)})
        with self.assertRaises(QuoteError):  # after the tour
            self.quote(base, {"vine": date(2027, 1, 4)})
        # Booking on the 27th: the 28th is greyed out, the 29th is the first open day.
        with self.assertRaises(QuoteError):
            self.quote(base, {"vine": date(2026, 12, 28)}, today=date(2026, 12, 27))
        self.quote(base, {"vine": date(2026, 12, 29)}, today=date(2026, 12, 27))

    def test_unchosen_dated_experience_needs_no_date(self):
        self.assertEqual(self.quote(["e1", "e2"]).total, Decimal("700.00"))

    def test_checkout_saves_the_date(self):
        # Checkout uses the real clock, so keep the tour window ahead of it.
        today = timezone.localdate()
        self.pkg.available_from, self.pkg.available_to = today + timedelta(days=5), today + timedelta(days=14)
        self.pkg.save()
        day = (today + timedelta(days=7)).isoformat()
        r = APIClient().post("/api/bookings/checkout/configurable/", {
            "package_id": str(self.pkg.id), "selected_addon_codes": ["e1", "e2", "vine"],
            "addon_dates": {"vine": day}, "first_name": "A", "last_name": "B",
            "email": "a@b.com", "accepted_policies": [],
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        line = next(l for l in Booking.objects.get(reference=r.data["reference"]).addons if l["code"] == "vine")
        self.assertEqual(line["date"], day)
