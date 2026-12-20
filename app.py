"""IS211 course project: a small multi-user blog."""
import os
import re
import secrets
import sqlite3
from functools import wraps
from pathlib import Path
from html import escape
from html.parser import HTMLParser

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = Path(__file__).resolve().parent


class SafeHTML(HTMLParser):
    """Allow simple formatting tags, but never attributes or executable HTML."""
    allowed = {'p', 'br', 'strong', 'em', 'b', 'i', 'ul', 'ol', 'li',
               'h2', 'h3', 'blockquote', 'code', 'pre'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.allowed:
            self.parts.append('<' + tag + '>')

    def handle_endtag(self, tag):
        if tag in self.allowed and tag != 'br':
            self.parts.append('</' + tag + '>')

    def handle_startendtag(self, tag, attrs):
        if tag in self.allowed:
            self.parts.append('<' + tag + '>')
            if tag != 'br':
                self.parts.append('</' + tag + '>')

    def handle_data(self, data):
        self.parts.append(escape(data))


def safe_html(content):
    parser = SafeHTML()
    parser.feed(content)
    parser.close()
    return ''.join(parser.parts)


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=os.environ.get('BLOG_SECRET_KEY') or secrets.token_hex(32),
                      DATABASE=str(BASE_DIR / 'instance' / 'blog.db'),
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      MAX_CONTENT_LENGTH=256 * 1024)
    if test_config:
        app.config.update(test_config)
    Path(app.config['DATABASE']).parent.mkdir(parents=True, exist_ok=True)
    app.jinja_env.filters['safe_html'] = safe_html

    def get_db():
        if 'db' not in g:
            g.db = sqlite3.connect(app.config['DATABASE'])
            g.db.row_factory = sqlite3.Row
            g.db.execute('PRAGMA foreign_keys = ON')
        return g.db

    @app.teardown_appcontext
    def close_db(error=None):
        db = g.pop('db', None)
        if db is not None:
            db.close()

    def init_db():
        db = get_db()
        db.executescript((BASE_DIR / 'schema.sql').read_text(encoding='utf-8'))
        for username, password in [('student', 'student123'), ('guest', 'guest123')]:
            if db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone() is None:
                db.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)',
                           (username, generate_password_hash(password)))
        db.execute("INSERT OR IGNORE INTO profiles (user_id, display_name, premium) SELECT id, username, CASE WHEN username = 'student' THEN 1 ELSE 0 END FROM users")
        db.commit()

    @app.before_request
    def load_user():
        user_id = session.get('user_id')
        g.user = (get_db().execute('SELECT users.id, username, display_name, bio, premium, theme FROM users JOIN profiles ON users.id = profiles.user_id WHERE users.id = ?',
                                   (user_id,)).fetchone() if user_id else None)
        if request.method == 'POST':
            expected = session.get('csrf_token', '')
            received = request.form.get('csrf_token', '')
            if not expected or not secrets.compare_digest(expected, received):
                abort(400, 'Invalid form token. Reload the page and try again.')

    @app.context_processor
    def form_token():
        if 'csrf_token' not in session:
            session['csrf_token'] = secrets.token_hex(24)
        return {'csrf_token': session['csrf_token']}

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                return redirect(url_for('login'))
            return view(*args, **kwargs)
        return wrapped

    post_query = '''SELECT posts.*, users.username AS author, categories.name AS category,
                    profiles.display_name, profiles.premium AS author_premium,
                    (SELECT COUNT(*) FROM likes WHERE post_id = posts.id) AS like_count,
                    (SELECT COUNT(*) FROM comments WHERE post_id = posts.id) AS comment_count
                    FROM posts JOIN users ON posts.user_id = users.id
                    JOIN profiles ON profiles.user_id = users.id
                    LEFT JOIN categories ON posts.category_id = categories.id'''

    def own_post(post_id):
        post = get_db().execute(post_query + ' WHERE posts.id = ? AND posts.user_id = ?',
                                (post_id, g.user['id'])).fetchone()
        if post is None:
            abort(404)
        return post

    def categories():
        return get_db().execute('SELECT * FROM categories WHERE user_id = ? ORDER BY name',
                                (g.user['id'],)).fetchall()

    @app.route('/')
    def index():
        q = request.args.get('q', '').strip()[:150]
        sql = post_query + ' WHERE published = 1'
        params = []
        if q:
            sql += ' AND (posts.title LIKE ? OR posts.content LIKE ? OR users.username LIKE ? OR categories.name LIKE ?)'
            params = ['%' + q + '%'] * 4
        posts = get_db().execute(sql + ' ORDER BY published_at DESC, posts.id DESC', params).fetchall()
        return render_template('index.html', posts=posts, heading='Search results' if q else 'Latest posts', q=q)

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            user = get_db().execute('SELECT * FROM users WHERE username = ?',
                                    (request.form.get('username', '').strip(),)).fetchone()
            if user and check_password_hash(user['password_hash'], request.form.get('password', '')):
                session.clear()
                session['user_id'] = user['id']
                return redirect(url_for('dashboard'))
            flash('Incorrect username or password.')
        return render_template('login.html')

    @app.post('/logout')
    def logout():
        session.clear()
        return redirect(url_for('index'))

    @app.route('/dashboard')
    @login_required
    def dashboard():
        posts = get_db().execute(post_query + ' WHERE posts.user_id = ? ORDER BY posts.id DESC',
                                 (g.user['id'],)).fetchall()
        return render_template('dashboard.html', posts=posts)

    def post_form(post=None):
        if request.method == 'POST':
            title = request.form.get('title', '').strip()
            content = request.form.get('content', '').strip()
            category_id = request.form.get('category_id', type=int)
            allowed = {category['id'] for category in categories()}
            if not title or not content or len(title) > 150 or len(content) > 20000:
                flash('Enter a title (up to 150 characters) and content (up to 20,000 characters).')
            elif category_id is not None and category_id not in allowed:
                abort(400, 'Invalid category.')
            else:
                db = get_db()
                if post is None:
                    db.execute('INSERT INTO posts (title, content, user_id, category_id, published) VALUES (?, ?, ?, ?, ?)',
                               (title, content, g.user['id'], category_id, int(request.form.get('mode') != 'draft')))
                else:
                    db.execute('UPDATE posts SET title = ?, content = ?, category_id = ? WHERE id = ?',
                               (title, content, category_id, post['id']))
                db.commit()
                flash('Post saved.')
                return redirect(url_for('dashboard'))
        return render_template('post_form.html', post=post, categories=categories())

    @app.route('/posts/new', methods=['GET', 'POST'])
    @login_required
    def new_post():
        return post_form()

    @app.route('/posts/<int:post_id>/edit', methods=['GET', 'POST'])
    @login_required
    def edit_post(post_id):
        return post_form(own_post(post_id))

    @app.post('/posts/<int:post_id>/delete')
    @login_required
    def delete_post(post_id):
        own_post(post_id)
        db = get_db()
        db.execute('DELETE FROM posts WHERE id = ?', (post_id,))
        db.commit()
        flash('Post deleted.')
        return redirect(url_for('dashboard'))

    @app.post('/posts/<int:post_id>/toggle')
    @login_required
    def toggle_post(post_id):
        post = own_post(post_id)
        db = get_db()
        if post['published']:
            db.execute('UPDATE posts SET published = 0 WHERE id = ?', (post_id,))
        else:
            db.execute('UPDATE posts SET published = 1, published_at = CURRENT_TIMESTAMP WHERE id = ?', (post_id,))
        db.commit()
        return redirect(url_for('dashboard'))

    @app.route('/posts/<int:post_id>')
    def permalink(post_id):
        post = get_db().execute(post_query + ' WHERE posts.id = ? AND published = 1', (post_id,)).fetchone()
        if post is None:
            abort(404)
        db = get_db()
        comments = db.execute('''SELECT comments.*, users.username, profiles.display_name
            FROM comments JOIN users ON users.id = comments.user_id
            JOIN profiles ON profiles.user_id = users.id
            WHERE post_id = ? ORDER BY comments.created_at, comments.id''', (post_id,)).fetchall()
        liked = saved = False
        if g.user:
            liked = bool(db.execute('SELECT 1 FROM likes WHERE user_id = ? AND post_id = ?', (g.user['id'], post_id)).fetchone())
            saved = bool(db.execute('SELECT 1 FROM bookmarks WHERE user_id = ? AND post_id = ?', (g.user['id'], post_id)).fetchone())
        return render_template('detail.html', post=post, comments=comments, liked=liked, saved=saved)

    @app.route('/categories', methods=['GET', 'POST'])
    @login_required
    def manage_categories():
        if request.method == 'POST':
            name = request.form.get('name', '').strip()
            if not name or len(name) > 60:
                flash('Enter a category name (up to 60 characters).')
            else:
                db = get_db()
                try:
                    db.execute('INSERT INTO categories (name, user_id) VALUES (?, ?)', (name, g.user['id']))
                    db.commit()
                    flash('Category added.')
                except sqlite3.IntegrityError:
                    db.rollback()
                    flash('That category already exists.')
            return redirect(url_for('manage_categories'))
        return render_template('categories.html', categories=categories())

    @app.route('/categories/<int:category_id>')
    def category_posts(category_id):
        db = get_db()
        category = db.execute('SELECT * FROM categories WHERE id = ?', (category_id,)).fetchone()
        if category is None:
            abort(404)
        posts = db.execute(post_query + ' WHERE posts.category_id = ? AND published = 1 ORDER BY published_at DESC, posts.id DESC',
                           (category_id,)).fetchall()
        return render_template('index.html', posts=posts, heading=category['name'])

    @app.route('/register', methods=['GET', 'POST'])
    def register():
        if request.method == 'POST':
            username = request.form.get('username', '').strip().lower()
            password = request.form.get('password', '')
            if not re.fullmatch(r'[a-z0-9_]{3,30}', username) or not 8 <= len(password) <= 128:
                flash('Use 3–30 letters, numbers or underscores and a password of 8–128 characters.')
            else:
                db = get_db()
                try:
                    cursor = db.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)',
                                        (username, generate_password_hash(password)))
                    db.execute('INSERT INTO profiles (user_id, display_name) VALUES (?, ?)', (cursor.lastrowid, username))
                    db.commit()
                    flash('Account created. Log in to get started.')
                    return redirect(url_for('login'))
                except sqlite3.IntegrityError:
                    db.rollback()
                    flash('That username is already taken.')
        return render_template('register.html')

    @app.route('/profile/<username>')
    def profile(username):
        db = get_db()
        person = db.execute('SELECT username, display_name, bio, premium FROM users JOIN profiles ON users.id = profiles.user_id WHERE username = ?', (username,)).fetchone()
        if person is None:
            abort(404)
        posts = db.execute(post_query + ' WHERE users.username = ? AND published = 1 ORDER BY published_at DESC, posts.id DESC', (username,)).fetchall()
        return render_template('index.html', posts=posts, heading=person['display_name'], person=person)

    @app.route('/settings', methods=['GET', 'POST'])
    @login_required
    def settings():
        if request.method == 'POST':
            name = request.form.get('display_name', '').strip()
            bio = request.form.get('bio', '').strip()
            theme = request.form.get('theme', 'light')
            if not 1 <= len(name) <= 60 or len(bio) > 500 or theme not in ('light', 'dark'):
                flash('Enter a valid display name, bio and theme.')
            elif theme == 'dark' and not g.user['premium']:
                abort(403)
            else:
                db = get_db()
                db.execute('UPDATE profiles SET display_name = ?, bio = ?, theme = ? WHERE user_id = ?', (name, bio, theme, g.user['id']))
                db.commit()
                flash('Profile updated.')
                return redirect(url_for('settings'))
        return render_template('settings.html')

    def public_post(post_id):
        post = get_db().execute('SELECT * FROM posts WHERE id = ? AND published = 1', (post_id,)).fetchone()
        if post is None:
            abort(404)
        return post

    def toggle_relation(table, post_id):
        public_post(post_id)
        db = get_db()
        # Table names are fixed by the two route functions, never supplied by the visitor.
        args = (g.user['id'], post_id)
        if db.execute(f'SELECT 1 FROM {table} WHERE user_id = ? AND post_id = ?', args).fetchone():
            db.execute(f'DELETE FROM {table} WHERE user_id = ? AND post_id = ?', args)
        else:
            db.execute(f'INSERT INTO {table} (user_id, post_id) VALUES (?, ?)', args)
        db.commit()
        return redirect(url_for('permalink', post_id=post_id))

    @app.post('/posts/<int:post_id>/like')
    @login_required
    def like_post(post_id):
        return toggle_relation('likes', post_id)

    @app.post('/posts/<int:post_id>/bookmark')
    @login_required
    def bookmark_post(post_id):
        return toggle_relation('bookmarks', post_id)

    @app.route('/bookmarks')
    @login_required
    def saved_posts():
        posts = get_db().execute(post_query + ' WHERE published = 1 AND EXISTS (SELECT 1 FROM bookmarks WHERE bookmarks.post_id = posts.id AND bookmarks.user_id = ?) ORDER BY published_at DESC, posts.id DESC', (g.user['id'],)).fetchall()
        return render_template('index.html', posts=posts, heading='Saved posts')

    @app.post('/posts/<int:post_id>/comments')
    @login_required
    def add_comment(post_id):
        public_post(post_id)
        content = request.form.get('content', '').strip()
        if not 1 <= len(content) <= 1000:
            flash('Comments must be between 1 and 1,000 characters.')
        else:
            db = get_db()
            db.execute('INSERT INTO comments (user_id, post_id, content) VALUES (?, ?, ?)', (g.user['id'], post_id, content))
            db.commit()
        return redirect(url_for('permalink', post_id=post_id))

    @app.post('/comments/<int:comment_id>/delete')
    @login_required
    def delete_comment(comment_id):
        db = get_db()
        comment = db.execute('SELECT comments.*, posts.user_id AS owner FROM comments JOIN posts ON posts.id = comments.post_id WHERE comments.id = ? AND posts.published = 1', (comment_id,)).fetchone()
        if not comment or g.user['id'] not in (comment['user_id'], comment['owner']):
            abort(404)
        db.execute('DELETE FROM comments WHERE id = ?', (comment_id,))
        db.commit()
        return redirect(url_for('permalink', post_id=comment['post_id']))

    @app.route('/premium')
    def premium():
        return render_template('premium.html')

    @app.route('/analytics')
    @login_required
    def analytics():
        if not g.user['premium']:
            abort(403)
        posts = get_db().execute(post_query + ' WHERE posts.user_id = ? ORDER BY like_count + comment_count DESC, posts.id DESC', (g.user['id'],)).fetchall()
        stats = {'posts': len(posts), 'published': sum(p['published'] for p in posts),
                 'likes': sum(p['like_count'] for p in posts), 'comments': sum(p['comment_count'] for p in posts)}
        return render_template('analytics.html', posts=posts, stats=stats)

    with app.app_context():
        init_db()
    return app


if __name__ == '__main__':
    create_app().run()
