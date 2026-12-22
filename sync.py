"""Import public FNS calendar data. Never execute markup or generate tax dates."""
import calendar
import hashlib
import html
import json
import re
import time
import urllib.request
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent
DATA = 'https://data.nalog.ru/opendata/7707329152-kalendar/'
SOURCE = 'https://www.nalog.gov.ru/opendata/7707329152-kalendar/'
MONTHS = 'january february march april may june july august september october november december'.split()
FILE = r'data-\d{8}-structure-\d{8}\.xml'
MSK = timezone(timedelta(hours=3))


def download(url):
    if url not in (SOURCE, DATA) and not re.fullmatch(re.escape(DATA) + FILE, url):
        raise ValueError('Unrecognized public dataset URL')
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; FinPilotCalendar/1.0; +https://github.com/fexexe/finpilot-fns-calendar)'})
    with urllib.request.urlopen(req, timeout=24) as response:
        if not response.url.startswith((DATA, SOURCE)):
            raise ValueError('Unexpected source host')
        raw = response.read(4000001)
        if len(raw) > 4000000:
            raise ValueError('Unexpected file size')
        try:
            return raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            return raw.decode('cp1251')


def extract(page):
    for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>', page, re.S | re.I):
        if 'на набор' in row.lower() and 'гиперссылка' in row.lower():
            url = re.search(r'href=["\'](' + re.escape(DATA) + FILE + r')["\']', row, re.I)
            if url:
                return url[1]
    raise ValueError('No current FNS release in dataset passport')


def clean(text):
    text = html.unescape(re.sub(r'<[^>]+>', ' ', text))
    return re.sub(r'\s+([.,;])', r'\1', ' '.join(text.split())).strip()


def topics(body):
    out = []
    for chunk in re.split(r'<br\s*/?>', body, flags=re.I):
        lines = [clean(s) for s in re.findall(r'<p\b[^>]*>(.*?)</p>', chunk, re.S | re.I)]
        lines = [s for s in lines if s]
        if not lines and not clean(chunk):
            continue
        if len(lines) < 2 or len(lines[0]) > 220 or not re.search('[А-Яа-я]', lines[0]):
            raise ValueError('Topic format changed')
        out.append([lines[0].rstrip(':'), [re.sub(r'^[-–]\s*', '', s) for s in lines[1:]]])
    return out


def parse(xml):
    if re.search(r'<!DOCTYPE|<!ENTITY', xml, re.I):
        raise ValueError('Unsupported XML declaration')
    root = ET.fromstring(xml)
    if root.tag != 'calendar':
        raise ValueError('Not a calendar')
    result = {}
    for y in root.findall('year'):
        year = int(y.get('index'))
        if year in result or not 2014 <= year <= 2100:
            raise ValueError('Invalid year')
        dates, seen = [], set()
        for m in y.findall('month'):
            month = MONTHS.index(m.get('name').lower()) + 1
            for day in m.findall('day'):
                stamp = date(year, month, int(day.get('num')))
                if stamp in seen:
                    raise ValueError('Duplicate date')
                seen.add(stamp)
                if day.text and day.text.strip():
                    events = topics(day.text)
                    if not events:
                        raise ValueError('Invalid entries')
                    dates.append([stamp.isoformat(), events])
        if len(seen) != 365 + calendar.isleap(year) or len(dates) < 30 or len({d[:7] for d, e in dates}) != 12:
            raise ValueError('Incomplete year')
        result[year] = sorted(dates)
    if not result:
        raise ValueError('Empty calendar')
    return result


def pack(data):
    return (json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n').encode()


def sync():
    errors = []
    for passport in (SOURCE, DATA, SOURCE):
        try:
            url = extract(download(passport))
            print('Source:', url)
            result = parse(download(url))
            break
        except Exception as exc:
            errors.append(str(exc))
            print('FNS error:', exc, flush=True)
            time.sleep(2)
    else:
        raise RuntimeError(errors)
    today = datetime.now(MSK).date()
    latest = ROOT / 'latest.json'
    releases = json.loads(latest.read_bytes())['releases'] if latest.exists() else {}
    if max(result) < max([today.year - 1] + [int(k) for k in releases]) or max(result) > today.year + 1:
        raise ValueError('Unexpected year change')
    for year, dates in result.items():
        name = f'calendar-{year}.json'
        data = pack({'schema': 1, 'source': url, 'year': year, 'dates': dates})
        (ROOT / name).write_bytes(data)
        releases[str(year)] = {'source': url, 'days': len(dates), 'sha256': hashlib.sha256(data).hexdigest()}
        print(year, len(dates), 'days', sum(len(e) for d, e in dates), 'topics')
    latest.write_bytes(pack({'schema': 1, 'checked': today.isoformat(), 'releases': releases}))


if __name__ == '__main__':
    sync()

