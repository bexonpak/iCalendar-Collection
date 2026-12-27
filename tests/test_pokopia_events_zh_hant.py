import importlib.util
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

from icalendar import Calendar

SCRIPT = Path(__file__).resolve().parents[1] / 'pokemon/pokopia/generate_events_zh_hant_ics.py'
SPEC = importlib.util.spec_from_file_location('pokopia_events', SCRIPT)
generator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(generator)

LISTING = '''<a href="/zh/events/delibirds-gift-swap">
<h3>信使鳥禮物活動</h3><p>禮盒兌換</p>
<time>2026-12-11 ~ 2027-01-10</time></a>'''

DETAIL = '''<h2>兩階段活動時間</h2>
<table><thead><tr><th>階段</th><th>主機當地時間</th></tr></thead>
<tbody><tr><td>前半段</td><td>2026-12-11 05:00 → 2026-12-26 04:59</td></tr>
<tr><td>後半段</td><td>2026-12-26 05:00 → 2027-01-10 04:59</td></tr></tbody></table>
<h2>兌換清單與預算 · 前半段</h2>
<table><thead><tr><th>物品</th><th>數量</th><th>白色禮盒</th></tr></thead>
<tbody>
<tr><td><a href="/item/sleigh">Sleigh</a></td><td>1</td><td>5</td></tr>
<tr><td>Ornamental Stantler</td><td>1</td><td>10</td></tr>
<tr><td>Festive wall decoration</td><td>10</td><td>5</td></tr>
</tbody></table>'''


class DetailRowsTests(unittest.TestCase):
    def test_quantity_and_cost_are_distinct(self):
        rows = dict(generator.parse_detail_rows(DETAIL))
        self.assertEqual(rows['Sleigh'], '前半段 · 數量：1，白色禮盒：5')
        self.assertEqual(rows['Ornamental Stantler'], '前半段 · 數量：1，白色禮盒：10')
        self.assertEqual(rows['Festive wall decoration'], '前半段 · 數量：10，白色禮盒：5')
        self.assertEqual(rows['前半段'], '2026-12-11 05:00 → 2026-12-26 04:59')
        self.assertNotIn('物品', rows)

    def test_table_headers_do_not_leak_and_empty_columns_keep_positions(self):
        detail = DETAIL + '''<h2>其他資料</h2><table>
        <tr><th>道具</th><th>價格</th><th>棲息地必需</th><th>備註</th></tr>
        <tr><td>油燈</td><td>2</td><td></td><td>A &amp; B</td></tr></table>
        <table><tr><td>未命名</td><td>1</td><td>7</td></tr></table>
        <table><tr><td>日期</td><td>2026年4月1日</td></tr></table>'''
        rows = dict(generator.parse_detail_rows(detail))
        self.assertEqual(rows['油燈'], '價格：2，備註：A & B')
        self.assertEqual(rows['未命名'], '欄位 2：1，欄位 3：7')
        self.assertEqual(rows['日期'], '2026年4月1日')
        self.assertEqual(generator.resolve_event_time([('日期', rows['日期'])], None, None)[:2],
                         (date(2026, 4, 1), date(2026, 4, 2)))

    def test_apple_exchange_quantity_and_cost(self):
        rows = generator.parse_detail_rows('''<table><tr><th>獎勵</th><th>每次取得</th><th>蘋果消耗</th></tr>
        <tr><td>Syrupy Apple seeds</td><td>5</td><td>5</td></tr></table>''')
        self.assertEqual(rows, [('Syrupy Apple seeds', '每次取得：5，蘋果消耗：5')])

    def test_both_ics_descriptions_and_repeat_generation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(generator, 'fetch',
                side_effect=lambda url: LISTING if url == generator.LIST_URL else DETAIL):
            import os
            original = os.getcwd()
            try:
                os.chdir(tmp)
                generator.main()
                output = Path('calendar/pokopia_events_zh_hant.ics')
                first = output.read_bytes()
                event = Calendar.from_ical(first).walk('VEVENT')[0]
                self.assertEqual(str(event['UID']), generator.event_uid('delibirds-gift-swap'))
                self.assertEqual(event.decoded('DTSTART'), date(2026, 12, 11))
                self.assertEqual(event.decoded('DTEND'), date(2027, 1, 11))
                for key in ('DESCRIPTION', 'X-ALT-DESC'):
                    self.assertIn('數量：1，白色禮盒：5', str(event[key]))
                    self.assertIn('數量：10，白色禮盒：5', str(event[key]))
                    self.assertNotIn('Sleigh：15', str(event[key]))
                # A different clock must not change an unchanged event's timestamp.
                class Later(datetime):
                    @classmethod
                    def now(cls, tz=None):
                        return datetime(2030, 1, 1, tzinfo=timezone.utc)
                with patch.object(generator, 'datetime', Later):
                    generator.main()
                self.assertEqual(first, output.read_bytes())
            finally:
                os.chdir(original)


if __name__ == '__main__':
    unittest.main()
