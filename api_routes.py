from flask import Blueprint, jsonify, request
from flask_limiter import Limiter
from app import get_credentials, detect_spam, sanitize_comment_text
from pagination import CommentPaginator

api_bp = Blueprint('api', __name__, url_prefix='/api')

# Rate limiting khusus untuk API
limiter = Limiter(key_func=get_remote_address)

@api_bp.route('/comments/<video_id>')
@limiter.limit("20 per minute")
def get_comments_paginated(video_id):
    """
    Get paginated comments via AJAX
    """
    try:
        # Validate video ID
        is_valid, error_message = validate_video_id(video_id)
        if not is_valid:
            return jsonify({'error': error_message}), 400
        
        # Get page number
        page = request.args.get('page', 1, type=int)
        if page < 1:
            page = 1
        
        # Get credentials
        creds = get_credentials()
        youtube = build('youtube', 'v3', credentials=creds)
        
        # Use paginator
        paginator = CommentPaginator(youtube, video_id, per_page=20, max_total=200)
        result = paginator.get_page(page)
        
        # Process comments
        processed_comments = []
        spam_count = 0
        clean_count = 0
        
        for item in result['comments']:
            try:
                comment_snippet = item['snippet']['topLevelComment']['snippet']
                comment_text = sanitize_comment_text(comment_snippet.get('textDisplay', ''))
                comment_id = item.get('id', '')
                author = sanitize_comment_text(comment_snippet.get('authorDisplayName', 'Unknown'))
                
                # Detect spam
                is_spam = detect_spam(comment_text)
                
                # Check for manual corrections
                if video_id in corrected_comments and comment_id in corrected_comments[video_id]:
                    is_spam = corrected_comments[video_id][comment_id]
                
                processed_comments.append({
                    'id': comment_id,
                    'text': comment_text[:500],  # Limit untuk performance
                    'author': author,
                    'is_spam': is_spam
                })
                
                if is_spam:
                    spam_count += 1
                else:
                    clean_count += 1
                    
            except Exception as e:
                logger.error(f"Error processing comment: {e}")
                continue
        
        return jsonify({
            'success': True,
            'comments': processed_comments,
            'pagination': {
                'page': result['page'],
                'per_page': result['per_page'],
                'has_more': result['has_more'],
                'total_fetched': result['total_fetched']
            },
            'stats': {
                'spam_count': spam_count,
                'clean_count': clean_count,
                'page_total': len(processed_comments)
            }
        })
        
    except Exception as e:
        logger.error(f"API error in get_comments_paginated: {e}")
        return jsonify({'error': 'Internal server error'}), 500

@api_bp.route('/video/<video_id>/info')
@limiter.limit("10 per minute")
def get_video_info(video_id):
    """
    Get video information separately
    """
    try:
        is_valid, error_message = validate_video_id(video_id)
        if not is_valid:
            return jsonify({'error': error_message}), 400
        
        creds = get_credentials()
        youtube = build('youtube', 'v3', credentials=creds)
        
        video_response = youtube.videos().list(
            part='snippet,statistics',
            id=video_id
        ).execute()
        
        if not video_response.get('items'):
            return jsonify({'error': 'Video not found'}), 404
        
        video_item = video_response['items'][0]
        snippet = video_item['snippet']
        statistics = video_item.get('statistics', {})
        
        video_info = {
            'id': video_id,
            'title': sanitize_comment_text(snippet.get('title', 'N/A')),
            'channel': sanitize_comment_text(snippet.get('channelTitle', 'N/A')),
            'date': 'N/A',
            'comment_count': int(statistics.get('commentCount', 0)),
            'view_count': int(statistics.get('viewCount', 0)),
            'like_count': int(statistics.get('likeCount', 0))
        }
        
        # Parse date
        if snippet.get('publishedAt'):
            try:
                date_obj = datetime.strptime(snippet['publishedAt'], '%Y-%m-%dT%H:%M:%SZ')
                video_info['date'] = date_obj.strftime('%Y-%m-%d')
            except ValueError:
                video_info['date'] = 'Invalid Date'
        
        # Check permissions
        can_delete, delete_message = can_delete_comments(video_id)
        
        return jsonify({
            'success': True,
            'video_info': video_info,
            'permissions': {
                'can_delete': can_delete,
                'message': delete_message
            }
        })
        
    except Exception as e:
        logger.error(f"API error in get_video_info: {e}")
        return jsonify({'error': 'Internal server error'}), 500