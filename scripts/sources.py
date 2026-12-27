"""Read the public profile and article index. Persist only dates, aggregate counters and bylines."""
from collections import Counter
from datetime import date, timedelta
from html.parser import HTMLParser
import os
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
from urllib.parse import urljoin, urlsplit, parse_qs
from urllib.request import build_opener, HTTPRedirectHandler, Request

PROFILE = 'https://yeswehack.com/hunters/noobosaurus'
BLOG = 'https://nooblogaurus.online/articles/'
MONTHS = ('jan janv janvier january', 'feb fev fevr fevrier february', 'mar mars march',
          'apr avr avril april', 'may mai', 'jun juin june', 'jul juil juill juillet july',
          'aug aout august', 'sep sept septembre september', 'oct octobre october',
          'nov novembre november', 'dec decembre december')
MONTH = {s: i for i, words in enumerate(MONTHS, 1) for s in words.split()}
DATE = re.compile(r'\b(\d{1,2})(?:er)?\s+([a-z]+)\.?\s+(\d{4})\b')
SLUG = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,149}')
LIMIT = 4 * 1024 * 1024


class PublicRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urlsplit(req.full_url), urlsplit(newurl)
        if new.scheme != 'https' or new.netloc != old.netloc or new.path.rstrip('/') != old.path.rstrip('/'):
            raise ValueError('Unexpected public page redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def render_public_page(url):
    """Use a fresh, unsigned browser profile if a public page needs JavaScript."""
    chrome = shutil.which('google-chrome') or shutil.which('chromium')
    if not chrome:
        raise RuntimeError('No browser available')
    with tempfile.TemporaryDirectory() as home:
        args = [chrome, '--headless', '--no-first-run', '--no-default-browser-check',
                '--lang=en-US', '--user-data-dir=' + home + '/profile',
                '--virtual-time-budget=6500', '--dump-dom', url]
        data = subprocess.run(args, cwd=home, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              check=True, timeout=35, env={'HOME':home, 'LANG':'C.UTF-8',
                              'PATH':os.environ.get('PATH', os.defpath)}).stdout
        if not data or len(data) > LIMIT:
            raise ValueError('Unexpected rendered page size')
        return data.decode('utf-8')


def document(url, source):
    if os.getenv('PROFILE_RENDER_JS') == '1' and '<script' in source.lower():
        page = PublicPage(source)
        missing = not page.articles if url == BLOG else not page.rows
        if missing and not re.search(r'access denied|captcha|rate limit|verify you are human', clean(page.text), re.I):
            return render_public_page(url)
    return source


def fetch(url):
    if url not in (BLOG, PROFILE) and not re.fullmatch(re.escape(PROFILE) + r'\?page=\d{1,3}', url):
        raise ValueError('Unknown source')
    req = Request(url, headers={'User-Agent': 'Noobosaurus-profile/1.0 (+https://github.com/noobosaurus-r3x)',
                                'Accept': 'text/html', 'Accept-Language': 'en,fr;q=0.8',
                                'Accept-Encoding': 'identity'})
    with build_opener(PublicRedirects()).open(req, timeout=25) as response:
        if response.status != 200 or response.headers.get_content_type() != 'text/html':
            raise ValueError('Expected a public HTML page')
        body = response.read(LIMIT+1)
        if len(body) > LIMIT:
            raise ValueError('Unexpected page size')
    return document(url, body.decode('utf-8'))


def clean(parts):
    return ' '.join(' '.join(parts).split())


def stamp(value):
    ascii_value = unicodedata.normalize('NFKD', value.lower()).encode('ascii', 'ignore').decode()
    for day, name, year in DATE.findall(ascii_value):
        if name in MONTH:
            return date(int(year), MONTH[name], int(day))
    iso = re.search(r'\b(\d{4}-\d{2}-\d{2})(?:T|t|\b)', value)
    if iso:
        return date.fromisoformat(iso.group(1))
    raise ValueError('Unrecognized date')


class PublicPage(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.text, self.rows, self.articles, self.pages = [], [], [], set()
        self.skip = 0
        self.cell = self.row = self.anchor = None
        self.in_title = False
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'template', 'noscript', 'svg'):
            self.skip += 1
        if self.skip:
            return
        attrs = dict(attrs)
        if tag == 'tr':
            self.row = []
        if tag == 'td' and self.row is not None:
            self.cell = []
        if tag == 'a' and attrs.get('href'):
            href = attrs['href']
            target = urlsplit(urljoin(PROFILE, href))
            if target.netloc == 'yeswehack.com' and target.path.rstrip('/') == '/hunters/noobosaurus':
                page = parse_qs(target.query).get('page', [''])[0]
                if re.fullmatch(r'[1-9]\d{0,2}', page):
                    self.pages.add(int(page))
            target = urlsplit(urljoin(BLOG, href))
            slug = target.path.rstrip('/').removeprefix('/articles/')
            if (target.scheme == 'https' and target.netloc == 'nooblogaurus.online'
                    and target.path.startswith('/articles/') and SLUG.fullmatch(slug)):
                self.anchor = {'slug': slug, 'text': [], 'title': [], 'datetime': ''}
        if self.anchor is not None:
            if tag in ('h2', 'h3', 'h4'):
                self.in_title = True
            if tag == 'time':
                self.anchor['datetime'] = attrs.get('datetime', '')
            if tag == 'span':
                self.anchor['text'].append('|')

    def handle_data(self, data):
        if self.skip:
            return
        self.text.append(data)
        if self.cell is not None:
            self.cell.append(data)
        if self.anchor is not None:
            self.anchor['text'].append(data)
            if self.in_title:
                self.anchor['title'].append(data)

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'template', 'noscript', 'svg'):
            self.skip = max(0, self.skip-1)
        if self.skip:
            return
        if tag == 'td' and self.cell is not None:
            self.row.append(clean(self.cell))
            self.cell = None
        if tag == 'tr' and self.row is not None:
            if self.row:
                self.rows.append(self.row[0])
            self.row = self.cell = None
        if tag in ('h2', 'h3', 'h4'):
            self.in_title = False
        if tag == 'a' and self.anchor:
            if self.anchor['title']:
                self.articles.append(self.anchor)
            self.anchor = None
            self.in_title = False


def counters(page):
    text = clean(page.text)
    if 'noobosaurus' not in text.lower():
        raise ValueError('Missing profile name')
    stats = {}
    for key in ('reports', 'points', 'rank'):
        match = re.search(r'\b'+key+r'\s*:?\s*#?\s*(\d{1,3}(?:[ ,]\d{3})+|\d+)(?![\d.,])', text, re.I)
        if not match:
            raise ValueError('Missing profile counter ' + key)
        value = int(re.sub(r'\D', '', match[1]))
        if not 0 < value < 1000000000:
            raise ValueError('Invalid counter ' + key)
        stats[key] = value
    return stats


def yeswehack(old, today, get=fetch, pause=time.sleep, full=False):
    """Refresh overlapping complete dates. Rebuild the current year each Sunday."""
    previous = date.fromisoformat(old['as_of'])
    if previous > today:
        raise ValueError('Older than saved snapshot')
    start = today.replace(month=1, day=1)
    rebuild = full or today.weekday() == 6 or previous.year != today.year
    cutoff = start if rebuild else max(start, previous-timedelta(days=14))
    dates, stats, count = [], {}, None
    for number in range(1, 101):
        if number > 1:
            pause(1.5)
        page = PublicPage(get(PROFILE if number == 1 else f'{PROFILE}?page={number}'))
        if number == 1:
            stats = counters(page)
            count = len(page.rows)
        if not page.rows:
            raise ValueError('Empty public activity page')
        section = [stamp(s) for s in page.rows]
        if section == dates[-len(section):] and len(set(section)) > 1:
            raise ValueError('Pagination repeated')
        if any(d > today for d in section) or (dates and section[0] > dates[-1]):
            raise ValueError('Invalid date or page order')
        if section != sorted(section, reverse=True):
            raise ValueError('Unexpected activity order')
        dates.extend(section)
        if dates[-1] < cutoff:
            break
        if len(section) != count or number+1 not in page.pages:
            raise ValueError('Could not establish full coverage of the public activity period')
    else:
        raise ValueError('Activity page limit reached')
    values = {k:v for k,v in old['days'].items() if start.isoformat() <= k < cutoff.isoformat()}
    values.update(Counter(d.isoformat() for d in dates if d >= cutoff))
    if previous.year == today.year and old['days'] and len(values) < 0.8*len(old['days']):
        raise ValueError('Unexpectedly large activity drop')
    new = dict(as_of=old['as_of'], **stats, days=dict(sorted(values.items())))
    if new != old or previous.year != today.year:
        new['as_of'] = today.isoformat()
    return new


def articles(today, get=fetch):
    page = PublicPage(get(BLOG))
    posts = {}
    for item in page.articles:
        # Metadata is after the heading and excerpt. Read the last dated span first.
        for value in [item['datetime'], *reversed(clean(item['text']).split('|'))]:
            try:
                day = stamp(value)
                break
            except ValueError:
                continue
        else:
            raise ValueError('An article is missing its publication date')
        title = clean(item['title'])
        if day > today or not 1 <= len(title) <= 300:
            raise ValueError('Unexpected article metadata')
        posts[item['slug']] = dict(slug=item['slug'], date=day.isoformat(), title=title)
    if not posts:
        raise ValueError('No public articles found')
    return sorted(posts.values(), key=lambda p:p['date'], reverse=True)[:12]
