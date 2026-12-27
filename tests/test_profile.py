import sys
import unittest
from unittest.mock import patch
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import sources
import refresh
import chart

NOW = date(2026, 12, 27)
PREV = dict(as_of='2026-12-26', reports=137, points=2400, rank=143, days={'2026-01-01':1})
HEAD = '''<h1>Noobosaurus</h1><script>Reports 0</script>
<div>Reports <strong>138</strong></div><div>Points <b>2 435</b></div><div>Rank <span>#142</span></div>'''
BLOG = '''<a href="/articles/tada-list"><h3>The list</h3><span>8 min</span><span>10 mars 2026</span></a>
<a href="/articles/cve-2026-3840-kedro-path-traversal"><h3>Kedro</h3><span>7 mai 2026</span></a>
<a href="/articles/idor-partie-1"><h3>Part one</h3><span>7 févr. 2026</span></a>
<a href="https://invalid.example/articles/fake"><h3>Not from the blog</h3><span>7 août 2026</span></a>'''


def page(days, num=0):
    rows = ''.join(f'<tr><td>{s}</td><td>ignored</td></tr>' for s in days)
    link = f'<a id="pagination-next" href="/hunters/noobosaurus?page={num}">Next</a>' if num else ''
    return f'{HEAD}<table><thead><tr><th>Date</th></tr></thead><tbody>{rows}</tbody></table>{link}'


def get(url):
    return {sources.PROFILE:page(['Fri, 25 Dec 2026', 'Thu, 17 Dec 2026'], 2),
            sources.PROFILE+'?page=2':page(['Thu, 17 Dec 2026', 'Thu, 1 Jan 2026'], 3),
            sources.PROFILE+'?page=3':page(['Wed, 31 Dec 2025']),
            sources.BLOG:BLOG}[url]


class Profile(unittest.TestCase):
    def test_js_only_index(self):
        with patch.dict('os.environ', PROFILE_RENDER_JS='1'), patch.object(
                sources, 'render_public_page', return_value=BLOG) as render:
            self.assertEqual(sources.document(sources.BLOG, '<main></main><script></script>'), BLOG)
            self.assertEqual(sources.document(sources.BLOG, BLOG+'<script></script>'), BLOG+'<script></script>')
            blocked = '<div>Access denied</div><script></script>'
            self.assertEqual(sources.document(sources.PROFILE, blocked), blocked)
            render.assert_called_once_with(sources.BLOG)

    def test_fresh_post_preserves_existing_cve(self):
        newer = [dict(slug='new-'+str(i), date='2026-10-10', title='New article '+str(i)) for i in range(5)]
        output = refresh.writing(newer, {})
        self.assertIn('CVE-2026-3840',output)
        self.assertIn('new-0/',output)
        self.assertNotIn('new-4/',output)

    def test_rollup(self):
        new = sources.yeswehack(PREV, NOW, get, lambda s:None)
        self.assertEqual(list(new.values())[:4], ['2026-12-27', 138, 2435, 142])
        self.assertEqual(new['days'], {'2026-01-01':1, '2026-12-17':2, '2026-12-25':1})
        self.assertEqual(sources.yeswehack(new, date(2026,12,28), get, lambda s:None), new)

    def test_rollover(self):
        new = sources.yeswehack(PREV, date(2027,1,1), get, lambda s:None)
        self.assertEqual(new['days'], {})
        self.assertEqual(new['as_of'], '2027-01-01')
        self.assertEqual(new['reports'], 138)

    def test_incomplete_pagination(self):
        with self.assertRaises(ValueError):
            sources.yeswehack(PREV, NOW, lambda _:page(['7 Apr 2026']))

    def test_incremental_preserves_older_dates(self):
        new = sources.yeswehack(PREV, date(2026,12,28), lambda _:page(['17 Dec 2026', '7 Apr 2026']))
        self.assertEqual(new['days'], {'2026-01-01':1, '2026-12-17':1})

    def test_both_fail(self):
        stats, posts, errors = refresh.synchronize(PREV, [], NOW, False, lambda _:'<html></html>')
        self.assertEqual((stats,posts,len(errors)), (PREV,[],2))

    def test_independent_refresh(self):
        stats, posts, errors = refresh.synchronize(PREV, [], NOW, False, lambda _:BLOG)
        self.assertEqual((stats, len(posts), len(errors)), (PREV,3,1))
        self.assertEqual([p['date'] for p in posts], ['2026-05-07','2026-03-10','2026-02-07'])
        old = [dict(date='2026-10-10', title='Newer post', slug='new')]
        new, posts, errors = refresh.synchronize(PREV, old, NOW, False, get, lambda s:None)
        self.assertEqual((new['rank'], posts, len(errors)), (142,old,1))

    def test_dates(self):
        self.assertEqual(sources.stamp('1er août 2026'), date(2026,8,1))
        self.assertEqual(sources.stamp('2026-12-25T02:05:00Z'), date(2026,12,25))

    def test_untrusted_markup(self):
        text = refresh.writing([dict(title='[link](a) <b>hello</b>',slug='new',date='2026-01-01')], {})
        self.assertNotIn('<b>',text)
        self.assertNotIn('[link](a)',text)
        with self.assertRaises(ValueError):
            refresh.writing([dict(title='X',slug='o)/',date='2026-02-02')], {})

    def test_preserved_markdown(self):
        old = 'leading\n<!-- BEGIN TEST -->\noriginal\n<!-- END TEST -->\ntrailing'
        result = refresh.section(old,'TEST','replacement')
        self.assertTrue(result.startswith('leading') and result.endswith('trailing'))
        self.assertNotIn('original',result)
        with self.assertRaises(ValueError):
            refresh.section(old+old,'TEST','no')

    def test_svg_coverage(self):
        for theme in ('light', 'dark'):
            for mobile in (False, True):
                for stamp, n in [('2028-12-31',366), ('2028-02-29',60), ('2026-12-27',361)]:
                    svg = ET.fromstring(chart.calendar(dict(PREV,as_of=stamp,days={}), theme, mobile))
                    cells = svg.findall('.//*[@data-day]')
                    self.assertEqual(len(set(c.get('data-day') for c in cells)), n)
                    for c in cells:
                        self.assertLessEqual(float(c.get('x'))+float(c.get('width')), int(svg.get('width')))
                        self.assertLessEqual(float(c.get('y'))+float(c.get('height')), int(svg.get('height')))


if __name__ == '__main__':
    unittest.main()
