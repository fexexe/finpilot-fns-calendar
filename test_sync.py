import unittest
import sync
from datetime import date, timedelta


class TestFNS(unittest.TestCase):
    def test_release(self):
        ref = sync.DATA + 'data-20260122-structure-20140228.xml'
        row = '<tr><td>Гиперссылка (URL) на набор</td><td><a href="' + ref + '"></a></td></tr>'
        self.assertEqual(sync.extract(row), ref)
        with self.assertRaises(ValueError):
            sync.extract(row.replace('data.nalog.ru', 'example.org'))

    def test_group(self):
        part = '<p><strong>Налог:</strong></p><p>-&nbsp;Пример <a>действия</a>.</p>'
        self.assertEqual(sync.topics(part + '<br>' + part), [['Налог', ['Пример действия.']]] * 2)

    def test_full_year(self):
        year = 2028
        step = timedelta(days=1)
        s = '<calendar><year index="2028">'
        d = date(year, 1, 1)
        while d.year == year:
            if d.day == 1:
                s += '<month name="' + sync.MONTHS[d.month-1] + '">'
            body = '<p>Налог:</p><p>Платёж</p>' if d.day in (3, 10, 29) else ''
            s += f'<day type="holiday" num="{d.day}"><![CDATA[{body}]]></day>'
            d += step
            if d.day == 1:
                s += '</month>'
        s += '</year></calendar>'
        self.assertIn('2028-02-29', dict(sync.parse(s)[year]))
        with self.assertRaises(ValueError):
            sync.parse(s.replace('num="31"', 'num="30"'))

    def test_incomplete(self):
        for xml in ('<calendar/>','<calendar><year index="2027"/></calendar>','<html/>','<!DOCTYPE x><calendar/>'):
            with self.assertRaises(ValueError):
                sync.parse(xml)

