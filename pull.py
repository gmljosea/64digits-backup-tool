"""
Script for downloading a 64digits user's entire blog and file manager.

Run it and it asks for your username and password. Or, to skip the prompt,
write a credentials.json file next to this script with the following contents:

{
    "username": "your username",
    "password": "your password"
}

This creates, inside the output directory (the current directory by default):

- blogs/        one .html file per blog post (plus one per extra page of
                comments), numbered from the oldest post, with the file's
                timestamp set to the post date.
- blogs.json    every post as structured data, including all its comments and
                their nested replies.
- files/        a copy of everything in the file manager, keeping its folders,
                with timestamps set to the server's "Modified" date.

The script only ever reads (GET requests); it never submits any of the edit,
rename or delete forms the site shows to a logged-in owner.
"""
import argparse
import datetime
import getpass
import json
import os
import re
import sys
import time
from urllib.parse import parse_qs, urljoin, urlparse

import pyquery
import requests

BASE = "https://www.64digits.com"
DELAY = 0.3  # seconds between requests, to be gentle with the server

MONTHS = {
    "jan": 1, "feb": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "aug": 8, "sept": 9, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


class LoginError(Exception):
    pass


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def fs_path(path):
    """Absolute path that also works past Windows' 260-character limit."""
    path = os.path.abspath(path)
    if os.name == "nt" and not path.startswith("\\\\?\\"):
        path = "\\\\?\\" + path
    return path


def safe_name(name, max_len=80):
    """Turn a title or file name into something every OS accepts."""
    name = re.sub(r'[/\\?%*:|"<>\x00-\x1f]', "_", name).strip().rstrip(".")
    return (name[:max_len].rstrip(" .") or "untitled")


def parse_site_date(text):
    """Parse Django's default date formats as shown on 64digits.

    Examples: "Aug. 10, 2026, 11:57 a.m.", "April 3, 2006, 8 p.m.",
    "Sept. 1, 2007, noon", "Oct. 20, 2007" (date only).
    Returns a naive datetime (server time zone), or None if unrecognised.
    """
    m = re.match(
        r"\s*([A-Za-z]+)\.? (\d{1,2}), (\d{4})"
        r"(?:, (?:(noon|midnight)|(\d{1,2})(?::(\d{2}))? ([ap])\.m\.))?",
        text,
    )
    if not m:
        return None
    month = MONTHS.get(m.group(1).lower())
    if not month:
        return None
    day, year = int(m.group(2)), int(m.group(3))
    hour = minute = 0
    if m.group(4) == "noon":
        hour = 12
    elif m.group(5):
        hour = int(m.group(5)) % 12 + (12 if m.group(7) == "p" else 0)
        minute = int(m.group(6) or 0)
    return datetime.datetime(year, month, day, hour, minute)


RELATIVE_UNITS = {
    "year": 365.25, "month": 30.44, "week": 7, "day": 1,
    "hour": 1 / 24, "minute": 1 / 1440,
}


def approx_from_relative(text, now):
    """'9 years, 3 months ago' -> approximate date, as the site gives no exact one."""
    days = 0.0
    for n, unit in re.findall(r"(\d+)\s+(year|month|week|day|hour|minute)s?", text):
        days += int(n) * RELATIVE_UNITS[unit]
    if not days and "ago" not in text:
        return None
    return (now - datetime.timedelta(days=days)).date().isoformat()


def set_mtime(path, dt):
    if dt is None:
        return
    try:
        ts = dt.timestamp()
        os.utime(path, times=(ts, ts))
    except (OverflowError, OSError, ValueError):
        pass


# --------------------------------------------------------------------------
# Session
# --------------------------------------------------------------------------

class Site:
    def __init__(self, username, password):
        self.username = username
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "64digits-backup-tool"
        self._login(password)

    def get(self, url, **kw):
        time.sleep(DELAY)
        for attempt in range(3):
            try:
                r = self.s.get(urljoin(BASE, url), timeout=60, **kw)
                if r.status_code < 500:
                    return r
            except requests.RequestException as e:
                if attempt == 2:
                    raise
                print("  retrying after error:", e)
            time.sleep(3 * (attempt + 1))
        return r

    def _login(self, password):
        page = self.get("/login")
        token = pyquery.PyQuery(page.text)("input[name=csrfmiddlewaretoken]").attr("value")
        r = self.s.post(
            BASE + "/login",
            data={"csrfmiddlewaretoken": token, "username": self.username,
                  "password": password, "next": ""},
            headers={"Referer": BASE + "/login"},
            timeout=60,
        )
        pq = pyquery.PyQuery(r.text)
        if pq("#id_password") or not pq('a[href="/logout"]'):
            raise LoginError(
                "Login failed. Check your username and password."
            )


# --------------------------------------------------------------------------
# Blogs
# --------------------------------------------------------------------------

def list_post_urls(site):
    """All post URLs from the blog listing, newest first."""
    user = site.username
    urls, page = [], 1
    while True:
        path = f"/user/{user}" if page == 1 else f"/user/{user}/page/{page}"
        print("Listing page", page)
        pq = pyquery.PyQuery(site.get(path).text)
        found = [a.get("href") for a in pq(".post-listing h3 a")]
        if not found:
            break
        urls += [u for u in found if u not in urls]
        pages = [int(n) for n in re.findall(
            rf'href="/user/{re.escape(user)}/page/(\d+)"', pq.outer_html() or "")]
        if not pages or page >= max(pages):
            break
        page += 1
    return urls


def parse_comments(container, now):
    """Parse a .comments / .comment-replies element into a list of dicts."""
    comments, info = [], None
    for el in container.iterchildren():
        classes = (el.get("class") or "").split()
        if "comment-info" in classes:
            info = el
        elif "comment" in classes:
            body = el.find("div")  # <div id="comment-NNN">
            cid = (body.get("id") or "").replace("comment-", "") if body is not None else None
            author = date_text = None
            if info is not None:
                q = pyquery.PyQuery(info)
                author = q(".p-2 span a").text() or q(".p-2 span").text() or None
                date_text = q("small").text().replace("\xa0", " ").strip() or None
            q = pyquery.PyQuery(body if body is not None else el)
            entry = q(".comment-entry").eq(0)
            replies_el = q(".comment-replies").eq(0)
            comments.append({
                "id": cid,
                "author": author,
                "date_relative": date_text,
                "date_approx": approx_from_relative(date_text, now) if date_text else None,
                "content": entry.children(".bbcode").html() if entry else None,
                "replies": parse_comments(replies_el[0], now) if replies_el else [],
            })
            info = None
    return comments


def count_comments(comments):
    return sum(1 + count_comments(c["replies"]) for c in comments)


def backup_post(site, url, number, out_dir, now):
    post_id = re.search(r"/post/(\d+)", url).group(1)
    r = site.get(url)
    pq = pyquery.PyQuery(r.text)

    title = pq("main h2").eq(0).text().strip()
    byline = pq("main .mb-1 .text-muted").eq(0).text()
    m = re.search(r" on (.+)$", byline.strip())
    date = parse_site_date(m.group(1)) if m else None
    visibility = pq("main .mb-1 .text-info").eq(0).text().strip() or "Public"
    content = pq(".post-content .bbcode").eq(0).html()

    pages = [(1, r.text)]
    comments = parse_comments(pq(".comments")[0], now) if pq(".comments") else []
    extra = sorted({int(n) for n in re.findall(rf'/post/{post_id}/page/(\d+)"', r.text)})
    last = max(extra) if extra else 1
    for n in range(2, last + 1):
        print(f"  comments page {n}/{last}")
        rp = site.get(f"{url}/page/{n}")
        pages.append((n, rp.text))
        cq = pyquery.PyQuery(rp.text)
        if cq(".comments"):
            comments += parse_comments(cq(".comments")[0], now)

    base = "%04d %s" % (number, safe_name(title))
    for n, html in pages:
        name = base + (".html" if n == 1 else f" (comments page {n}).html")
        path = fs_path(os.path.join(out_dir, "blogs", name))
        with open(path, "w", encoding="utf-8-sig") as f:
            f.write(html)
        set_mtime(path, date)

    return {
        "id": post_id,
        "url": urljoin(BASE, url),
        "title": title,
        "date": date.isoformat() if date else None,
        "date_text": m.group(1) if m else None,
        "visibility": visibility,
        "content": content,
        "comment_count": count_comments(comments),
        "comments": comments,
    }


def pull_blogs(site, out_dir, limit=None):
    os.makedirs(fs_path(os.path.join(out_dir, "blogs")), exist_ok=True)
    urls = list_post_urls(site)
    if limit:
        urls = urls[:limit]
    total = len(urls)
    print("Backing up %d blogs" % total)
    now = datetime.datetime.now()
    blogs = []
    for i, url in enumerate(urls):
        print(f"[{i + 1}/{total}] {url}")
        blogs.append(backup_post(site, url, total - i, out_dir, now))
    blogs.reverse()  # oldest first
    with open(fs_path(os.path.join(out_dir, "blogs.json")), "w", encoding="utf-8") as f:
        json.dump({"user": site.username, "backed_up_at": now.isoformat(timespec="seconds"),
                   "blogs": blogs}, f, indent=2, ensure_ascii=False)
    print("Saved %d blogs with %d comments" %
          (len(blogs), sum(b["comment_count"] for b in blogs)))


# --------------------------------------------------------------------------
# File manager
# --------------------------------------------------------------------------

def backup_filemanager(site, out_dir, folder="", seen=None):
    seen = seen if seen is not None else set()
    if folder in seen:
        return 0
    seen.add(folder)
    print("Listing file manager folder", repr(folder or "/"))
    r = site.get("/filemanager", params={"folder": folder} if folder else None)
    pq = pyquery.PyQuery(r.text)
    local_dir = os.path.join(out_dir, "files", *[safe_name(p) for p in folder.split("/") if p])
    os.makedirs(fs_path(local_dir), exist_ok=True)

    count = 0
    for row in pq("main table tbody tr"):
        if "collapse" in (row.get("class") or ""):
            continue  # hidden row with the rename/delete forms
        cells = row.findall("td")
        if len(cells) < 5:
            continue
        link = cells[1].find(".//a")
        if link is None:
            continue
        href = link.get("href") or ""
        if href.startswith("/filemanager"):
            sub = parse_qs(urlparse(href).query).get("folder", [""])[0]
            count += backup_filemanager(site, out_dir, sub, seen)
            continue
        name = safe_name(link.text_content().strip() or href.rsplit("/", 1)[-1], 150)
        modified = parse_site_date(cells[4].text_content().strip())
        path = fs_path(os.path.join(local_dir, name))
        print("Backing up file", href)
        resp = site.get(href)
        if resp.status_code != 200:
            print("  ! failed with HTTP", resp.status_code)
            continue
        with open(path, "wb") as f:
            f.write(resp.content)
        set_mtime(path, modified)
        count += 1
    return count


# --------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Backup 64Digits user blogs and files.")
    parser.add_argument("-s", "--skip-files", action="store_true", help="don't backup file manager contents")
    parser.add_argument("-sb", "--skip-blogs", action="store_true", help="don't backup blogs")
    parser.add_argument("-o", "--output", default=".", help="directory to write the backup to (default: current directory)")
    parser.add_argument("-c", "--credentials", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "credentials.json"),
                        help="path to credentials.json (default: next to this script)")
    parser.add_argument("--limit", type=int, help="only back up the N newest posts (for testing)")
    args = parser.parse_args()

    if os.path.exists(args.credentials):
        with open(args.credentials, encoding="utf-8") as f:
            creds = json.load(f)
    else:
        print("No credentials.json found, so asking instead (nothing is saved).")
        creds = {"username": input("64Digits username: ").strip(),
                 "password": getpass.getpass("64Digits password: ")}
    try:
        site = Site(creds["username"], creds["password"])
    except LoginError as e:
        sys.exit(str(e))
    print("Logged in as", site.username)

    os.makedirs(fs_path(args.output), exist_ok=True)
    if not args.skip_blogs:
        pull_blogs(site, args.output, args.limit)
    if not args.skip_files:
        n = backup_filemanager(site, args.output)
        print("Saved %d files" % n)
    print("Backup written to", os.path.abspath(args.output))


if __name__ == "__main__":
    main()
