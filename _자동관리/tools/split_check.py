#!/usr/bin/env python3
"""나뉜 수업(「○○1」「○○2」…)을 합칠지 따로 둘지 — 올해 매뉴얼(필기본) 개수로 정한다 (사용자 요청, 2026-12-12).

  python3 _자동관리/tools/split_check.py <과목>            # 과목의 나뉜 수업 묶음마다 판단
  python3 _자동관리/tools/split_check.py <과목> 32          # 그 수업이 든 묶음만
  옵션: --year 2026 (기본: 묶음 안에서 가장 최근 해의 필기본 — 올해 것이 없으면 작년 기준이라고 알림) · --json

판단 (필기본 = 학습자료/<과목>/<id>_<수업명>/필기본/필기본_<연도>*.pdf, 앱 「필기본 올리기」로 올라옴)
  - 매뉴얼 1개  : 묶음의 모든 수업 폴더에 같은 파일(내용이 똑같음)  → [합치기]
  - 매뉴얼 여러 개: 수업마다 다른 파일                              → [따로]
  - 한 수업에만 매뉴얼 : 그 파일이 다른 수업 범위까지 담았는지 열어 보고 정한다 → [CHECK]
                       (제목·목차에 「1·2」, 두 수업 주제가 다 있으면 합치기, 아니면 나머지 매뉴얼을 기다린다)
  - 매뉴얼 없음 : 정하지 않는다(기출은 내용으로 나눠 둔다)          → [대기]
  - 이미 합침(merged_into) : 그대로                                   → [합침]
합치는 방법은 gichul-classify 스킬 「두 수업 합쳐줘」(과목정보 show_name·merged_into, 기출 옮기기, 문제지·해설지·앱).
"""
import argparse, datetime, glob, hashlib, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import subjects as SJ  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NUM = re.compile(r'^(.*?\D)\s*(\d+)\s*(?:[-–(].*)?$')     # '신경인지장애3 -혈관성 치매' → ('신경인지장애', '3')


def base(name):
    m = NUM.match(name.strip())
    return re.sub(r'\s+', '', m.group(1)) if m else None


def groups(lectures):
    by = {}
    for L in lectures:
        if L.get('kind', 'lec') != 'lec':
            continue
        b = base(L['name'])
        if b:
            by.setdefault(b, []).append(L)
    return [g for g in by.values() if len(g) > 1]


def manuals(subject, lid, year):
    """그 수업 폴더의 필기본 [(연도, 경로)]"""
    out = []
    for d in glob.glob(os.path.join(ROOT, '학습자료', SJ.folder(subject), f'{lid}_*', '필기본')):
        for p in sorted(glob.glob(os.path.join(d, '필기본_*'))):
            m = re.search(r'필기본_(\d{4})', os.path.basename(p))
            if m and (year is None or int(m.group(1)) == year):
                out.append((int(m.group(1)), p))
    return out


def digest(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def judge(subject, g, year=None):
    ids = [L['id'] for L in g]
    if any(L.get('merged_into') for L in g):
        return {'ids': ids, 'verdict': '합침', 'why': '이미 합친 수업', 'year': None}
    have = {L['id']: manuals(subject, L['id'], year) for L in g}
    yrs = [y for v in have.values() for y, _ in v]
    if not yrs:
        return {'ids': ids, 'verdict': '대기', 'why': '매뉴얼(필기본)이 아직 없음 — 기출은 내용으로 나눠 둔다', 'year': None}
    y = max(yrs)
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).year
    later = '' if (year or y >= now) else f' (올해 {now}년 매뉴얼이 아직 없어 {y}년 기준 — 올해 것이 올라오면 다시 판단)'
    files = {i: [p for yy, p in v if yy == y] for i, v in have.items()}
    with_f = [i for i in ids if files[i]]
    hashes = {i: frozenset(digest(p) for p in files[i]) for i in with_f}
    uniq = set(hashes.values())
    if len(with_f) == len(ids):
        if len(uniq) == 1:
            return {'ids': ids, 'verdict': '합치기', 'year': y, 'later': later,
                    'why': f'{y}년 매뉴얼 1개 — {len(ids)}개 수업 폴더에 같은 파일'}
        if len(uniq) == len(ids):
            return {'ids': ids, 'verdict': '따로', 'year': y, 'later': later,
                    'why': f'{y}년 매뉴얼 {len(ids)}개 — 수업마다 다른 파일'}
        same = [i for i in ids if list(hashes.values()).count(hashes[i]) > 1]
        return {'ids': ids, 'verdict': 'CHECK', 'year': y, 'later': later,
                'why': f'{y}년 매뉴얼이 일부 수업({", ".join(same)})끼리만 같음 — 같은 것끼리 합치고 나머지는 따로'}
    return {'ids': ids, 'verdict': 'CHECK', 'year': y, 'later': later,
            'why': f'{y}년 매뉴얼이 {", ".join(with_f)} 에만 있음 — 그 파일이 {", ".join(i for i in ids if i not in with_f)} 범위까지 담았으면 합치기, 아니면 나머지 매뉴얼을 기다린다'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('subject')
    ap.add_argument('lecture', nargs='?')
    ap.add_argument('--year', type=int)
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    subj = SJ.key(a.subject)
    info = json.load(open(os.path.join(ROOT, '_자동관리', '과목정보', f'{subj}.json'), encoding='utf-8'))
    name = {L['id']: L['name'] for L in info['lectures']}
    res = []
    for g in groups(info['lectures']):
        if a.lecture and a.lecture.zfill(2) not in [L['id'] for L in g]:
            continue
        res.append(judge(subj, g, a.year))
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    if not res:
        print('[OK] 나뉜 수업 묶음 없음')
    for r in res:
        print(f"[{r['verdict']}] " + ' + '.join(f"{i} {name[i]}" for i in r['ids']) + f"  — {r['why']}{r.get('later', '')}")


if __name__ == '__main__':
    main()
