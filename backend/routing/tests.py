from datetime import datetime, timezone
from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.test import APIClient

from routing.services.recommend import recommend_route, summarize_route_risk
from routing.services.risk import (
    RiskLevel,
    classify_rain_risk,
    classify_snow_risk,
    classify_wind_risk,
    evaluate_checkpoint_risk,
)
from routing.services.routing_api import sample_checkpoints


class RiskClassificationTests(SimpleTestCase):
    def test_wind_thresholds(self):
        self.assertEqual(classify_wind_risk(24.9), RiskLevel.LOW)
        self.assertEqual(classify_wind_risk(25.0), RiskLevel.MODERATE)
        self.assertEqual(classify_wind_risk(34.9), RiskLevel.MODERATE)
        self.assertEqual(classify_wind_risk(35.0), RiskLevel.HIGH)
        self.assertEqual(classify_wind_risk(44.9), RiskLevel.HIGH)
        self.assertEqual(classify_wind_risk(45.0), RiskLevel.SEVERE)
        self.assertEqual(classify_wind_risk(54.9), RiskLevel.SEVERE)
        self.assertEqual(classify_wind_risk(55.0), RiskLevel.NO_TRAVEL)

    def test_rain_thresholds(self):
        self.assertEqual(classify_rain_risk(0.09), RiskLevel.LOW)
        self.assertEqual(classify_rain_risk(0.10), RiskLevel.MODERATE)
        self.assertEqual(classify_rain_risk(0.25), RiskLevel.MODERATE)
        self.assertEqual(classify_rain_risk(0.26), RiskLevel.HIGH)
        self.assertEqual(classify_rain_risk(0.50), RiskLevel.HIGH)
        self.assertEqual(classify_rain_risk(0.51), RiskLevel.SEVERE)
        self.assertEqual(classify_rain_risk(1.00), RiskLevel.SEVERE)
        self.assertEqual(classify_rain_risk(1.01), RiskLevel.NO_TRAVEL)

    def test_snow_thresholds(self):
        self.assertEqual(classify_snow_risk(0.49), RiskLevel.LOW)
        self.assertEqual(classify_snow_risk(0.50), RiskLevel.MODERATE)
        self.assertEqual(classify_snow_risk(1.00), RiskLevel.MODERATE)
        self.assertEqual(classify_snow_risk(1.01), RiskLevel.HIGH)
        self.assertEqual(classify_snow_risk(2.00), RiskLevel.HIGH)
        self.assertEqual(classify_snow_risk(2.01), RiskLevel.SEVERE)
        self.assertEqual(classify_snow_risk(3.00), RiskLevel.SEVERE)
        self.assertEqual(classify_snow_risk(3.01), RiskLevel.NO_TRAVEL)

    def test_load_overrides(self):
        # 35-44 mph + > 40,000 lb -> Severe
        res = evaluate_checkpoint_risk(
            wind_mph=40.0, rain_in_hr=0.0, snow_in_hr=0.0, load_weight_lbs=45_000
        )
        self.assertEqual(res["risk_level"], "Severe")
        self.assertEqual(res["base_risk_level"], "High")
        self.assertTrue(res["escalated_by_load"])

        # 35-44 mph + <= 40,000 lb -> stays High
        res_light = evaluate_checkpoint_risk(
            wind_mph=40.0, rain_in_hr=0.0, snow_in_hr=0.0, load_weight_lbs=40_000
        )
        self.assertEqual(res_light["risk_level"], "High")
        self.assertFalse(res_light["escalated_by_load"])

        # 45-54 mph + > 30,000 lb -> No Travel
        res_heavy_45 = evaluate_checkpoint_risk(
            wind_mph=48.0, rain_in_hr=0.0, snow_in_hr=0.0, load_weight_lbs=35_000
        )
        self.assertEqual(res_heavy_45["risk_level"], "No Travel")
        self.assertTrue(res_heavy_45["escalated_by_load"])

        # >= 55 mph -> No Travel for any load
        res_55 = evaluate_checkpoint_risk(
            wind_mph=55.0, rain_in_hr=0.0, snow_in_hr=0.0, load_weight_lbs=5_000
        )
        self.assertEqual(res_55["risk_level"], "No Travel")


class RecommendationTieBreakTests(SimpleTestCase):
    def _make_route(self, name, no_travel, severe, high, avg, duration):
        return {
            "name": name,
            "duration_seconds": duration,
            "duration_minutes": round(duration / 60),
            "risk_summary": {
                "no_travel_miles": no_travel,
                "severe_miles": severe,
                "high_miles": high,
                "average_risk": avg,
            },
        }

    def test_tie_break_order(self):
        # Route B has fewer Severe miles even though Route A is faster
        r1 = self._make_route("Route 1", 0, 50, 0, 0.5, 3600)
        r2 = self._make_route("Route 2", 0, 25, 50, 0.8, 4200)
        idx, _ = recommend_route([r1, r2])
        self.assertEqual(idx, 1)

        # Equal Severe miles -> fewest High miles wins
        r3 = self._make_route("Route 1", 0, 25, 50, 0.4, 3600)
        r4 = self._make_route("Route 2", 0, 25, 25, 0.9, 5000)
        idx, _ = recommend_route([r3, r4])
        self.assertEqual(idx, 1)

        # Equal Severe & High miles -> lowest average risk wins
        r5 = self._make_route("Route 1", 0, 0, 25, 0.6, 3600)
        r6 = self._make_route("Route 2", 0, 0, 25, 0.3, 4500)
        idx, _ = recommend_route([r5, r6])
        self.assertEqual(idx, 1)

        # Equal everything else -> shortest travel time wins
        r7 = self._make_route("Route 1", 0, 0, 0, 0.2, 4200)
        r8 = self._make_route("Route 2", 0, 0, 0, 0.2, 3600)
        idx, _ = recommend_route([r7, r8])
        self.assertEqual(idx, 1)

    def test_summarize_route_risk(self):
        cps = [
            {"distance_miles": 0.0, "risk_score": 0},
            {"distance_miles": 25.0, "risk_score": 2},
            {"distance_miles": 50.0, "risk_score": 3},
        ]
        summary = summarize_route_risk(cps, 60.0)
        self.assertEqual(summary["low_miles"], 25.0)
        self.assertEqual(summary["high_miles"], 25.0)
        self.assertEqual(summary["severe_miles"], 10.0)


class CheckpointSamplingTests(SimpleTestCase):
    def test_sample_checkpoints_25_miles(self):
        # ~69 miles per degree of latitude
        coords = [[32.0, -96.0], [33.0, -96.0]]
        dep = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
        cps = sample_checkpoints(coords, 69.0, 3600, dep, spacing_miles=25.0)
        distances = [c["distance_miles"] for c in cps]
        self.assertEqual(distances, [0.0, 25.0, 50.0, 69.0])
        self.assertEqual(cps[0]["eta"], dep.isoformat())


class PlanRouteEndpointTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()

    def test_validation_error(self):
        resp = self.client.post("/api/plan-route", {}, format="json")
        self.assertEqual(resp.status_code, 400)

    @patch("routing.views.fetch_weather_for_checkpoints")
    @patch("routing.views.fetch_three_routes")
    @patch("routing.views.geocode_place")
    def test_plan_route_success(self, mock_geo, mock_routes, mock_wx):
        mock_geo.side_effect = [
            {"lat": 32.7767, "lon": -96.7970, "label": "Dallas, TX"},
            {"lat": 35.4676, "lon": -97.5164, "label": "Oklahoma City, OK"},
        ]
        mock_routes.return_value = [
            {
                "distance_miles": 200.0,
                "duration_seconds": 10800,
                "duration_minutes": 180,
                "coordinates": [[32.77, -96.79], [35.46, -97.51]],
            },
            {
                "distance_miles": 215.0,
                "duration_seconds": 11400,
                "duration_minutes": 190,
                "coordinates": [[32.77, -96.79], [35.46, -97.51]],
            },
            {
                "distance_miles": 225.0,
                "duration_seconds": 12000,
                "duration_minutes": 200,
                "coordinates": [[32.77, -96.79], [35.46, -97.51]],
            },
        ]

        def fake_wx(checkpoints):
            return [
                [{"wind_mph": 15.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0} for _ in range(49)]
                for _ in checkpoints
            ]

        mock_wx.side_effect = fake_wx

        resp = self.client.post(
            "/api/plan-route",
            {
                "origin": "Dallas, TX",
                "destination": "Oklahoma City, OK",
                "departure_time": "2026-12-10T12:00:00Z",
                "load_weight": 42000,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(len(body["routes"]), 3)
        self.assertEqual(body["recommended_route_id"], "route-1")
        self.assertEqual(len(body["routes"][0]["checkpoints"][0]["hourly_forecast"]), 49)
