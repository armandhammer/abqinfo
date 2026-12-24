"""Find duplicates, record decisions and check a file addition. See AGENTS.md.

  python scripts/abqinfo.py find <file or URL> [--title "..."]
  python scripts/abqinfo.py record <decision.json>
  python scripts/abqinfo.py check [--offline]
"""
import argparse
import collections
import glob
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / 'project-state'
INVENTORY = STATE / 'master-inventory.json'
R2 = STATE / 'r2-inventory.json'
SETTLED = STATE / 'settled-decisions.json'
ARCHIVE = 'https://files.abqinfo.com/'
LIVE = {'implemented', 'validated'}
STATUS = {'add': 'implemented', 'skip': 'excluded', 'duplicate': 'duplicate',
          'superseded': 'superseded', 'ask': 'requires human review'}
URL_FIELDS = ('source_url', 'direct_file_url', 'r2_url')
REVIEW = ('about_albuquerque', 'useful_because')
STOP = set('the a an of and for to in on at by with from pdf archived document documents official city '
           'albuquerque cabq www https http gov com org file files final'.split())


# Codes, database numbers and filler words that do not help a reader.
BAD_NAME = re.compile(r'(?<![0-9a-z])(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{8,}(?![0-9a-z])|\d{6,}'
                      r'|(?<![a-z])(src|onbase|undated|untitled|program-document|final-final)(?![a-z])|[^a-z0-9./-]')
RENAME_FIELDS = {'r2_url', 'r2_key', 'processing_notes', 'updated_at'}


def name_problem(key):
    name = key.rsplit('/', 1)[-1]
    found = BAD_NAME.search(key)
    if found:
        return 'Unclear file name (' + found.group() + '): ' + name
    if len(name) > 100:
        return 'File name is over 100 characters: ' + name


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, value):
    temporary = path.with_name(path.name + '.tmp-write')
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
    temporary.replace(path)


def content():
    return {p.relative_to(ROOT).as_posix(): p.read_text(encoding='utf-8-sig')
            for p in sorted((ROOT / 'content').rglob('*.md'))}


def links(text):
    return re.findall(r'https?://[^\s)\]]+', text)


def norm_url(url):
    if not url:
        return ''
    parts = urllib.parse.urlsplit(url.strip())
    path = re.sub(r'/(view|@@download/file)?/*$', '', urllib.parse.unquote(parts.path))
    host = re.sub(r'^www\.', '', parts.netloc.lower())
    return host + path + ('?' + parts.query if parts.query else '')


def request(url, method='GET'):
    if any(ord(c) > 127 for c in url) or ' ' in url:
        url = urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%")
    return urllib.request.urlopen(urllib.request.Request(url, method=method, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36'}),
        timeout=90)


def fetch_hash(url):
    sha, size = hashlib.sha256(), 0
    with request(url) as response:
        while block := response.read(1 << 20):
            sha.update(block)
            size += len(block)
    return sha.hexdigest(), size


def pdf_tool(name):
    found = shutil.which(name)
    if found:
        return found
    local = os.environ.get('LOCALAPPDATA', '')
    for pattern in (local + '/Microsoft/WinGet/Packages/*Poppler*/**/' + name + '.exe',
                    'C:/Program Files/Git/mingw64/bin/' + name + '.exe'):
        hits = glob.glob(pattern, recursive=True)
        if hits:
            return hits[0]
    return None


def pdf_text(path):
    tool = pdf_tool('pdftotext')
    if not tool:
        return None
    result = subprocess.run([tool, '-layout', str(path), '-'], capture_output=True)
    return result.stdout.decode('utf-8', 'replace') if result.returncode == 0 else None


def words(text):
    text = urllib.parse.unquote(str(text)).lower()
    return {w for w in re.findall(r'[a-z]+|\d+', text) if w not in STOP and (len(w) > 1 or w.isdigit())}


def describe(row, site):
    where = [page for page, text in site.items()
             if any(row.get(f) and row[f] in links(text) for f in ('r2_url', 'direct_file_url'))]
    result = {'id': row['id'], 'title': row['title'], 'status': row['status'], 'date': row.get('date'),
              'on_site': where or False, 'archived_copy': row.get('r2_url'),
              'source': row.get('direct_file_url') or row.get('source_url')}
    if row.get('exclusion_reason'):
        result['earlier_reason'] = row['exclusion_reason']
    if row.get('canonical_candidate_id'):
        result['kept_copy'] = row['canonical_candidate_id']
    return result


def find(args):
    rows, site = load(INVENTORY)['candidates'], content()
    is_url = bool(re.match(r'https?://', args.target))
    out, query = {'target': args.target}, [args.title or '']
    sha = md5 = None
    temporary = None
    path = None
    if is_url:
        query.append(urllib.parse.urlsplit(args.target).path.rsplit('/', 1)[-1])
        try:
            with request(args.target) as response:
                kind = response.headers.get('Content-Type', '')
                out['content_type'] = kind
                if 'html' not in kind:
                    temporary = tempfile.NamedTemporaryFile(delete=False)
                    shutil.copyfileobj(response, temporary)
                    temporary.close()
                    path = Path(temporary.name)
        except (urllib.error.URLError, OSError) as error:
            out['fetch_error'] = str(error)
    else:
        path = Path(args.target)
        query.append(path.stem)
    try:
        if path:
            data = path.read_bytes()
            sha, md5 = hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest()
            out.update(sha256=sha, size_bytes=len(data))
            if data[:5] == b'%PDF-':
                text = pdf_text(path)
                if text is None:
                    out['text'] = 'Could not extract text. Open the file and read it.'
                else:
                    count = len(text.split())
                    out.update(pages=text.count('\f'), words=count, first_page=' '.join(text.split('\f')[0].split())[:600])
                    query.append(out['first_page'][:200])
                    if 'Please wait' in text and count < 150:
                        out['warning'] = 'Looks like an unusable Adobe XFA placeholder. Do not add it.'
                    elif count < 250:
                        out['warning'] = 'Very little text. Look at the pages: it may be a scan, a map or a scrap.'
    finally:
        if temporary:
            os.unlink(temporary.name)

    exact = {}
    wanted = norm_url(args.target) if is_url else None
    etag_keys = {o['key'] for o in load(R2)['objects'] if md5 and o.get('etag', '').strip('"') == md5}
    for row in rows:
        if sha and row.get('checksum_sha256') == sha or row.get('r2_key') in etag_keys and row.get('r2_key'):
            exact[row['id']] = {'match': 'same file', **describe(row, site)}
        elif wanted and wanted in {norm_url(row.get(f)) for f in URL_FIELDS}:
            exact[row['id']] = {'match': 'same link', **describe(row, site)}
    if etag_keys and not any(e['match'] == 'same file' for e in exact.values()):
        out['archived_without_record'] = sorted(ARCHIVE + k for k in etag_keys)
    out['exact_matches'] = list(exact.values())

    names = [words(r['title']) | words(Path(urllib.parse.urlsplit(r.get('direct_file_url') or r.get('r2_url') or '').path).stem)
             for r in rows]
    frequency = collections.Counter(w for n in names for w in n)
    weight = lambda w: math.log(1 + len(rows) / (1 + frequency[w]))
    size = lambda s: math.sqrt(sum(weight(w) ** 2 for w in s)) or 1
    scores = collections.defaultdict(float)
    for part in query:
        q = words(part)
        if not q:
            continue
        for index, name in enumerate(names):
            both = q & name
            if both:
                scores[index] = max(scores[index], sum(weight(w) ** 2 for w in both) / size(q) / size(name))
    similar = [(s, rows[i]) for i, s in sorted(scores.items(), key=lambda x: -x[1])
               if rows[i]['id'] not in exact and s >= .35][:10]
    out['similar_titles'] = [{'score': round(s, 2), **describe(r, site)} for s, r in similar]
    ids = set(exact) | {r['id'] for _, r in similar}
    out['settled_decisions'] = [d['decision'] for d in load(SETTLED)['decisions'] if ids & set(d['candidate_ids'])]
    print(json.dumps(out, indent=2, ensure_ascii=False))
    if args.require_new and any(e['match'] == 'same file' and e['archived_copy'] for e in exact.values()) or \
            args.require_new and out.get('archived_without_record'):
        raise SystemExit('This exact file is already archived. Reuse the archived copy instead of uploading it again.')


def review_problems(row):
    problems = []
    status = row['status']
    if status in LIVE:
        if not row.get('implementation_location') or not (ROOT / str(row.get('implementation_location'))).is_file():
            problems.append('needs an existing page')
        if not 20 <= len((row.get('description') or '').split()) <= 50:
            problems.append('description must be 20 to 50 words')
        review = row.get('review') or {}
        problems += ['review.' + k + ' must say something specific' for k in REVIEW if len(str(review.get(k, '')).split()) < 5]
    elif status in {'excluded', 'duplicate', 'superseded'} and not row.get('exclusion_reason'):
        problems.append('needs a reason')
    if status == 'duplicate' and not row.get('canonical_candidate_id'):
        problems.append('must name the copy that is kept (duplicate_of)')
    return problems


def record(args):
    inventory = load(INVENTORY)
    rows = {r['id']: r for r in inventory['candidates']}
    supplied = json.loads(Path(args.file).read_text(encoding='utf-8-sig'))
    supplied = supplied if isinstance(supplied, list) else [supplied]
    now = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    allowed = {'id', 'decision', 'reason', 'duplicate_of', 'title', 'agency', 'date', 'file', 'file_type', 'page',
               'also_on', 'description', 'source_url', 'direct_file_url', 'r2_url', 'provenance', 'notes', *REVIEW}
    r2, r2_changed = load(R2), False
    for item in supplied:
        unknown = set(item) - allowed
        if unknown or item.get('decision') not in STATUS:
            raise SystemExit('Unknown fields or decision: ' + ', '.join(sorted(unknown) or [str(item.get('decision'))]))
        sha = size = None
        if item.get('file'):
            data = Path(item['file']).read_bytes()
            sha, size = hashlib.sha256(data).hexdigest(), len(data)
        key = sha or item.get('direct_file_url') or item.get('source_url') or item.get('title')
        identifier = item.get('id') or 'doc-' + hashlib.sha256(str(key).encode()).hexdigest()[:16]
        row = rows.get(identifier)
        if row is None:
            if item.get('id'):
                raise SystemExit('No existing record: ' + identifier)
            row = {'id': identifier, 'status': None, 'title': None, 'agency': None, 'date': None, 'source_url': None,
                   'direct_file_url': None, 'r2_url': None, 'r2_key': None, 'file_type': None, 'size_bytes': None,
                   'checksum_sha256': None, 'description': None, 'description_word_count': 0,
                   'implementation_location': None, 'implementation_locations': [], 'cross_listing_approved': False,
                   'exclusion_reason': None, 'provenance_status': None, 'processing_notes': [], 'discovered_at': now}
            rows[identifier] = row
            inventory['candidates'].append(row)
        for field in ('title', 'agency', 'date', 'file_type', 'source_url', 'direct_file_url', 'r2_url', 'description'):
            if item.get(field):
                row[field] = item[field]
        if sha:
            row.update(checksum_sha256=sha, size_bytes=size)
        if (row.get('r2_url') or '').startswith(ARCHIVE):
            row['r2_key'] = urllib.parse.unquote(row['r2_url'][len(ARCHIVE):])
        row['status'] = STATUS[item['decision']]
        row['description_word_count'] = len((row.get('description') or '').split())
        row['exclusion_reason'] = item.get('reason') if item['decision'] in {'skip', 'duplicate', 'superseded'} else None
        if item.get('duplicate_of'):
            if item['duplicate_of'] not in rows:
                raise SystemExit('No existing record: ' + item['duplicate_of'])
            row['canonical_candidate_id'] = item['duplicate_of']
        if item.get('provenance'):
            row['provenance_status'] = item['provenance']
        if item.get('notes'):
            row['processing_notes'] = list(row.get('processing_notes') or []) + [item['notes']]
        row['review'] = {'date': now[:10], 'decision': item['decision'], 'reason': item.get('reason'),
                         **{k: item[k] for k in REVIEW if item.get(k)}}
        if item['decision'] == 'add':
            row['implementation_location'] = item.get('page')
            row['implementation_locations'] = [p for p in [item.get('page'), *item.get('also_on', [])] if p]
            row['cross_listing_approved'] = len(row['implementation_locations']) > 1
            if row.get('r2_key') and all(o['key'] != row['r2_key'] for o in r2['objects']):
                with request(row['r2_url'], 'HEAD') as head:
                    r2['objects'].append({'key': row['r2_key'], 'size_bytes': int(head.headers['Content-Length']),
                                          'last_modified': now, 'etag': head.headers.get('ETag', '').strip('"'),
                                          'storage_class': 'STANDARD', 'public_url': row['r2_url']})
                r2_changed = True
        row['updated_at'] = now
        problems = review_problems(row)
        if problems:
            raise SystemExit(identifier + ': ' + '; '.join(problems))
        print(identifier, row['status'], row['title'])
    counts = collections.Counter(r['status'] for r in rows.values())
    inventory['counts'] = {s: counts[s] for s in inventory['allowed_statuses']}
    inventory['generated_at'] = now
    save(INVENTORY, inventory)
    if r2_changed:
        r2.update(object_count=len(r2['objects']), total_bytes=sum(o['size_bytes'] for o in r2['objects']), generated_at=now)
        save(R2, r2)


def name(args):
    problem = name_problem(args.key)
    if problem:
        raise SystemExit(problem + '. Use <agency>-<short-title>-<year>.')


def rename(args):
    """Point records and pages at clearer copies already uploaded with -Renaming. Old copies stay in place."""
    names = json.loads(Path(args.file).read_text(encoding='utf-8-sig'))
    inventory, r2, now = load(INVENTORY), load(R2), datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    objects = {o['key']: o for o in r2['objects']}
    for old, new in names.items():
        if name_problem(new):
            raise SystemExit(name_problem(new))
        with request(ARCHIVE + new, 'HEAD') as head:
            size, etag = int(head.headers['Content-Length']), head.headers.get('ETag', '').strip('"')
        if size != objects[old]['size_bytes']:
            raise SystemExit('The copy differs from the original: ' + new)
        if new not in objects:
            objects[new] = {**objects[old], 'key': new, 'last_modified': now, 'etag': etag, 'public_url': ARCHIVE + new}
            r2['objects'].append(objects[new])
        for row in inventory['candidates']:
            if row.get('r2_key') == old or row.get('r2_url') == ARCHIVE + old:
                row.update(r2_key=new, r2_url=ARCHIVE + new, updated_at=now)
                row['processing_notes'] = list(row.get('processing_notes') or []) + ['Renamed. Earlier copy: ' + ARCHIVE + old]
    for page in (ROOT / 'content').rglob('*.md'):
        data = page.read_bytes()
        fresh = data
        for old, new in names.items():
            fresh = fresh.replace((ARCHIVE + old).encode(), (ARCHIVE + new).encode())
        if fresh != data:
            page.write_bytes(fresh)
    inventory['generated_at'] = now
    save(INVENTORY, inventory)
    r2.update(object_count=len(r2['objects']), total_bytes=sum(o['size_bytes'] for o in r2['objects']), generated_at=now)
    save(R2, r2)
    print('Renamed', len(names), 'files')


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, check=True).stdout.decode('utf-8-sig')


def check(args):
    errors = []
    base = git('merge-base', args.base, 'HEAD').strip()
    inventory, site = load(INVENTORY), content()
    rows = inventory['candidates']
    before = {r['id']: r for r in json.loads(git('show', base + ':project-state/master-inventory.json'))['candidates']}
    ids = collections.Counter(r['id'] for r in rows)
    errors += ['Repeated inventory id: ' + i for i, n in ids.items() if n > 1]
    errors += ['Inventory record removed: ' + i for i in before.keys() - ids.keys()]
    counts = collections.Counter(r['status'] for r in rows)
    if inventory['counts'] != {s: counts[s] for s in inventory['allowed_statuses']}:
        errors.append('Inventory counts are wrong. Use the record command, not hand edits.')

    linked = {page: links(text) for page, text in site.items()}
    everywhere = collections.Counter(u for urls in linked.values() for u in set(urls))
    known = {u for r in rows for f in (*URL_FIELDS, 'parent_url', 'referring_urls', 'discovery_path')
             for u in (r.get(f) if isinstance(r.get(f), list) else [r.get(f)]) if u}
    changed = [r for r in rows if before.get(r['id']) != r]
    live = [r for r in rows if r['status'] in LIVE]
    for row in changed:
        name = row['id'] + ' (' + str(row['title']) + ')'
        if row['status'] not in inventory['allowed_statuses']:
            errors.append(name + ': unknown status ' + str(row['status']))
        earlier = before.get(row['id'], {})
        if any(row.get(f) != earlier.get(f) for f in {*row, *earlier} - RENAME_FIELDS):
            errors += [name + ': ' + p for p in review_problems(row)]
        if row['status'] not in LIVE:
            if row.get('r2_url') and everywhere[row['r2_url']]:
                errors.append(name + ': is ' + row['status'] + ' but its file is still linked on the site')
            continue
        for field, label in (('checksum_sha256', 'file'), ('r2_url', 'archived copy')):
            twins = [r['id'] for r in live if r['id'] != row['id'] and row.get(field) and r.get(field) == row[field]]
            if twins:
                errors.append(name + ': same ' + label + ' as ' + ', '.join(twins))
        wanted = row.get('r2_url') or row.get('direct_file_url') or row.get('source_url')
        for page in row.get('implementation_locations') or [row.get('implementation_location')]:
            if page in linked and wanted not in linked[page]:
                errors.append(name + ': is not linked on ' + page)
        if row.get('file_type') and row['file_type'].upper() not in {'HTML', 'WEB', 'ARCGIS', 'LIVE'} and not row.get('r2_url'):
            errors.append(name + ': the document must be archived before it is added')

    added = []
    for page, urls in linked.items():
        old = subprocess.run(['git', 'show', base + ':' + page], cwd=ROOT, capture_output=True)
        previous = collections.Counter(links(old.stdout.decode('utf-8-sig')) if old.returncode == 0 else [])
        now = collections.Counter(urls)
        for url in now.keys() - previous.keys():
            added.append(url)
            if url.startswith(ARCHIVE) and name_problem(url[len(ARCHIVE):]):
                errors.append(name_problem(url[len(ARCHIVE):]) + ' on ' + page)
            if url not in known:
                errors.append('Link has no inventory record: ' + url + ' on ' + page)
        errors += ['Linked twice on ' + page + ': ' + u for u in now
                   if now[u] > 1 and now[u] > previous[u] and u.startswith(ARCHIVE)]

    pwsh = shutil.which('pwsh')
    style = subprocess.run([pwsh, '-NoProfile', '-File', str(ROOT / 'scripts/project/Test-ContentStyle.ps1')], cwd=ROOT,
                           capture_output=True).stdout.decode('utf-8', 'replace')
    diff = '\n'.join(line[1:] for line in git('diff', '-U0', base, '--', 'content').splitlines()
                     if line.startswith('+') and not line.startswith('+++'))
    for message in json.loads(style)['errors']:
        if message.split(' = ', 1)[-1] in diff:
            errors.append(message)

    hugo = shutil.which('hugo') or next(iter(glob.glob(os.environ.get('LOCALAPPDATA', '') +
                                       '/Microsoft/WinGet/Packages/Hugo.Hugo.Extended*/hugo.exe')), None)
    if not hugo:
        errors.append('Hugo was not found, so the site was not built.')
    else:
        build = subprocess.run([hugo, '--gc', '--minify', '--cleanDestinationDir', '--destination', 'tmp/site-build'],
                               cwd=ROOT, capture_output=True)
        if build.returncode:
            errors.append('Hugo build failed: ' + (build.stderr + build.stdout).decode('utf-8', 'replace')[-1500:])

    warnings = []
    if not args.offline:
        for row in changed:
            if row['status'] in LIVE and row.get('r2_url') and row.get('checksum_sha256'):
                try:
                    if fetch_hash(row['r2_url']) != (row['checksum_sha256'], row['size_bytes']):
                        errors.append(row['id'] + ': the public archived file differs from the original')
                except (urllib.error.URLError, OSError) as error:
                    errors.append(row['id'] + ': archived file did not download: ' + str(error))
        for url in sorted(set(added)):
            if url in {r.get('r2_url') for r in changed}:
                continue
            try:
                request(url).close()
            except urllib.error.HTTPError as error:
                (errors if error.code in (404, 410) else warnings).append('Link returned ' + str(error.code) + ': ' + url)
            except (urllib.error.URLError, OSError) as error:
                warnings.append('Link could not be checked: ' + url + ' (' + str(error) + ')')
    print(json.dumps({'changed_records': len(changed), 'new_links': len(set(added)), 'links_checked': not args.offline,
                      'warnings': warnings, 'errors': errors}, indent=2, ensure_ascii=False))
    if errors:
        raise SystemExit(1)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True)
    p = commands.add_parser('find', help='look for the same or a similar document')
    p.add_argument('target')
    p.add_argument('--title')
    p.add_argument('--require-new', action='store_true', help='fail when the exact file is already archived')
    p.set_defaults(run=find)
    p = commands.add_parser('record', help='save an add, skip, duplicate, superseded or ask decision')
    p.add_argument('file')
    p.set_defaults(run=record)
    p = commands.add_parser('name', help='check that a new archive path has a clear file name')
    p.add_argument('key')
    p.set_defaults(run=name)
    p = commands.add_parser('rename', help='switch the site to clearer copies, from a JSON list of old and new paths')
    p.add_argument('file')
    p.set_defaults(run=rename)
    p = commands.add_parser('check', help='check everything changed since the live version')
    p.add_argument('--base', default='origin/main')
    p.add_argument('--offline', action='store_true')
    p.set_defaults(run=check)
    args = parser.parse_args()
    args.run(args)


if __name__ == '__main__':
    main()
