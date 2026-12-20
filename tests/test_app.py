import re
import tempfile
import unittest
from pathlib import Path
from app import create_app


class BlogTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = create_app({'TESTING': True, 'SECRET_KEY': 'test-key',
                               'DATABASE': str(Path(self.temp.name) / 'test.db')})
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp.cleanup()

    def post(self, url, **data):
        with self.client.session_transaction() as session:
            token = session.get('csrf_token')
        return self.client.post(url, data={**data, 'csrf_token': token})

    def login(self, username='student', password='student123'):
        self.client.get('/login')
        response = self.post('/login', username=username, password=password)
        self.assertEqual(response.status_code, 302)
        self.client.get('/dashboard')

    def test_full_workflow(self):
        self.assertEqual(self.client.get('/dashboard').status_code, 302)
        self.login()
        self.assertEqual(self.post('/categories', name='Technology').status_code, 302)
        self.assertEqual(self.post('/posts/new', title='First post', content='<p>Hello</p>', category_id='1').status_code, 302)
        self.assertIn(b'First post', self.client.get('/').data)
        self.assertIn(b'<p>Hello</p>', self.client.get('/posts/1').data)
        self.assertIn(b'First post', self.client.get('/categories/1').data)
        self.assertEqual(self.post('/posts/1/edit', title='Updated', content='<script>alert(1)</script><b>Safe</b>', category_id='1').status_code, 302)
        self.assertNotIn(b'<script>', self.client.get('/posts/1').data)
        self.assertIn(b'Updated', self.client.get('/').data)
        self.post('/posts/1/toggle')
        self.assertEqual(self.client.get('/posts/1').status_code, 404)
        self.assertNotIn(b'Updated', self.client.get('/').data)
        self.post('/posts/1/toggle')
        self.assertEqual(self.client.get('/posts/1').status_code, 200)
        self.post('/logout')
        self.login('guest', 'guest123')
        self.assertNotIn(b'Updated', self.client.get('/dashboard').data)
        self.assertEqual(self.post('/posts/1/delete').status_code, 404)
        self.post('/logout')
        self.login()
        self.assertEqual(self.post('/posts/1/delete').status_code, 302)
        self.assertEqual(self.client.get('/posts/1').status_code, 404)

    def test_invalid_login_and_csrf(self):
        self.client.get('/login')
        self.assertIn(b'Incorrect username or password', self.post('/login', username='student', password='wrong').data)
        self.assertEqual(self.client.post('/login', data={'username': 'student'}).status_code, 400)

    def test_social_and_premium(self):
        self.login()
        self.assertEqual(self.post('/posts/new', title='Public post', content='Cloud computing').status_code, 302)
        self.assertEqual(self.post('/posts/new', title='Private draft', content='Draft', mode='draft').status_code, 302)
        self.assertNotIn(b'Private draft', self.client.get('/?q=Private').data)
        self.assertEqual(self.client.get('/posts/2').status_code, 404)
        self.assertEqual(self.client.get('/analytics').status_code, 200)
        self.assertEqual(self.post('/settings', display_name='Campus Creator', bio='Learning Flask', theme='dark').status_code, 302)
        self.assertIn(b'class="dark"', self.client.get('/settings').data)
        self.post('/logout')
        self.login('guest', 'guest123')
        self.assertEqual(self.client.get('/analytics').status_code, 403)
        self.assertEqual(self.post('/settings', display_name='Guest', bio='', theme='dark').status_code, 403)
        self.assertIn(b'Public post', self.client.get('/?q=Cloud').data)
        self.assertEqual(self.post('/posts/1/like').status_code, 302)
        self.assertIn(b'1 likes', self.client.get('/posts/1').data)
        self.assertEqual(self.post('/posts/1/comments', content='Great post!').status_code, 302)
        self.assertIn(b'Great post!', self.client.get('/posts/1').data)
        self.assertEqual(self.post('/posts/1/bookmark').status_code, 302)
        self.assertIn(b'Public post', self.client.get('/bookmarks').data)
        self.post('/logout')
        self.login()
        self.assertIn(b'Public post', self.client.get('/analytics').data)
        self.assertEqual(self.post('/comments/1/delete').status_code, 302)
        self.post('/posts/1/toggle')
        self.assertEqual(self.client.get('/posts/1').status_code, 404)
        self.post('/logout')
        self.login('guest', 'guest123')
        self.assertNotIn(b'Public post', self.client.get('/bookmarks').data)
        self.assertEqual(self.post('/posts/1/like').status_code, 404)

    def test_registration(self):
        self.client.get('/register')
        self.assertEqual(self.post('/register', username='new_member', password='secure123').status_code, 302)
        self.login('new_member', 'secure123')
        self.assertEqual(self.client.get('/profile/new_member').status_code, 200)
        self.assertEqual(self.client.get('/analytics').status_code, 403)


if __name__ == '__main__':
    unittest.main()
