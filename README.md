## 64Digits Backup Tool

A script for downloading a 64digits user's entire blog (including private
posts and every comment) and file manager.

Updated in December 2026 for the current version of the site.

### Requirements

- Python 3
- requests
- pyquery

Install them with:

    pip install -r requirements.txt

### Usage

Write a credentials.json in the same directory as pull.py with the following contents:

    {
        "username": "your username",
        "password": "your password"
    }

Then run

    python pull.py

Options:

- `-o DIR`, `--output DIR`: where to write the backup (default: current directory)
- `-s`, `--skip-files`: don't back up the file manager
- `-sb`, `--skip-blogs`: don't back up blogs
- `-c FILE`, `--credentials FILE`: use a different credentials file
- `--limit N`: only back up the N newest posts (handy for a quick test)

The script only sends GET requests after logging in. It never submits the
edit, rename or delete forms the site shows you on your own pages.

### Results

- `blogs/`: one .html file per post, numbered from the oldest (`0001 Title.html`).
  Posts with more than one page of comments get extra files
  (`0123 Title (comments page 2).html`). File dates match the post dates.
- `blogs.json`: all posts, oldest first, as structured data:

      {
        "user": "...",
        "backed_up_at": "2026-12-19T12:00:00",
        "blogs": [
          {
            "id": "123456",
            "url": "https://www.64digits.com/user/.../post/123456",
            "title": "...",
            "date": "2026-01-15T12:30:00",
            "date_text": "Jan. 15, 2026, 12:30 p.m.",
            "visibility": "Public" or "Visible to Only Me",
            "content": "<p>...</p>",
            "comment_count": 1,
            "comments": [
              {
                "id": "654321",
                "author": "...",
                "date_relative": "11 months ago",
                "date_approx": "2026-01-17",
                "content": "<p>...</p>",
                "replies": [ ...same shape, nested... ]
              }
            ]
          }
        ]
      }

  The site only shows comment dates as relative text, so `date_approx` is an
  estimate worked out from that text and the time of the backup.
- `files/`: everything in the file manager, keeping its folders. File dates
  match the "Modified" date the site shows.
