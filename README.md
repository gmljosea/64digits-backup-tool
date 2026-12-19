# 64Digits Backup Tool

Back up your entire [64Digits](https://www.64digits.com) blog and file manager
to your own computer, before the site goes away for good.

> Someday this website will go down and never come back, don't let your blogs
> get lost to the void. They're like a photo album, but in text form.
>
> — me, on 64Digits, May 2018

You get:

- **Every blog post you ever wrote**, including private ones ("Visible to Only Me").
- **Every comment on them**, including replies.
- **Everything in your file manager**, including subfolders.

The output is plain files you can open, search and keep forever.

Rewritten in December 2026 for the current version of the site. The original
2015 version worked with the old PHP site and no longer does.

## What you get

Inside the output folder:

| Path | What it is |
| --- | --- |
| `blogs/` | One `.html` page per post, numbered from your oldest (`0001 Title.html`). Posts with several pages of comments get extra files (`0123 Title (comments page 2).html`). File dates match the post dates. |
| `blogs.json` | All posts and comments as structured data (see below). Handy for searching, scripting or feeding into other tools. |
| `files/` | Your file manager, folders included. File dates match the "Modified" date on the site. |

## How to use it

### 1. Install Python

You need Python 3.8 or newer. On Windows, get it from
[python.org](https://www.python.org/downloads/) and tick **"Add Python to PATH"**
during install. On macOS and Linux you probably already have it (`python3 --version`).

### 2. Download this tool

Click **Code → Download ZIP** on this page and unzip it. Or, with git:

    git clone https://github.com/gmljosea/64digits-backup-tool.git

### 3. Install the two libraries it needs

Open a terminal in the tool's folder and run:

    pip install -r requirements.txt

(Use `pip3` on macOS and Linux if `pip` isn't found.)

### 4. Run it

    python pull.py -o my-64digits-backup

It asks for your 64Digits username and password, then gets to work. A big blog
takes a few minutes: it waits a little between requests to be gentle with the
server. When it's done, everything is in the `my-64digits-backup` folder.

**Want to try it first?** Back up just your 5 newest posts:

    python pull.py --limit 5 --skip-files -o test-backup

### Options

| Option | What it does |
| --- | --- |
| `-o DIR`, `--output DIR` | Where to write the backup (default: the current folder) |
| `-s`, `--skip-files` | Don't back up the file manager |
| `-sb`, `--skip-blogs` | Don't back up blogs |
| `-c FILE`, `--credentials FILE` | Read the username and password from a JSON file instead of asking |
| `--limit N` | Only back up your N newest posts (for testing) |

To avoid typing your password each time, copy `credentials.example.json` to
`credentials.json` and fill it in. That file is ignored by git, so it won't end
up in a commit by accident.

## Is it safe?

- **It only reads.** After logging in, the script only downloads pages and
  files. It never submits any of the edit, rename or delete forms the site shows
  you on your own posts and files.
- **Your password only goes to 64Digits.** It's used to log in to
  www.64digits.com and nowhere else, and it's never saved unless you create
  `credentials.json` yourself.
- **It's one short Python file** ([`pull.py`](pull.py)), so you can read
  exactly what it does.

## The `blogs.json` format

Posts are listed oldest first:

```json
{
  "user": "YourName",
  "backed_up_at": "2026-12-19T12:00:00",
  "blogs": [
    {
      "id": "123456",
      "url": "https://www.64digits.com/user/YourName/post/123456",
      "title": "My first post",
      "date": "2026-01-15T12:30:00",
      "date_text": "Jan. 15, 2026, 12:30 p.m.",
      "visibility": "Public",
      "content": "<p>The post, as HTML</p>",
      "comment_count": 1,
      "comments": [
        {
          "id": "654321",
          "author": "SomeUser",
          "date_relative": "11 months ago",
          "date_approx": "2026-01-17",
          "content": "<p>The comment, as HTML</p>",
          "replies": []
        }
      ]
    }
  ]
}
```

- `visibility` is `"Public"` or whatever the site shows for restricted posts,
  such as `"Visible to Only Me"`.
- The site only shows comment dates as relative text ("9 years ago"), so
  `date_approx` is an estimate worked out from that text and the time of the
  backup. For old comments it can be off by a few weeks.
- `replies` holds nested replies in the same shape.

## Troubleshooting

- **"Login failed"**: double-check your username and password by logging in on
  the website.
- **`ModuleNotFoundError: No module named 'requests'` (or `pyquery`)**: run
  `pip install -r requirements.txt` again, using the same Python you run the
  script with (`python -m pip install -r requirements.txt` makes sure of that).
- **`ImportError: DLL load failed` on Windows**: this happens when the folder
  path is very long. Move the tool to a shorter path, like `C:\64digits`.
- **Something else broke**: the site's layout may have changed. Open an issue
  with the error message.

## History

Written in 2015, with
contributions from [F1ak3r](https://github.com/F1ak3r) (numbered HTML pages and
`--skip-files`). Rewritten in 2026 for the new site.
