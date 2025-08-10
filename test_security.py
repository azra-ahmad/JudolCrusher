import unittest
import json
from app import app, sanitize_comment_text, validate_video_id
from config import DevelopmentConfig

class SecurityTestCase(unittest.TestCase):
    
    def setUp(self):
        app.config.from_object(DevelopmentConfig)
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False  # Disable CSRF for tests
        self.app = app.test_client()
        self.ctx = app.app_context()
        self.ctx.push()
    
    def tearDown(self):
        self.ctx.pop()
    
    def test_sanitize_comment_text(self):
        """Test comment text sanitization"""
        # Test XSS prevention
        malicious_input = '<script>alert("xss")</script>Normal text'
        sanitized = sanitize_comment_text(malicious_input)
        self.assertNotIn('<script>', sanitized)
        self.assertNotIn('alert', sanitized)
        
        # Test length limiting
        long_input = 'A' * 6000
        sanitized = sanitize_comment_text(long_input)
        self.assertLessEqual(len(sanitized), 5003)  # 5000 + "..."
        
        # Test HTML removal
        html_input = '<div>Test</div><p>Paragraph</p>'
        sanitized = sanitize_comment_text(html_input)
        self.assertEqual(sanitized, 'TestParagraph')
    
    def test_validate_video_id(self):
        """Test video ID validation"""
        # Valid video IDs
        valid_ids = ['GvdVseT0XaY', 'dQw4w9WgXcQ', 'J---aiyznGQ']
        for vid_id in valid_ids:
            is_valid, message = validate_video_id(vid_id)
            self.assertTrue(is_valid, f"Should be valid: {vid_id}")
        
        # Invalid video IDs
        invalid_ids = [
            '',  # Empty
            'short',  # Too short
            'toolongvideoid123',  # Too long
            'invalid@chars',  # Invalid characters
            'GvdVseT0XaY<script>',  # XSS attempt
        ]
        
        for vid_id in invalid_ids:
            is_valid, message = validate_video_id(vid_id)
            self.assertFalse(is_valid, f"Should be invalid: {vid_id}")
    
    def test_csrf_protection(self):
        """Test CSRF protection is enabled"""
        # Note: This test requires CSRF to be enabled
        app.config['WTF_CSRF_ENABLED'] = True
        
        response = self.app.post('/detect_comments', data={
            'video_id': 'GvdVseT0XaY'
        })
        
        # Should redirect to error or show CSRF error
        self.assertIn(response.status_code, [400, 403])
        
        app.config['WTF_CSRF_ENABLED'] = False  # Reset for other tests
    
    def test_json_api_security(self):
        """Test JSON API security"""
        # Test malformed JSON
        response = self.app.post('/correct_label',
                                data='invalid json',
                                content_type='application/json')
        self.assertEqual(response.status_code, 400)
        
        # Test missing fields
        response = self.app.post('/correct_label',
                                data=json.dumps({}),
                                content_type='application/json')
        self.assertEqual(response.status_code, 400)
        
        # Test invalid label values
        response = self.app.post('/correct_label',
                                data=json.dumps({
                                    'comment_id': 'test',
                                    'comment_text': 'test',
                                    'new_label': 'invalid'
                                }),
                                content_type='application/json')
        self.assertEqual(response.status_code, 400)

if __name__ == '__main__':
    unittest.main()

    