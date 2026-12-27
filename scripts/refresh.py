"""Rebuild only the two managed README regions, data snapshots and four local SVGs."""
import argparse
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import re
import sys
import tempfile
import unicodedata

import chart
import sources

ROOT = Path(__file__).resolve().parents[1]
CVE = 'cve-2026-3840-kedro-path-traversal'
RECORD = '[CVE-2026-3840](https://www.cve.org/CVERecord?id=CVE-2026-3840)'
SERIES = tuple('idor-partie-'+str(i) for i in (1, 2, 3))


def read_json(path):
    return json.loads((ROOT/path).read_text(encoding='utf-8'))


def label(title):
    # Plain text even when the source includes Markdown delimiters or extra line breaks.
    value = ' '.join(title.split())
    value = ''.join(c for c in value if not unicodedata.category(c).startswith('C'))
    return re.sub(r'([\\\[\]()*_~|@!#+])', r'\\\1', escape(value, quote=False)).replace(chr(96), '&#96;')


def writing(posts, titles):
    by_id = {post['slug']:post for post in posts}
    if not all(sources.SLUG.fullmatch(s) for s in by_id):
        raise ValueError('Unexpected article URL')

    def link(slug):
        name = titles.get(slug, by_id[slug]['title'])
        return f'[{label(name)}]({sources.BLOG}{slug}/)'

    rows, seen = [], set()
    for post in posts:
        slug = post['slug']
        if slug in seen:
            continue
        if slug in SERIES and all(s in by_id and by_id[s]['date'] == post['date'] for s in SERIES):
            body = '**IDOR** · ' + ' · '.join(link(s) for s in SERIES)
            seen.update(SERIES)
        elif slug == CVE:
            body = '**'+RECORD+'** · ' + link(slug)
        else:
            body = ('**IDOR** · ' if slug in SERIES else '') + link(slug)
        seen.add(slug)
        rows.append('- ' + chr(96)+chart.short_date(post['date'])+chr(96)+'  ' + body)
        if len(rows) == 4:
            break
    if not rows:
        raise ValueError('Refusing to erase all posts')
    if CVE not in seen:
        rows[:0] = ['**Selected research** · '+RECORD+' · Path traversal in Kedro’s dataset versioning', '']
    rows.extend(['', f'[All articles on Nooblogaurus]({sources.BLOG}) · Written in French'])
    return '\n'.join(rows)


def picture(data):
    return f'''<a href="{sources.PROFILE}">
  <picture>
    <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="./assets/yeswehack-mobile-dark.svg">
    <source media="(max-width: 600px)" srcset="./assets/yeswehack-mobile-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="./assets/yeswehack-dark.svg">
    <img width="100%" src="./assets/yeswehack-light.svg" alt="{chart.summary(data)}">
  </picture>
</a>'''


def section(md, key, content):
    start, stop = f'<!-- BEGIN {key} -->', f'<!-- END {key} -->'
    if md.count(start) != 1 or md.count(stop) != 1 or md.index(stop) < md.index(start):
        raise ValueError('Missing or duplicated README markers for ' + key)
    return md.split(start)[0] + start + '\n\n' + content + '\n\n' + stop + md.split(stop)[1]


def assemble(stats, posts):
    md = (ROOT/'README.md').read_text(encoding='utf-8')
    md = section(md, 'YESWEHACK', picture(stats))
    md = section(md, 'WRITING', writing(posts, read_json('data/titles.json')))
    files = {'README.md':md}
    for theme in ('light', 'dark'):
        for mobile in (False, True):
            path = 'assets/yeswehack-' + ('mobile-' if mobile else '') + theme + '.svg'
            files[path] = chart.calendar(stats, theme, mobile)
    for name, obj in [('yeswehack', stats), ('articles', posts)]:
        files[f'data/{name}.json'] = json.dumps(obj, indent=2, ensure_ascii=False) + '\n'
    return files


def synchronize(stats, posts, today, full=False, get=sources.fetch, pause=sources.time.sleep):
    errors = []
    try:
        stats = sources.yeswehack(stats, today, get=get, pause=pause, full=full)
    except Exception as exc:
        errors.append('YesWeHack: ' + type(exc).__name__ + ' (previous snapshot retained)')
    try:
        fresh = sources.articles(today, get=get)
        if len(fresh) < min(3, len(posts)) or (posts and fresh[0]['date'] < posts[0]['date']):
            raise ValueError('Article index appears incomplete')
        posts = fresh
    except Exception as exc:
        errors.append('Nooblogaurus: ' + type(exc).__name__ + ' (previous snapshot retained)')
    return stats, posts, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Fetch public pages. Default is offline.')
    parser.add_argument('--full', action='store_true', help='Rebuild the year from January 1 with --live.')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--check', action='store_true', help='Fail if generated files differ. No writes.')
    group.add_argument('--dry-run', action='store_true', help='Show changes without writing.')
    args = parser.parse_args()
    stats = read_json('data/yeswehack.json')
    posts = read_json('data/articles.json')
    errors = []
    if args.live:
        stats, posts, errors = synchronize(stats, posts, datetime.now(timezone.utc).date(), args.full)
    output = assemble(stats, posts)
    changed = {k:v for k,v in output.items() if not (ROOT/k).exists() or (ROOT/k).read_bytes() != v.encode()}
    print('Changed files:', ', '.join(changed) or 'none')
    if changed and not (args.check or args.dry_run):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            for path, content in changed.items():
                tmp = Path(folder)/path
                tmp.parent.mkdir(exist_ok=True, parents=True)
                tmp.write_bytes(content.encode('utf-8'))
            for path in changed:
                (ROOT/path).parent.mkdir(exist_ok=True, parents=True)
                (Path(folder)/path).replace(ROOT/path)
    for error in errors:
        print(error, file=sys.stderr)
    return 2 if errors else int(args.check and bool(changed))


if __name__ == '__main__':
    sys.exit(main())
