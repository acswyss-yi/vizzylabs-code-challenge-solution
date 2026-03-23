"""
Tests for mobile backend challenge improvements:
1. Feed pagination no longer returns duplicates
2. Feed response only contains lightweight fields (no total_views, avg_engagement_rate, created_at)
3. Analytics endpoint returns top videos with engagement_rate
"""
import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


class TestFeedNoDuplicates:
    def test_no_duplicate_creators_single_page(self):
        resp = client.get("/creators/feed?page=1&page_size=20")
        assert resp.status_code == 200
        ids = [c["id"] for c in resp.json()]
        assert len(ids) == len(set(ids)), f"Duplicate creator ids found: {ids}"

    def test_no_overlap_across_pages(self):
        page1 = {c["id"] for c in client.get("/creators/feed?page=1&page_size=10").json()}
        page2 = {c["id"] for c in client.get("/creators/feed?page=2&page_size=10").json()}
        overlap = page1 & page2
        assert not overlap, f"Creators appear on both pages: {overlap}"


class TestFeedLightweightResponse:
    def test_feed_has_required_fields(self):
        resp = client.get("/creators/feed?page=1&page_size=5")
        assert resp.status_code == 200
        creator = resp.json()[0]
        for field in ("id", "username", "display_name", "follower_count"):
            assert field in creator, f"Missing field: {field}"

    def test_feed_excludes_heavy_fields(self):
        """Fields not shown in list view should not be in response."""
        resp = client.get("/creators/feed?page=1&page_size=5")
        creator = resp.json()[0]
        for field in ("total_views", "avg_engagement_rate", "created_at"):
            assert field not in creator, f"Unexpected heavy field in feed response: {field}"


class TestAnalyticsEndpoint:
    def test_returns_top_videos(self):
        resp = client.get("/analytics/creator/1/videos")
        assert resp.status_code == 200
        videos = resp.json()
        assert len(videos) > 0

    def test_videos_have_engagement_rate(self):
        videos = client.get("/analytics/creator/1/videos").json()
        for v in videos:
            assert "engagement_rate" in v
            assert isinstance(v["engagement_rate"], float)

    def test_videos_sorted_by_views_desc(self):
        videos = client.get("/analytics/creator/1/videos").json()
        views = [v["view_count"] for v in videos]
        assert views == sorted(views, reverse=True), "Videos not sorted by view_count desc"

    def test_at_most_10_videos(self):
        videos = client.get("/analytics/creator/1/videos").json()
        assert len(videos) <= 10

    def test_invalid_creator_returns_empty(self):
        resp = client.get("/analytics/creator/99999/videos")
        assert resp.status_code == 200
        assert resp.json() == []
