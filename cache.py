import redis
import json
import hashlib
from datetime import timedelta

class CommentCache:
    """
    Redis-based caching untuk comment data
    """
    def __init__(self, redis_client):
        self.redis = redis_client
        self.default_ttl = 300  # 5 minutes
    
    def _make_key(self, video_id, page=1):
        """Generate cache key"""
        return f"comments:{video_id}:page:{page}"
    
    def get_comments(self, video_id, page=1):
        """Get cached comments"""
        try:
            key = self._make_key(video_id, page)
            cached_data = self.redis.get(key)
            
            if cached_data:
                return json.loads(cached_data)
            return None
        except Exception as e:
            logger.error(f"Cache get error: {e}")
            return None
    
    def set_comments(self, video_id, page, data, ttl=None):
        """Cache comments data"""
        try:
            key = self._make_key(video_id, page)
            ttl = ttl or self.default_ttl
            
            self.redis.setex(
                key, 
                ttl, 
                json.dumps(data, ensure_ascii=False)
            )
            
            logger.debug(f"Cached comments for {video_id}, page {page}")
        except Exception as e:
            logger.error(f"Cache set error: {e}")
    
    def invalidate_video(self, video_id):
        """Invalidate all cache for a video"""
        try:
            pattern = f"comments:{video_id}:*"
            keys = self.redis.keys(pattern)
            
            if keys:
                self.redis.delete(*keys)
                logger.info(f"Invalidated cache for video {video_id}")
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")

# Initialize Redis cache
try:
    redis_client = redis.from_url(app.config.get('RATELIMIT_STORAGE_URL', 'redis://localhost:6379'))
    comment_cache = CommentCache(redis_client)
except Exception as e:
    logger.warning(f"Redis not available, caching disabled: {e}")
    comment_cache = None