import threading
import queue
import time

class BackgroundProcessor:
    """
    Background processor untuk spam detection yang berat
    """
    def __init__(self, max_workers=2):
        self.task_queue = queue.Queue()
        self.results = {}  # Store results by task_id
        self.workers = []
        self.max_workers = max_workers
        self.running = False
        
    def start(self):
        """Start background workers"""
        if self.running:
            return
            
        self.running = True
        for i in range(self.max_workers):
            worker = threading.Thread(target=self._worker, daemon=True)
            worker.start()
            self.workers.append(worker)
        
        logger.info(f"Started {self.max_workers} background workers")
    
    def stop(self):
        """Stop background workers"""
        self.running = False
        # Add poison pills to stop workers
        for _ in range(self.max_workers):
            self.task_queue.put(None)
    
    def _worker(self):
        """Background worker thread"""
        while self.running:
            try:
                task = self.task_queue.get(timeout=1)
                if task is None:  # Poison pill
                    break
                
                task_id = task['id']
                task_type = task['type']
                
                logger.debug(f"Processing task {task_id} ({task_type})")
                
                if task_type == 'detect_comments':
                    self._process_comments_task(task)
                
                self.task_queue.task_done()
                
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Worker error: {e}")
    
    def _process_comments_task(self, task):
        """Process comments detection in background"""
        task_id = task['id']
        video_id = task['video_id']
        youtube_service = task['youtube_service']
        
        try:
            # Initialize result
            self.results[task_id] = {
                'status': 'processing',
                'progress': 0,
                'comments': [],
                'stats': {'spam': 0, 'clean': 0},
                'error': None
            }
            
            # Use paginator
            paginator = CommentPaginator(youtube_service, video_id, per_page=50, max_total=200)
            all_comments = []
            page = 1
            
            while paginator.has_more and len(all_comments) < 200:
                result = paginator.get_page(page)
                
                # Process comments
                for item in result['comments']:
                    try:
                        comment_snippet = item['snippet']['topLevelComment']['snippet']
                        comment_text = sanitize_comment_text(comment_snippet.get('textDisplay', ''))
                        comment_id = item.get('id', '')
                        author = sanitize_comment_text(comment_snippet.get('authorDisplayName', 'Unknown'))
                        
                        # Detect spam
                        is_spam = detect_spam(comment_text)
                        
                        comment_data = {
                            'id': comment_id,
                            'text': comment_text[:500],
                            'author': author,
                            'is_spam': is_spam
                        }
                        
                        all_comments.append(comment_data)
                        
                        # Update stats
                        if is_spam:
                            self.results[task_id]['stats']['spam'] += 1
                        else:
                            self.results[task_id]['stats']['clean'] += 1
                        
                        # Update progress
                        progress = min(100, (len(all_comments) / 200) * 100)
                        self.results[task_id]['progress'] = progress
                        self.results[task_id]['comments'] = all_comments[-10:]  # Last 10 for preview
                        
                    except Exception as e:
                        logger.error(f"Error processing comment in background: {e}")
                        continue
                
                if not result['has_more']:
                    break
                    
                page += 1
                time.sleep(0.1)  # Small delay to prevent API rate limiting
            
            # Update final result
            self.results[task_id].update({
                'status': 'completed',
                'progress': 100,
                'comments': all_comments,
                'total_processed': len(all_comments)
            })
            
            # Store in session untuk compatibility
            comments_data_session[video_id] = all_comments
            
            logger.info(f"Background task {task_id} completed. Processed {len(all_comments)} comments")
            
        except Exception as e:
            logger.error(f"Background task {task_id} failed: {e}")
            self.results[task_id] = {
                'status': 'error',
                'error': str(e),
                'progress': 0
            }
    
    def submit_task(self, task_type, **kwargs):
        """Submit a background task"""
        task_id = hashlib.md5(f"{task_type}:{time.time()}".encode()).hexdigest()[:8]
        
        task = {
            'id': task_id,
            'type': task_type,
            'submitted_at': time.time(),
            **kwargs
        }
        
        self.task_queue.put(task)
        logger.info(f"Submitted background task {task_id} ({task_type})")
        
        return task_id
    
    def get_result(self, task_id):
        """Get task result"""
        return self.results.get(task_id)
    
    def cleanup_old_results(self, max_age=3600):
        """Clean up old results"""
        current_time = time.time()
        to_remove = []
        
        for task_id, result in self.results.items():
            if current_time - result.get('submitted_at', 0) > max_age:
                to_remove.append(task_id)
        
        for task_id in to_remove:
            del self.results[task_id]

# Initialize background processor
background_processor = BackgroundProcessor(max_workers=2)
background_processor.start()

# API endpoint untuk background processing
@api_bp.route('/process_comments/<video_id>', methods=['POST'])
@limiter.limit("5 per minute")
def start_background_processing(video_id):
    """
    Start background comment processing
    """
    try:
        is_valid, error_message = validate_video_id(video_id)
        if not is_valid:
            return jsonify({'error': error_message}), 400
        
        creds = get_credentials()
        youtube = build('youtube', 'v3', credentials=creds)
        
        # Submit background task
        task_id = background_processor.submit_task(
            'detect_comments',
            video_id=video_id,
            youtube_service=youtube
        )
        
        return jsonify({
            'success': True,
            'task_id': task_id,
            'message': 'Background processing started'
        })
        
    except Exception as e:
        logger.error(f"Error starting background processing: {e}")
        return jsonify({'error': 'Failed to start processing'}), 500

@api_bp.route('/task_status/<task_id>')
def get_task_status(task_id):
    """
    Get background task status
    """
    result = background_processor.get_result(task_id)
    
    if not result:
        return jsonify({'error': 'Task not found'}), 404
    
    return jsonify({
        'success': True,
        'task_id': task_id,
        'status': result['status'],
        'progress': result['progress'],
        'stats': result.get('stats', {}),
        'preview_comments': result.get('comments', []),
        'error': result.get('error'),
        'total_processed': result.get('total_processed', 0)
    })

# Register API blueprint
app.register_blueprint(api_bp)

print("📈 Performance improvements applied!")
print("✅ Pagination system")
print("✅ AJAX API endpoints") 
print("✅ Redis caching")
print("✅ Background processing")
print("✅ Progressive loading")