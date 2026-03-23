from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime


class CreatorResponse(BaseModel):
    """Full creator response - currently used for all endpoints"""
    id: int
    username: str
    display_name: str
    follower_count: int
    total_views: int
    avg_engagement_rate: float
    created_at: datetime

    class Config:
        from_attributes = True


# Note: These are placeholder schemas that could be implemented
# if different response shapes are needed for different use cases

class CreatorFeedItem(BaseModel):
    """Lightweight feed response — only fields shown in mobile list view."""
    id: int
    username: str
    display_name: str
    follower_count: int

    class Config:
        from_attributes = True


class VideoAnalyticsResponse(BaseModel):
    """Top video analytics for a creator."""
    id: int
    title: str
    view_count: int
    like_count: int
    comment_count: int
    engagement_rate: float

    class Config:
        from_attributes = True
