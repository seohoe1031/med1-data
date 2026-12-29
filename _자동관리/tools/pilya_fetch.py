#!/usr/bin/env python3
"""필야(동기들이 공유 드라이브에 올리는 올해 필기본) → 압축해서 그 수업 필기본 폴더에 넣는다.

사용자 요청(2026-12-17): 카톡방에 「드라이브 업로드」 알림이 오는 필야 폴더에서 새 필기본을 매일 밤 받아
저장소에 올리고 앱에도 바로 보이게. 카톡은 읽을 수 없으니 「지난번 이후 드라이브에 새로 생긴 PDF」가 기준이다.

- 어느 과목이 어느 드라이브 폴더인지: `_자동관리/필야/설정.json`
  ({"신경학": {"folder": "<드라이브 폴더 id>", "year": 2026}, ...}) — 새 과목은 한 줄 더하면 된다.
- 이미 받은 파일: `_자동관리/필야/<과목키>.json` 의 files[드라이브 파일 id] — 다음 번에는 건너뛴다.
- 폴더는 「링크가 있는 모든 사용자」 공개라 로그인 없이 읽는다(드라이브는 읽기만, 절대 바꾸지 않음):
  목록 = drive.google.com/embeddedfolderview (하위 폴더 1차·2차 … 까지 다 훑음, 안 되면 gdown),
  받기 = drive.usercontent.google.com/download (큰 파일 확인 화면도 넘김).
- 압축 = compress_pdf.py (Ghostscript /ebook, 글자는 그대로).
- 어느 수업인지: 파일 이름 「1214_2,3교시_수업명 (교수pf)_이름.pdf」의 날짜+교시로 앱 시간표에서 찾고
  (전사본 분류와 같은 규칙, transcript_file.py), 없으면 이름 속 수업명으로 그 과목 수업을 찾는다.
  교시에 수업이 둘 이상이면(매뉴얼 하나가 두 수업) 그 수업 폴더마다 넣는다(split_check 가 합칠지 판단).
  → 학습자료/<학기>/<번호. 과목>/<id>_<수업명>/필기본/필기본_<연도>.pdf (이미 있으면 _2, _3 …)
  수업을 못 찾으면 자료실/<과목>/ 에 드라이브 이름 그대로 둔다(앱에 과목 전체 자료로 나옴).

    python3 _자동관리/tools/pilya_fetch.py                    # 설정의 과목 전부
    python3 _자동관리/tools/pilya_fetch.py 신경학 --dry        # 무엇을 받을지만 (받지도 쓰지도 않음)
    python3 _자동관리/tools/pilya_fetch.py 정신건강의학 --folder <id> --test 2
        # 시험용: 그 폴더에서 2개만 받아 압축·수업 찾기까지 해 보고 저장소에는 아무것도 쓰지 않음
"""
import html
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compress_pdf as CP  # noqa: E402
import subjects as SJ  # noqa: E402
import transcript_file as T  # noqa: E402

ROOT = HERE.parents[1]
CONF_DIR = ROOT / '_자동관리' / '필야'
KST = timezone(timedelta(hours=9))
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'}
SUMMARY = []


def log(*a):
    print(*a, flush=True)


def get(url, binary=False, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=300) as r:
                data = r.read()
                return (data, r.headers.get('Content-Type', '')) if binary else data.decode('utf-8', 'replace')
        except Exception as e:      # noqa: BLE001 — 네트워크는 몇 번 다시
            last = e
            time.sleep(5 * (i + 1))
    raise RuntimeError(f'{url} 열기 실패: {last}')


# ── 드라이브 폴더 목록 ───────────────────────────────────────────
def list_embedded(folder_id, path=''):
    """공개 폴더를 하위 폴더까지 → [{id, name, path}] (파일만). 폴더는 path 에 이름을 붙여 내려간다."""
    page = get(f'https://drive.google.com/embeddedfolderview?id={folder_id}#list')
    if 'flip-entry' not in page and 'flip-list' not in page:
        raise RuntimeError('폴더 목록 화면이 아님(공개 링크가 꺼졌거나 구글 화면이 바뀜)')
    out = []
    for m in re.finditer(r'<div class="flip-entry" id="entry-([\w-]+)".*?<a href="([^"]+)".*?'
                         r'<div class="flip-entry-title">(.*?)</div>', page, re.S):
        fid, href, name = m.group(1), html.unescape(m.group(2)), html.unescape(m.group(3)).strip()
        name = unicodedata.normalize('NFC', name)
        if '/folders/' in href:
            out += list_embedded(fid, f'{path}{name}/')
        else:
            out.append({'id': fid, 'name': name, 'path': path + name})
    return out


def list_gdown(folder_id):
    import gdown
    files = gdown.download_folder(id=folder_id, skip_download=True, quiet=True, remaining_ok=True) or []
    out = []
    for f in files:
        p = unicodedata.normalize('NFC', str(getattr(f, 'path', '') or ''))
        out.append({'id': f.id, 'name': os.path.basename(p), 'path': p})
    return out


def list_folder(folder_id):
    try:
        return list_embedded(folder_id)
    except Exception as e:      # noqa: BLE001
        log(f'[CHECK] embeddedfolderview 실패({e}) → gdown 으로 다시')
        return list_gdown(folder_id)


# ── 받기 ───────────────────────────────────────────────────────
def download(fid, dest):
    url = f'https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t'
    for _ in range(3):
        data, ctype = get(url, binary=True)
        if data[:4] == b'%PDF':
            Path(dest).write_bytes(data)
            return len(data)
        page = data.decode('utf-8', 'replace')
        form = re.search(r'<form[^>]*action="([^"]+)"', page)
        if not form:
            raise RuntimeError(f'PDF 가 아닌 응답({ctype}, {len(data)}바이트) — 공개 링크가 꺼졌거나 다운로드가 막힘')
        q = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', page))
        url = html.unescape(form.group(1)) + '?' + urllib.parse.urlencode(q)
    raise RuntimeError('큰 파일 확인 화면을 넘기지 못함')


# ── 수업 찾기 ──────────────────────────────────────────────────
def subject_table(key):
    data = json.loads((T.INFO / f'{key}.json').read_text(encoding='utf-8'))
    table = {}
    for lec in data.get('lectures', []):
        table.setdefault(T.norm(lec.get('name') or ''), (key, lec.get('id'), lec.get('name')))
    for lec in data.get('lectures', []):
        show = lec.get('show_name') or ''
        if show and not lec.get('merged_into'):
            table.setdefault(T.norm(show), (key, lec.get('id'), lec.get('name') or show))
    return table


def title_part(name):
    """'1214_2,3교시_약물치료 및 물리적 치료법 1, 2 (이상원pf)_홍길동.pdf' → '약물치료 및 물리적 치료법 1, 2'"""
    s = re.sub(r'\.pdf$', '', unicodedata.normalize('NFC', name), flags=re.I)
    s = re.sub(r'^\D*\d{3,4}[_\s.-]*', '', s)                       # 날짜
    s = re.sub(r'^[\d,·~\-\s]*(?:교시|차시)[_\s.-]*', '', s)          # 교시
    s = re.sub(r'\([^)]*(?:pf|교수)[^)]*\).*$', '', s, flags=re.I)  # (교수pf)_이름
    s = re.sub(r'_[^_]*$', '', s) if '_' in s else s                  # 끝의 _이름
    return s.strip(' _-')


def no_writer(name):
    """공개 저장소·기록에 남길 이름에서 필기한 사람 이름(끝의 `_이름`)을 뺀다. '…(박성현pf)_홍길동.pdf' → '…(박성현pf).pdf'"""
    s = unicodedata.normalize('NFC', name)
    return re.sub(r'(\([^()]*(?:pf|교수)[^()]*\))\s*_\s*[^_/()]*?(?=(?:\.pdf)?$)', r'\1', s, flags=re.I)


def find_lectures(key, name, tt, all_table, sub_table):
    """→ ([(과목키, id, 수업명)], 어떻게 찾았는지)"""
    parsed = T.parse_folder(name)
    if parsed:
        day, periods = parsed
        hits, _y, why = T.find_lecture(tt, all_table, day, periods)
        hits = [h for h in hits if h[0] == key]
        if hits:
            return hits, f'{day[0]}/{day[1]} {",".join(map(str, periods))}교시 시간표'
    t = title_part(name)
    if t:
        # 「치료법 1, 2」처럼 번호 둘을 적은 경우 → 1, 2 각각
        m = re.match(r'^(.*?)\s*(\d)\s*[,·]\s*(\d)$', t)
        names = [m.group(1) + m.group(2), m.group(1) + m.group(3)] if m else [t]
        hits = []
        for n in names:
            h = T.title_hit(sub_table, n)
            if h and h not in hits:
                hits.append(h)
        if hits:
            return hits, f'이름 속 수업명 「{t}」'
    return [], '수업을 못 찾음'


def free_name(folder, year):
    folder.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        p = folder / (f'필기본_{year}.pdf' if n == 1 else f'필기본_{year}_{n}.pdf')
        if not p.exists():
            return p
        n += 1


# ── 과목 하나 ──────────────────────────────────────────────────
def run_subject(key, conf, dry=False, test=0, folder_override=None):
    folder_id = folder_override or conf['folder']
    year = conf.get('year') or 2026
    state_f = CONF_DIR / f'{key}.json'
    state = json.loads(state_f.read_text(encoding='utf-8')) if state_f.exists() else {'folder': folder_id, 'files': {}}
    done = state.setdefault('files', {})
    files = list_folder(folder_id)
    pdfs = [f for f in files if f['name'].lower().endswith('.pdf')]
    others = [f for f in files if not f['name'].lower().endswith('.pdf')]
    new = [f for f in pdfs if test or f['id'] not in done]
    log(f'== {key}: 드라이브 파일 {len(files)}개 (PDF {len(pdfs)}, 그 밖 {len(others)}), 새 PDF {len(new)}개')
    if test:
        new = new[:test]
    tt, all_table, sub_table = T.timetable(), T.lectures(), subject_table(key)
    added, nfail = [], 0
    for f in new:
        hits, how = find_lectures(key, f['name'], tt, all_table, sub_table)
        targets = [T.lec_target(h)[0] for h in hits]
        targets = [t for i, t in enumerate(targets) if t not in targets[:i]]
        where = ', '.join(t.name for t in targets) or f'자료실/{SJ.folder(key)}'
        log(f'- {no_writer(f["path"])}  →  {where}  ({how})')
        if dry:
            continue
        work = Path(tempfile.mkdtemp(prefix='pilya_'))
        try:
            src = work / 'src.pdf'
            size = download(f['id'], src)
            b, a, st = CP.compress(str(src))
            log('  ' + CP.report(no_writer(f['name']), (b, a, st)))
            if test:
                SUMMARY.append(f'| {no_writer(f["name"])} | {where} | {b/1048576:.1f}MB → {a/1048576:.1f}MB |')
                continue
            paths = []
            if targets:
                for t in targets:
                    dst = free_name(t / '필기본', year)
                    shutil.copyfile(src, dst)
                    paths.append(str(dst.relative_to(ROOT)))
            else:
                jd = ROOT / '자료실' / SJ.folder(key)
                jd.mkdir(parents=True, exist_ok=True)
                dst = jd / re.sub(r'[\\/:*?"<>|]', '_', no_writer(f['name']))
                if dst.exists():
                    dst = dst.with_name(dst.stem + f'_{f["id"][:6]}.pdf')
                shutil.copyfile(src, dst)
                paths.append(str(dst.relative_to(ROOT)))
            done[f['id']] = {'name': no_writer(f['name']), 'drive_path': no_writer(f['path']), 'size': size,
                             'saved': paths, 'how': how,
                             'at': datetime.now(KST).strftime('%Y-%m-%d %H:%M')}
            added.append((no_writer(f['name']), paths, b, a))
            SUMMARY.append(f'| {no_writer(f["name"])} | {", ".join(paths)} | {b/1048576:.1f}MB → {a/1048576:.1f}MB |')
        except Exception as e:      # noqa: BLE001 — 한 파일이 막혀도 나머지는 계속
            log(f'  [CHECK] 건너뜀(다음 번에 다시): {e}')
            nfail += 1
            SUMMARY.append(f'| {no_writer(f["name"])} | 실패: {e} | |')
        finally:
            shutil.rmtree(work, ignore_errors=True)
    if added and not dry and not test:
        state['folder'] = folder_id
        state['last_run'] = datetime.now(KST).strftime('%Y-%m-%d %H:%M')
        CONF_DIR.mkdir(parents=True, exist_ok=True)
        state_f.write_text(json.dumps(state, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return added, nfail


def main():
    args = sys.argv[1:]
    dry = '--dry' in args
    test = 0
    folder = None
    if '--test' in args:
        i = args.index('--test'); test = int(args[i + 1]); del args[i:i + 2]
    if '--folder' in args:
        i = args.index('--folder'); folder = args[i + 1]; del args[i:i + 2]
    names = [a for a in args if not a.startswith('--')]
    conf = json.loads((CONF_DIR / '설정.json').read_text(encoding='utf-8'))
    keys = names or list(conf)
    total, failed = 0, 0
    for k in keys:
        c = conf.get(k) or ({'folder': folder} if folder else None)
        if not c:
            log(f'[CHECK] 설정.json 에 {k} 가 없음'); failed += 1; continue
        try:
            got, bad = run_subject(k, c, dry=dry, test=test, folder_override=folder)
            total += len(got); failed += bad
        except Exception as e:      # noqa: BLE001
            log(f'[STOP] {k}: {e}'); failed += 1
    if SUMMARY and os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
            fh.write('| 드라이브 파일 | 넣은 곳 | 크기 |\n|---|---|---|\n' + '\n'.join(SUMMARY) + '\n')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as fh:
            fh.write(f'added={total}\nfailed={failed}\n')
    log(f'새로 넣은 필기본 {total}개' + (f', 못 받은 것 {failed}개' if failed else ''))
    # 받은 것은 그대로 커밋하도록 여기서는 0 으로 끝낸다 — 워크플로가 failed 를 보고 마지막에 실패로 표시


if __name__ == '__main__':
    main()
