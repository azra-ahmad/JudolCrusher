# JudolCrusher

A web application for detecting and managing spam comments on YouTube videos using machine learning and pattern-based detection.

## Project Purpose

JudolCrusher helps YouTube content creators identify, correct, and remove spam comments from their videos. It combines machine learning (SVM classifier) with rule-based pattern matching to classify comments as spam or clean. Users can authenticate via Google OAuth, analyze video comments, manually correct labels, and delete spam comments if they own the video.

This project was developed as a university assignment demonstrating web development, API integration, machine learning application, and data processing.

## Tech Stack

- **Backend Framework:** Flask (Python)
- **Frontend:** HTML, CSS, JavaScript (with Tailwind CSS)
- **Machine Learning:** Scikit-learn (SVM), Imbalanced-learn (SMOTE)
- **APIs:** YouTube Data API v3, Google OAuth 2.0
- **Data Processing:** Pandas, NLTK, Sastrawi (Indonesian text processing)
- **Deployment:** Gunicorn, Docker, Redis (optional for rate limiting)
- **Other:** Flask-WTF (CSRF protection), Flask-Limiter (rate limiting)

## System Flow

1. **Authentication:** User logs in via Google OAuth to access YouTube API.
2. **Video Analysis:** User enters a YouTube video ID.
3. **Comment Fetching:** App retrieves comments using YouTube Data API (up to 100 comments for performance).
4. **Spam Detection:** Each comment is analyzed using:
   - Machine learning model (SVM with TF-IDF features)
   - Pattern-based rules (gambling keywords, links, emojis, etc.)
5. **User Interaction:** User can view results, correct misclassifications, and delete spam comments (if video owner).
6. **Data Persistence:** Corrections are saved to CSV for model improvement.

## How to Run the Project

### Prerequisites
- Python 3.11 (matches the pinned machine-learning dependencies)
- Google Cloud Console account (for OAuth credentials)
- YouTube Data API v3 enabled

### Setup Steps

1. **Clone or Download the Repository**
   ```
   git clone https://github.com/azra-ahmad/JudolCrusher.git
   cd JudolCrusher
   ```

2. **Create Virtual Environment**
   ```
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # Linux/Mac
   source .venv/bin/activate
   ```

3. **Install Dependencies**
   ```
   pip install -r requirements.txt
   ```

4. **Set Up Environment Variables**
   - Copy `.env.example` to `.env`
   - Fill in the required values:
     - `SECRET_KEY`: Generate a secure random key (e.g., using `openssl rand -hex 32`)
     - `REDIRECT_URI`: Your OAuth redirect URI (default: `http://localhost:5000/callback`)

5. **Set Up Google OAuth**
   - Go to Google Cloud Console
   - Create a new project or select existing
   - Enable YouTube Data API v3
   - Create OAuth 2.0 credentials
   - Download `credentials.json` and place in project root
   - Configure authorized redirect URIs to match `REDIRECT_URI`

6. **Download NLTK Data** (if not automatic)
   ```
   python -c "import nltk; nltk.download('punkt'); nltk.download('stopwords')"
   ```

7. **Run the Application**
   ```
   python app.py
   ```
   - Open browser to `http://localhost:5000`
   - Log in with Google account
   - Enter a YouTube video ID to analyze

### Deployment (Optional)
- Use `wsgi.py` with Gunicorn
- Use provided `Dockerfile` and `docker-compose.yml`
- Set `FLASK_ENV=production` in `.env`

## Project Structure

- `app.py`: Main Flask application
- `preprocess.py`: Text preprocessing utilities
- `requirements.txt`: Python dependencies
- `templates/`: HTML templates
- `static/`: Static assets (CSS, JS, images)
- `data/`: Datasets and trained models (CSV files, PKL model)
- `docs/`: Documentation and analysis notebooks

## Features

- Google OAuth authentication
- YouTube comment fetching and analysis
- Dual spam detection (ML + patterns)
- Manual label correction
- Spam comment deletion (for video owners)
- Responsive web interface
- Data persistence for corrections

## Limitations

- Limited to 100 comments per video for performance
- Requires video owner permission for deletion
- Pattern detection tuned for Indonesian gambling spam
- No real-time comment monitoring

## Windows quick start

Run `run.cmd` from the project folder, or use `.\.venv\Scripts\python.exe app.py`. The launcher selects the project environment rather than the system Python. The application loads `.env` automatically.
