from sqlalchemy.orm import Session
from models import Video
from typing import List, Dict


class AnalyticsService:
    def __init__(self, db: Session):
        self.db = db

    def get_top_videos_by_engagement(
        self,
        creator_id: int,
        limit: int = 10
    ) -> List[Dict]:
        """
        Get top videos by engagement rate for a creator.

        Not yet implemented - needed for mobile analytics feature.
        """
        videos = (
            self.db.query(Video)
            .filter(Video.creator_id == creator_id)
            .order_by(Video.view_count.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": v.id,
                "title": v.title,
                "view_count": v.view_count,
                "like_count": v.like_count,
                "comment_count": v.comment_count,
                "engagement_rate": round(
                    (v.like_count + v.comment_count) / v.view_count
                    if v.view_count > 0 else 0.0,
                    4,
                ),
            }
            for v in videos
        ]
