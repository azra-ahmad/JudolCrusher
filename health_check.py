from flask import jsonify
import os
import pickle

def add_health_routes(app):
    """Add health check routes to Flask app"""
    
    @app.route('/health')
    def health_check():
        """Basic health check endpoint"""
        try:
            # Check if model is loaded
            model_status = "loaded" if hasattr(app, 'model') and app.model else "missing"
            
            # Check required files
            files_status = {
                'credentials': os.path.exists(app.config.get('CLIENT_SECRETS_FILE', 'credentials.json')),
                'model': os.path.exists(app.config.get('MODEL_PATH', 'spam_model_svm_fresh.pkl')),
                'dataset': os.path.exists(app.config.get('MAIN_DATASET_PATH', 'dataset_final.csv'))
            }
            
            # Overall status
            status = "healthy" if all(files_status.values()) else "degraded"
            
            return jsonify({
                'status': status,
                'model': model_status,
                'files': files_status,
                'environment': app.config.get('ENV', 'unknown')
            }), 200 if status == "healthy" else 503
            
        except Exception as e:
            return jsonify({
                'status': 'error',
                'message': str(e)
            }), 500
    
    @app.route('/health/ready')
    def readiness_check():
        """Kubernetes readiness probe"""
        try:
            # Test basic functionality
            from app import detect_spam_pattern
            test_result = detect_spam_pattern("test comment")
            
            return jsonify({
                'ready': True,
                'test_passed': isinstance(test_result, bool)
            }), 200
        except Exception as e:
            return jsonify({
                'ready': False,
                'error': str(e)
            }), 503
