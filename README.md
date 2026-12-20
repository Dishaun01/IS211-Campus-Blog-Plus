# Campus Blog — IS211 Course Project

## Project overview
Campus Blog is a small Flask web application that lets authors publish and manage blog posts. The home page displays published posts in reverse chronological order. A visitor can read posts, open their permanent links, and view posts in a selected category. Authors can log in and use a private dashboard to create, edit, delete, publish or unpublish their own posts. I chose the blogging option because it combines the Flask routing, templates, sessions, and relational database concepts covered in IS211.

## Database model
The application uses SQLite. The `users` table stores usernames and hashed passwords. The `posts` table stores the title, HTML content, author ID, category ID, publication status and publication date. The `categories` table stores category names and their owners. One user can have multiple posts and categories; a category can contain multiple posts. Foreign keys connect the tables. The application uses parameterized SQL queries and checks post ownership before changes. Basic HTML formatting is allowed, while executable markup and HTML attributes are not rendered.

## Running locally
1. Clone or download the repository and open its folder in a terminal.
2. Install Python 3 and run `python -m pip install -r requirements.txt`.
3. Run `python app.py`.
4. Open http://127.0.0.1:5000/ in a browser.

The SQLite database is created automatically in the `instance` folder the first time the app runs. No separate database server is required. The blog starts with no posts. Two sample accounts are created automatically so the instructor can test multiple users without a registration workflow.

| Username | Password |
| --- | --- |
| student | student123 |
| guest | guest123 |

These are local demonstration accounts, not production credentials. Do not deploy this application publicly with these credentials unchanged. The session secret is generated at startup unless the `BLOG_SECRET_KEY` environment variable is set. The local database and environment files are excluded from Git.

## Features and testing
The dashboard provides the required create, edit and delete functionality. The four extra-credit features are multiple users, stable post permalinks, unpublishing/republishing posts, and user-defined categories with filtered public views. The application uses POST forms for changes and includes CSRF tokens. To run the automated tests, use `python -m unittest discover -s tests -v` after installing Flask. To test manually, log in as `student`, create a category and a post, edit it, unpublish it, republish it, and delete it. Log in as `guest` to confirm that the other author's posts cannot be edited from the guest account.

## Campus Blog+ extensions
The upgraded version adds basic registration, user-editable public profiles, full-text keyword search using SQL LIKE, likes, comments, private bookmarks and draft creation. The original feed remains reverse chronological, and unpublishing a post hides it from the feed, searches, category pages, profile pages and saved-post lists. Users can remove their own comments, and post owners can moderate comments on their posts.

The additional database tables are `profiles` (one-to-one with users), `likes` and `bookmarks` (many-to-many user/post relationships with unique composite keys), and `comments` (many-to-one with users and posts). Deleting a post cascades to its likes, bookmarks and comments. The `student` sample account has premium demo access; `guest` and registered users are basic accounts. Premium features include a creator badge, a private author-only engagement analytics page and a persistent dark theme. Premium permissions are checked on the server. No payment or subscription integration is included; the membership page explains the simulation.

### Try the upgraded features
1. Sign in as `student`, open Categories and create a category, then publish a post. Try saving another post as a draft and publishing it later.
2. Sign out, then sign in as `guest`. Find the published post, like it, add a comment and save it. Open Saved to see the bookmark.
3. Sign in as `student` again and visit Dashboard → Analytics to see the engagement counts. Open Settings to change your display name, biography and dark theme.
4. Visit Premium to compare the two demo tiers. The premium account is preconfigured for the demonstration, not purchased.

The application is intended to run locally for the course. It is not production-ready; in particular, the demo credentials must be removed before any public deployment. The database is local and is not included in the Git repository.
