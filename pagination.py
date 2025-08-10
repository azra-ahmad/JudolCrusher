class CommentPaginator:
    """
    Custom paginator untuk YouTube comments dengan optimasi
    """
    def __init__(self, youtube_service, video_id, per_page=20, max_total=200):
        self.youtube = youtube_service
        self.video_id = video_id
        self.per_page = per_page
        self.max_total = max_total
        self.next_page_token = None
        self.total_fetched = 0
        self.has_more = True
        
    def get_page(self, page=1):
        """Get specific page of comments"""
        comments = []
        current_page = 1
        
        # Reset if requesting page 1
        if page == 1:
            self.next_page_token = None
            self.total_fetched = 0
            self.has_more = True
        
        while current_page <= page and self.has_more and self.total_fetched < self.max_total:
            try:
                response = self.youtube.commentThreads().list(
                    part='snippet',
                    videoId=self.video_id,
                    textFormat='plainText',
                    maxResults=self.per_page,
                    pageToken=self.next_page_token or ''
                ).execute()
                
                items = response.get('items', [])
                if not items:
                    self.has_more = False
                    break
                
                if current_page == page:
                    comments = items
                
                self.total_fetched += len(items)
                self.next_page_token = response.get('nextPageToken')
                
                if not self.next_page_token:
                    self.has_more = False
                    break
                    
                current_page += 1
                
            except Exception as e:
                logger.error(f"Error fetching page {current_page}: {e}")
                self.has_more = False
                break
        
        return {
            'comments': comments,
            'page': page,
            'per_page': self.per_page,
            'has_more': self.has_more and self.total_fetched < self.max_total,
            'total_fetched': self.total_fetched
        }