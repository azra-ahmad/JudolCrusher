import os
import re
import hmac
from urllib.parse import urlsplit
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1' # ONLY FOR TESTING PURPOSES
from flask import Flask, redirect, url_for, session, request, render_template, jsonify
from flask_wtf.csrf import CSRFProtect, generate_csrf
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
import json
import logging
import pickle
import pandas as pd
from google.auth.transport.requests import Request
from preprocess import preprocess_text
from datetime import datetime
from googleapiclient.errors import HttpError
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from imblearn.pipeline import Pipeline
from imblearn.over_sampling import SMOTE
import csv

# Setup logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY')

csrf = CSRFProtect(app)

@app.context_processor
def inject_csrf_token():
    return dict(csrf_token=generate_csrf)

SCOPES = ['https://www.googleapis.com/auth/youtube.force-ssl']
CLIENT_SECRETS_FILE = str(BASE_DIR / 'credentials.json')

# Load redirect URI from credentials.json
def get_redirect_uri():
    try:
        with open(CLIENT_SECRETS_FILE, 'r') as f:
            credentials_data = json.load(f)
        
        # For web application credentials
        if 'web' in credentials_data and 'redirect_uris' in credentials_data['web']:
            redirect_uris = credentials_data['web']['redirect_uris']
            # Return first redirect URI from web credentials
            return redirect_uris[0] if redirect_uris else None
        
        # For installed application credentials (fallback)
        elif 'installed' in credentials_data and 'redirect_uris' in credentials_data['installed']:
            redirect_uris = credentials_data['installed']['redirect_uris']
            # Look for custom ngrok or specific URL first
            for uri in redirect_uris:
                if 'ngrok' in uri or ('localhost' not in uri and 'urn:ietf' not in uri):
                    return uri
            # Fallback to localhost with callback path
            for uri in redirect_uris:
                if 'localhost' in uri:
                    return uri + '/callback' if not uri.endswith('/callback') else uri
            return redirect_uris[0] if redirect_uris else None
        
        else:
            logger.error("No redirect_uris found in credentials.json")
            return None
            
    except Exception as e:
        logger.error(f"Error reading redirect URI from credentials.json: {e}")
        return None

# Get redirect URI or fallback to environment variable
REDIRECT_URI = os.getenv('REDIRECT_URI') or get_redirect_uri() or 'http://localhost:5000/callback'
logger.info(f"Using redirect URI: {REDIRECT_URI}")

comments_data_session = {}
corrected_comments = {}

# File paths
MAIN_DATASET_PATH = str(BASE_DIR / 'dataset_final.csv')
CORRECTIONS_DATASET_PATH = str(BASE_DIR / 'corrections_dataset.csv')

# Load the model
try:
    with open(BASE_DIR / 'spam_model_svm_fresh.pkl', 'rb') as f:
        model = pickle.load(f)
    logger.info("Model loaded successfully")
except Exception as e:
    logger.error(f"Error loading model: {e}")
    model = None

def detect_spam_pattern(comment):
    """
    Enhanced spam detection using pattern matching for gambling-related content
    """
    comment_lower = comment.lower()
    
    # Pattern 1: Kombinasi huruf dan angka yang suspicious (seperti WIN88, SLOT777, dll)
    alphanumeric_pattern = re.findall(r'[a-zA-Z]+\d+|\d+[a-zA-Z]+', comment)
    suspicious_alphanumeric = any(
        len(match) >= 4 and any(char.isalpha() for char in match) and any(char.isdigit() for char in match)
        for match in alphanumeric_pattern
    )
    
    # Pattern 2: Kata-kata judi yang umum
    gambling_keywords = [
        'slot', 'jackpot', 'maxwin', 'gacor', 'scatter', 'bonus', 'deposit',
        'withdraw', 'menang', 'untung', 'profit', 'cuan', 'modal', 'bet',
        'spin', 'rtp', 'winrate', 'situs', 'daftar', 'link', 'promo',
        'cashback', 'turnover', 'member', 'vip', 'mudah', 'cepat', 'aman',
        'judol', 'judi', 'online', 'terpercaya', 'resmi', 'licensed'
    ]
    
    keyword_count = sum(1 for keyword in gambling_keywords if keyword in comment_lower)
    
    # Pattern 3: Link atau mention website/platform
    has_link_pattern = bool(re.search(r'(http|www\.|\.com|\.net|\.org|\.id|\.co)', comment_lower))
    
    # Pattern 4: All caps words (sering dipakai untuk promosi)
    caps_words = re.findall(r'\b[A-Z]{3,}\b', comment)
    excessive_caps = len(caps_words) >= 2
    
    # Pattern 5: Angka besar (nominal uang)
    big_numbers = re.findall(r'\b\d{4,}\b', comment)
    has_big_numbers = len(big_numbers) >= 1
    
    # Pattern 6: Emoji spam (gambling sites often use many emojis)
    emoji_pattern = re.findall(r'[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF\U0001F1E0-\U0001F1FF]', comment)
    excessive_emojis = len(emoji_pattern) >= 3
    
    # Scoring system
    spam_score = 0
    if suspicious_alphanumeric:
        spam_score += 3  # Strong indicator
    if keyword_count >= 3:
        spam_score += 3  # Multiple gambling keywords
    elif keyword_count >= 2:
        spam_score += 2
    elif keyword_count == 1:
        spam_score += 1
    if has_link_pattern:
        spam_score += 2  # Links are suspicious
    if excessive_caps:
        spam_score += 1
    if has_big_numbers:
        spam_score += 1
    if excessive_emojis:
        spam_score += 1
    
    return spam_score >= 3

def detect_spam(comment):
    """
    Combined spam detection using both ML model and pattern matching
    """
    if model is None:
        logger.warning("Model not loaded, using pattern-based detection only")
        return detect_spam_pattern(comment)
    
    try:
        # ML-based detection
        comment_processed = preprocess_text(comment)
        ml_prediction = model.predict([comment_processed])[0]
        ml_is_spam = ml_prediction == 1
        
        # Pattern-based detection
        pattern_is_spam = detect_spam_pattern(comment)
        
        # Combine predictions (if either method detects spam, consider it spam)
        final_prediction = ml_is_spam or pattern_is_spam
        
        logger.debug(f"Comment: {comment[:50]}..., ML: {ml_is_spam}, Pattern: {pattern_is_spam}, Final: {final_prediction}")
        return final_prediction
    
    except Exception as e:
        logger.error(f"Error in spam detection: {e}")
        # Fallback to pattern detection
        return detect_spam_pattern(comment)

def get_credentials():
    if 'credentials' not in session:
        raise ValueError("No credentials found in session.")
    credentials_dict = json.loads(session['credentials'])
    creds = Credentials(
        token=credentials_dict['token'],
        refresh_token=credentials_dict.get('refresh_token'),
        token_uri=credentials_dict['token_uri'],
        client_id=credentials_dict['client_id'],
        client_secret=credentials_dict['client_secret'],
        scopes=credentials_dict['scopes']
    )
    if creds.expired and creds.refresh_token:
        logger.debug("Refreshing expired token...")
        creds.refresh(Request())
        session['credentials'] = creds.to_json()
        logger.debug("Token refreshed successfully.")
    return creds

def can_delete_comments(video_id):
    """
    Check if user has permission to delete comments on this video
    """
    try:
        creds = get_credentials()
        youtube = build('youtube', 'v3', credentials=creds)
        
        # Get video details to check if user is the owner
        video_response = youtube.videos().list(part='snippet', id=video_id).execute()
        if not video_response['items']:
            return False, "Video not found"
        
        video_channel_id = video_response['items'][0]['snippet']['channelId']
        
        # Get current user's channel
        channel_response = youtube.channels().list(part='id', mine=True).execute()
        if not channel_response['items']:
            return False, "Unable to verify channel ownership"
        
        user_channel_id = channel_response['items'][0]['id']
        
        # Check if user owns the video
        if video_channel_id == user_channel_id:
            return True, "You are the video owner"
        else:
            return False, "You are not the video owner"
            
    except Exception as e:
        logger.error(f"Error checking delete permissions: {str(e)}")
        return False, f"Error checking permissions: {str(e)}"

def initialize_corrections_csv():
    """
    Initialize corrections CSV file if it doesn't exist
    """
    if not os.path.exists(CORRECTIONS_DATASET_PATH):
        df = pd.DataFrame(columns=['comment', 'label', 'corrected_by', 'timestamp', 'video_id'])
        df.to_csv(CORRECTIONS_DATASET_PATH, index=False, quoting=csv.QUOTE_ALL)
        logger.info(f"Created new corrections dataset: {CORRECTIONS_DATASET_PATH}")

@app.route('/')
def index():
    if 'credentials' not in session:
        return redirect(url_for('landing'))
    video_id = session.get('video_id', None)
    return render_template('index.html', comments=None, video_id=video_id, model_name='SVM Enhanced', video_info=None)

@app.route('/landing')
def landing():
    return render_template('landing.html')

@app.route('/login')
def login():
    try:
        callback_origin = urlsplit(REDIRECT_URI)
        if request.host != callback_origin.netloc:
            return redirect(f'{callback_origin.scheme}://{callback_origin.netloc}/login')
        if 'credentials' in session:
            del session['credentials']
        logger.debug(f"Starting OAuth flow with REDIRECT_URI: {REDIRECT_URI}")
        flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS_FILE, SCOPES)
        flow.redirect_uri = REDIRECT_URI
        authorization_url, state = flow.authorization_url(
            access_type='offline',
            prompt='select_account consent'
        )
        logger.debug("OAuth authorization request generated")
        session['state'] = state
        return redirect(authorization_url)
    except Exception as e:
        logger.error(f"Login error: {str(e)}", exc_info=True)
        return render_template('error.html', error=str(e))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('landing'))

@app.route('/callback')
def callback():
    try:
        state = session.get('state')
        flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS_FILE, SCOPES, state=state)
        flow.redirect_uri = REDIRECT_URI
        if 'error' in request.args:
            error_msg = request.args.get('error')
            logger.error(f"Error from Google: {error_msg}")
            return render_template('error.html', error=error_msg)
        if not state or not hmac.compare_digest(request.args.get('state', ''), state):
            logger.error(f"State mismatch: expected {state}, got {request.args.get('state')}")
            return render_template('error.html', error="Sesi login tidak ditemukan atau sudah kedaluwarsa. Buka kembali halaman utama melalui alamat localhost, lalu mulai login lagi.")
        flow.fetch_token(authorization_response=request.url)
        session.pop('state', None)
        session['credentials'] = flow.credentials.to_json()
        return redirect(url_for('index'))
    except Exception as e:
        logger.error(f"Callback error: {str(e)}", exc_info=True)
        return render_template('error.html', error=str(e))

@app.route('/detect_comments', methods=['POST'])
def detect_comments():
    error_message = None
    try:
        creds = get_credentials()
        youtube = build('youtube', 'v3', credentials=creds)
        video_id = request.form['video_id'].strip()
        logger.debug(f"Fetching comments for video ID: {video_id}")
        session['video_id'] = video_id

        video_response = youtube.videos().list(part='snippet', id=video_id).execute()
        if not video_response['items']:
            error_message = f"Video dengan ID {video_id} tidak ditemukan."
            logger.warning(error_message)
            return render_template(
                'index.html',
                error=error_message,
                comments=None,
                video_id=video_id,
                model_name='SVM Enhanced',
                summary=None,
                video_info=None
            )

        video_item = video_response['items'][0]['snippet']
        video_info = {
            'id': video_id,
            'title': video_item.get('title', 'N/A'),
            'channel': video_item.get('channelTitle', 'N/A'),
            'date': datetime.strptime(video_item.get('publishedAt', ''), '%Y-%m-%dT%H:%M:%SZ').strftime('%Y-%m-%d') if video_item.get('publishedAt') else 'N/A',
            'total_comments': 0
        }

        # Check if user can delete comments
        can_delete, delete_message = can_delete_comments(video_id)
        session['can_delete'] = can_delete
        session['delete_message'] = delete_message

        comments_data = []
        seen_comment_ids = set()
        spam_count = 0
        non_spam_count = 0
        next_page_token = None

        # Loop untuk paginasi dengan limit yang reasonable
        while True:
            try:
                comments_response = youtube.commentThreads().list(
                    part='snippet',
                    videoId=video_id,
                    textFormat='plainText',
                    maxResults=100,
                    pageToken=next_page_token if next_page_token else ''
                ).execute()
            except HttpError as e:
                if e.resp.status == 403:
                    error_message = "Comments are disabled for this video or you don't have permission to access them."
                else:
                    error_message = f"Error fetching comments: {str(e)}"
                logger.error(error_message)
                break

            for item in comments_response.get('items', []):
                comment_text = item['snippet']['topLevelComment']['snippet']['textDisplay']
                comment_id = item['id']
                author = item['snippet']['topLevelComment']['snippet']['authorDisplayName']
                
                if comment_id in seen_comment_ids:
                    continue
                
                is_spam = detect_spam(comment_text)
                if video_id in corrected_comments and comment_id in corrected_comments[video_id]:
                    is_spam = corrected_comments[video_id][comment_id]
                
                comments_data.append({
                    'id': comment_id, 
                    'text': comment_text, 
                    'author': author, 
                    'is_spam': is_spam
                })
                
                if is_spam:
                    spam_count += 1
                else:
                    non_spam_count += 1
                seen_comment_ids.add(comment_id)
                logger.debug(f"[{comment_id}] '{comment_text[:50]}...' - SPAM: {is_spam}")
                
                if len(comments_data) >= 100:  # Reasonable limit
                    logger.info("Reached limit of 100 comments. Stopping...")
                    break 
            
            # Update total komentar
            video_info['total_comments'] += len(comments_response.get('items', []))

            # Cek apakah perlu lanjut ambil halaman berikutnya
            next_page_token = comments_response.get('nextPageToken')
            if not next_page_token or len(comments_data) >= 100:
                break

        comments_data_session[video_id] = comments_data
        if video_id not in corrected_comments:
            corrected_comments[video_id] = {}

        summary = {
            'graph_data': {
                'before': {'spam': spam_count, 'non_spam': non_spam_count},
                'after': {'spam': spam_count, 'non_spam': non_spam_count}
            },
            'can_delete': can_delete,
            'delete_message': delete_message
        }

        return render_template(
            'index.html',
            comments=comments_data,
            video_id=video_id,
            model_name='SVM Enhanced',
            summary=summary,
            video_info=video_info,
            error=None
        )

    except ValueError as ve:
        logger.error(f"Value error: {str(ve)}", exc_info=True)
        error_message = str(ve)
    except HttpError as http_err:
        logger.error(f"HTTP error: {str(http_err)}", exc_info=True)
        error_message = str(http_err)
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}", exc_info=True)
        error_message = f"Terjadi error tidak terduga: {str(e)}"

    return render_template(
        'index.html',
        error=error_message,
        comments=None,
        video_id=session.get('video_id'),
        model_name='SVM Enhanced',
        summary=None,
        video_info=None
    )

@app.route('/correct_label', methods=['POST'])
def correct_label():
    try:
        data = request.get_json()
        comment_id = data.get('comment_id')
        comment_text = data.get('comment_text')
        new_label = data.get('new_label')
        video_id = session.get('video_id')

        if not comment_id or not comment_text or new_label is None or not video_id:
            logger.error(f"Invalid input: comment_id={comment_id}, comment_text={comment_text[:50] if comment_text else 'None'}..., new_label={new_label}, video_id={video_id}")
            return jsonify({'message': 'Input tidak lengkap'}), 400
        
        if new_label not in [0, 1]:
            logger.error(f"Invalid label: {new_label}")
            return jsonify({'message': 'Label harus 0 (Clean) atau 1 (Spam)'}), 400

        # Initialize corrections CSV
        initialize_corrections_csv()

        # Update session corrections
        if video_id not in corrected_comments:
            corrected_comments[video_id] = {}
        corrected_comments[video_id][comment_id] = bool(new_label)
        
        # Update comments data in session
        if video_id in comments_data_session:
            for comment in comments_data_session[video_id]:
                if comment['id'] == comment_id:
                    comment['is_spam'] = bool(new_label)
                    break

        # Save correction to CSV
        try:
            correction_data = {
                'comment': comment_text,
                'label': new_label,
                'corrected_by': 'user',
                'timestamp': datetime.now().isoformat(),
                'video_id': video_id
            }
            
            # Append to corrections CSV
            if os.path.exists(CORRECTIONS_DATASET_PATH):
                corrections_df = pd.read_csv(CORRECTIONS_DATASET_PATH, quoting=csv.QUOTE_ALL)
            else:
                corrections_df = pd.DataFrame(columns=['comment', 'label', 'corrected_by', 'timestamp', 'video_id'])
            
            new_correction_df = pd.DataFrame([correction_data])
            updated_df = pd.concat([corrections_df, new_correction_df], ignore_index=True)
            
            # Remove duplicates (keep latest correction)
            updated_df = updated_df.drop_duplicates(subset=['comment'], keep='last')
            updated_df.to_csv(CORRECTIONS_DATASET_PATH, index=False, quoting=csv.QUOTE_ALL)
            
            logger.info(f"Saved correction for comment ID {comment_id} to corrections dataset")
            
        except Exception as e:
            logger.error(f"Error saving correction to CSV: {str(e)}")
            return jsonify({'message': f'Label diubah tapi gagal disimpan: {str(e)}'}), 500

        logger.info(f"Corrected label for comment ID {comment_id} to {'Spam' if new_label == 1 else 'Clean'}")
        return jsonify({'message': f'Label berhasil diubah ke {"Clean" if new_label == 0 else "Spam"} dan disimpan!'})
        
    except Exception as e:
        logger.error(f"Error saat koreksi label: {str(e)}")
        return jsonify({'message': f'Gagal mengoreksi label: {str(e)}'}), 500

@app.route('/delete_comments', methods=['POST'])
def delete_comments():
    try:
        video_id = request.form.get('video_id') or session.get('video_id')
        if not video_id or video_id not in comments_data_session:
            return render_template('index.html', 
                error="No video ID or comments data. Please detect comments first.", 
                comments=None, 
                video_id=None, 
                model_name='SVM Enhanced', 
                video_info=None)
        
        # Check permissions
        can_delete = session.get('can_delete', False)
        if not can_delete:
            delete_message = session.get('delete_message', 'Permission denied')
            return render_template('index.html',
                error=f"Cannot delete comments: {delete_message}",
                comments=comments_data_session.get(video_id, []),
                video_id=video_id,
                model_name='SVM Enhanced',
                video_info=None,
                summary={'can_delete': False, 'delete_message': delete_message}
            )

        creds = get_credentials()
        youtube = build('youtube', 'v3', credentials=creds)
        
        logger.debug(f"Deleting spam comments for video ID: {video_id}")
        video_response = youtube.videos().list(part='snippet', id=video_id).execute()
        if not video_response['items']:
            return render_template('index.html', 
                error=f"Video with ID {video_id} not found.", 
                comments=None, 
                video_id=video_id, 
                model_name='SVM Enhanced', 
                video_info=None)
        
        video_item = video_response['items'][0]['snippet']
        video_info = {
            'id': video_id,
            'title': video_item.get('title', 'N/A'),
            'channel': video_item.get('channelTitle', 'N/A'),
            'date': datetime.strptime(video_item.get('publishedAt', ''), '%Y-%m-%dT%H:%M:%SZ').strftime('%Y-%m-%d') if video_item.get('publishedAt') else 'N/A',
            'total_comments': 0
        }

        comments_data = comments_data_session[video_id]
        initial_spam_count = sum(1 for c in comments_data if c['is_spam'] or (video_id in corrected_comments and c['id'] in corrected_comments[video_id] and corrected_comments[video_id][c['id']]))
        initial_non_spam_count = len(comments_data) - initial_spam_count

        deleted_count = 0
        failed_count = 0
        deleted_comments = []
        processed_comment_ids = set()

        for comment in comments_data:
            comment_id = comment['id']
            if comment_id in processed_comment_ids:
                continue

            is_spam = comment['is_spam']
            if video_id in corrected_comments and comment_id in corrected_comments[video_id]:
                is_spam = corrected_comments[video_id][comment_id]
                
            if is_spam:
                logger.debug(f"Processing spam comment ID {comment_id}")
                processed_comment_ids.add(comment_id)
                try:
                    youtube.comments().delete(id=comment_id).execute()
                    deleted_count += 1
                    deleted_comments.append({'id': comment_id, 'text': comment['text']})
                    logger.debug(f"Deleted comment ID {comment_id}")
                except HttpError as e:
                    error_status = e.resp.status
                    error_reason = e._get_reason()
                    error_content = e.content.decode('utf-8') if e.content else 'No additional details'
                    logger.error(f"Failed to delete comment ID {comment_id}: HTTP {error_status} - {error_reason}. Details: {error_content}")
                    try:
                        youtube.comments().setModerationStatus(
                            id=comment_id,
                            moderationStatus='heldForReview'
                        ).execute()
                        deleted_count += 1
                        deleted_comments.append({'id': comment_id, 'text': comment['text']})
                        logger.debug(f"Marked comment ID {comment_id} as held for review (spam)")
                    except HttpError as e2:
                        error_status2 = e2.resp.status
                        error_reason2 = e2._get_reason()
                        error_content2 = e2.content.decode('utf-8') if e2.content else 'No additional details'
                        logger.error(f"Also failed to mark comment ID {comment_id} as spam: HTTP {error_status2} - {error_reason2}. Details: {error_content2}")
                        failed_count += 1
                        continue

        # Clean up corrected comments
        if video_id in corrected_comments:
            corrected_comments[video_id] = {k: v for k, v in corrected_comments[video_id].items() 
                                          if k not in processed_comment_ids}
            if not corrected_comments[video_id]:
                del corrected_comments[video_id]

        # Get updated comments
        try:
            updated_comments_response = youtube.commentThreads().list(
                part='snippet',
                videoId=video_id,
                textFormat='plainText',
                maxResults=100
            ).execute()

            comments_data = []
            final_spam_count = 0
            final_non_spam_count = 0
            for item in updated_comments_response.get('items', []):
                comment_text = item['snippet']['topLevelComment']['snippet']['textDisplay']
                comment_id = item['id']
                author = item['snippet']['topLevelComment']['snippet']['authorDisplayName']
                is_spam = detect_spam(comment_text)
                if video_id in corrected_comments and comment_id in corrected_comments[video_id]:
                    is_spam = corrected_comments[video_id][comment_id]
                comments_data.append({
                    'id': comment_id,
                    'text': comment_text,
                    'author': author,
                    'is_spam': is_spam
                })
                if is_spam:
                    final_spam_count += 1
                else:
                    final_non_spam_count += 1

            comments_data_session[video_id] = comments_data
        except Exception as e:
            logger.error(f"Error fetching updated comments: {e}")
            final_spam_count = 0
            final_non_spam_count = 0
            comments_data = []

        graph_data = {
            'before': {'spam': initial_spam_count, 'non_spam': initial_non_spam_count},
            'after': {'spam': final_spam_count, 'non_spam': final_non_spam_count}
        }

        if failed_count > 0:
            return render_template('index.html',
                summary={
                    'deleted_count': deleted_count,
                    'failed_count': failed_count,
                    'deleted_comments': deleted_comments,
                    'graph_data': graph_data,
                    'can_delete': True
                },
                comments=comments_data,
                video_id=video_id,
                video_info=video_info,
                model_name='SVM Enhanced',
                error=f"Failed to delete {failed_count} comment(s). Check logs for details."
            )
        
        return render_template('index.html',
            summary={
                'deleted_count': deleted_count,
                'failed_count': failed_count,
                'deleted_comments': deleted_comments,
                'graph_data': graph_data,
                'can_delete': True
            },
            comments=comments_data,
            video_id=video_id,
            video_info=video_info,
            model_name='SVM Enhanced',
            success=f"Successfully deleted {deleted_count} spam comment(s)!" if deleted_count > 0 else "No spam comments to delete."
        )
        
    except Exception as e:
        logger.error(f"Error deleting comments: {str(e)}", exc_info=True)
        return render_template('index.html',
            error=f"Error deleting comments: {str(e)}",
            comments=comments_data_session.get(video_id, []) if 'video_id' in locals() else [],
            video_id=video_id if 'video_id' in locals() else None,
            model_name='SVM Enhanced',
            video_info=video_info if 'video_info' in locals() else None,
            summary={
                'deleted_count': deleted_count if 'deleted_count' in locals() else 0,
                'failed_count': failed_count if 'failed_count' in locals() else 0,
                'deleted_comments': deleted_comments if 'deleted_comments' in locals() else [],
                'graph_data': graph_data if 'graph_data' in locals() else None,
                'can_delete': False
            }
        )

if __name__ == '__main__':
    # Initialize corrections CSV on startup
    initialize_corrections_csv()
    
    # Check if required files exist
    if not os.path.exists(CLIENT_SECRETS_FILE):
        logger.error(f"Credentials file not found: {CLIENT_SECRETS_FILE}")
        print(f"❌ Error: {CLIENT_SECRETS_FILE} not found!")
        print("Please download your OAuth 2.0 credentials from Google Cloud Console.")
        exit(1)
    
    if not (BASE_DIR / 'spam_model_svm_fresh.pkl').exists():
        logger.warning("Model file not found. Pattern-based detection will be used.")
        print("⚠️  Warning: spam_model_svm_fresh.pkl not found!")
        print("Pattern-based detection will be used until model is available.")
    
    print("🚀 JudolCrusher Enhanced is starting...")
    print(f"📊 Model: {'ML + Pattern Detection' if model else 'Pattern Detection Only'}")
    print(f"📁 Corrections CSV: {CORRECTIONS_DATASET_PATH}")
    print(f"🔗 Redirect URI: {REDIRECT_URI}")
    print("=" * 50)
    
    app.run(debug=True, host='0.0.0.0', port=5000)