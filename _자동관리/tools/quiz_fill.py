#!/usr/bin/env python3
"""퀴즈 앱 변형문제를 수업마다 정해진 수(50)까지 채우기 — 몇 문제 모자란지 세고, 새로 쓴 문제를 검사한다.

사용자 요청(2026-12-22): 정리본이 만들어지면 그 수업 변형문제를 자동으로 50문제까지 채운다.
50 = 앱 변형 탭에 보이는 그 수업 문제 전부 = bank.json 의 손으로 넣은 변형(k='v', px 없음) + 학습자료 `3_연습문제.json`.
모자란 만큼은 **`3_연습문제.json` 끝에 더한다**(앞 문항의 순서·내용은 그대로 — 앱 풀이 기록이 순서 번호 x02-01 에 묶여 있다).

usage (저장소 맨 위에서):
  python3 _자동관리/tools/quiz_fill.py                       모자란 수업 목록 (정리본이 있고, 시험이 안 끝난 수업만)
  python3 _자동관리/tools/quiz_fill.py --json                같은 것을 JSON 으로 (quiz-fill.yml 이 씀)
  python3 _자동관리/tools/quiz_fill.py show <과목> <수업>    이미 있는 기출·변형문제 (겹치지 않게 쓰려고 읽는 것)
  python3 _자동관리/tools/quiz_fill.py check <과목> <수업>   3_연습문제.json 검사: 형식·겹침·정답 쏠림·개수. [OK] 여야 커밋

대상 과목: index.json 과목 항목의 `"fill": 50`. 빼는 수업: 정리본(1_설명.md) 없음 · 수업 전판 · noexam · dropped · 시험 날이 지난 범위.
"""
import argparse, collections, datetime, difflib, glob, json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, '_자동관리', 'tools')
sys.path.insert(0, TOOLS)
import subjects  # noqa: E402

_argv, sys.argv = sys.argv, sys.argv[:1]      # quiz_practice 는 첫 인자를 저장소 위치로 읽는다
import quiz_practice as QP  # noqa: E402
sys.argv = _argv

QUIZ = os.path.join(ROOT, '_자동관리', 'quiz')
KST = datetime.timezone(datetime.timedelta(hours=9))
SAME = 0.9        # 문제 글이 이만큼 비슷하면 같은 문제로 본다


def jload(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def bank_of(key):
    p = os.path.join(QUIZ, key, 'bank.json')
    return jload(p) if os.path.exists(p) else {'lectures': [], 'items': []}


def study_dirs(key):
    """[(폴더 번호, 폴더)] — 학습자료의 그 과목 수업 폴더"""
    out = []
    for d in sorted(glob.glob(os.path.join(ROOT, '학습자료', '*', '*', '*', ''))):
        d = d.rstrip('/')
        m = re.match(r'(\d+[a-z]?)_', os.path.basename(d))
        if m and subjects.key(os.path.basename(os.path.dirname(d))) == key:
            out.append((m.group(1).zfill(2), d))
    return out


def practice(d):
    p = os.path.join(d, '3_연습문제.json')
    if not os.path.exists(p):
        return []
    qs = jload(p)
    return qs.get('questions', []) if isinstance(qs, dict) else qs


def ready(d):
    """수업 후 정리본이 있나"""
    p = os.path.join(d, '1_설명.md')
    if not os.path.exists(p):
        return False
    with open(p, encoding='utf-8') as f:
        return '단계: 수업 전' not in f.read(400)


def exam_over(ent, lec, today):
    for t in ent.get('terms', []):
        if not t.get('to') or lec <= t['to']:
            return bool(t.get('d')) and t['d'] < today
    return False


def status(ent, today):
    """대상 수업마다 {key, lec, title, dir, have, need}"""
    key, target, alias = ent['key'], ent['fill'], ent.get('alias', {})
    skip = set(ent.get('noexam', [])) | set(ent.get('dropped', []))
    have = collections.Counter(i['l'] for i in bank_of(key)['items'] if i['k'] == 'v' and not i.get('px'))
    dirs = collections.defaultdict(list)
    for no, d in study_dirs(key):
        lec = alias.get(no, no)
        have[lec] += sum(1 for q in practice(d) if QP.item(q, lec, 'x'))
        if ready(d):
            dirs[lec].append(d)
    return [{'key': key, 'lec': lec, 'title': os.path.basename(ds[0]).split('_', 1)[1],
             'dir': os.path.relpath(ds[0], ROOT), 'have': have[lec], 'need': max(0, target - have[lec])}
            for lec, ds in sorted(dirs.items()) if lec not in skip and not exam_over(ent, lec, today)]


def norm(q):
    """문제 글만 (빈칸·문장부호 뺌)"""
    return re.sub(r'[\W_]+', '', QP.clean(q))


def pick(key, lec):
    """(과목 항목, 앱 수업 번호, 그 수업 폴더들)"""
    key, lec = subjects.key(key), lec.zfill(2)
    ent = next((s for s in jload(os.path.join(QUIZ, 'index.json')) if s['key'] == key), None)
    if ent is None:
        sys.exit(f'!! index.json 에 없는 과목: {key}')
    alias = ent.get('alias', {})
    lec = alias.get(lec, lec)
    return ent, lec, [d for no, d in study_dirs(key) if alias.get(no, no) == lec]


def show(key, lec):
    ent, lec, dirs = pick(key, lec)
    for kind, name in (('p', '기출'), ('v', '변형 (bank.json)')):
        its = [i for i in bank_of(ent['key'])['items'] if i['l'] == lec and i['k'] == kind and not i.get('px')]
        print(f'\n## {name} {len(its)}문항')
        for i in its:
            ans = ' / '.join(i['o'][a - 1] for a in i['a']) if i.get('o') else i.get('sa', '')
            print(f"- {i['id']} {' '.join(i['q'].split())} → {ans}")
    for d in dirs:
        qs = practice(d)
        print(f'\n## 연습문제 {len(qs)}문항 — {os.path.relpath(d, ROOT)}/3_연습문제.json')
        for n, q in enumerate(qs, 1):
            it = QP.item(q, lec, 'x')
            ans = '(형식 오류)' if not it else ' / '.join(it['o'][a - 1] for a in it['a']) if it['o'] else it['sa']
            print(f"- {n}. {' '.join(QP.clean(q.get('stem', '')).split())} → {ans}")


def committed(p):
    """origin/main(없으면 HEAD)에 있던 연습문제 — 앞 문항을 건드렸는지 보려고"""
    rel = os.path.relpath(p, ROOT)
    for ref in ('origin/main', 'HEAD'):
        r = subprocess.run(['git', '-C', ROOT, 'show', f'{ref}:{rel}'], capture_output=True)
        if r.returncode == 0:
            old = json.loads(r.stdout)
            return old.get('questions', []) if isinstance(old, dict) else old
    return []


def check(key, lec):
    ent, lec, dirs = pick(key, lec)
    bad, warn, new = [], [], []
    old = [(i['id'], norm(i['q'])) for i in bank_of(ent['key'])['items']
           if i['l'] == lec and i['k'] == 'v' and not i.get('px')]
    past = [(i['id'], norm(i['q'])) for i in bank_of(ent['key'])['items'] if i['l'] == lec and i['k'] == 'p']
    for d in dirs:
        qs, before = practice(d), committed(os.path.join(d, '3_연습문제.json'))
        if qs[:len(before)] != before:
            warn.append(f'{os.path.basename(d)}: 이미 올라간 앞 {len(before)}문항이 바뀌었다 — 일부러 고친 게 아니면 되돌릴 것')
        for n, q in enumerate(qs, 1):
            tag = f'{os.path.basename(d).split('_')[0]}-{n}'
            if QP.item(q, lec, 'x') is None:
                bad.append(f'{tag}: 정답 번호가 보기와 안 맞음')
                continue
            if not str(q.get('stem', '')).strip() or not str(q.get('explanation', '')).strip():
                bad.append(f'{tag}: 문제나 해설이 비어 있음')
            ch = [QP.clean(c) for c in q.get('choices') or []]
            if len(set(ch)) != len(ch):
                bad.append(f'{tag}: 같은 보기가 두 번')
            if n > len(before):
                if len(ch) != 5:
                    bad.append(f'{tag}: 보기가 5개가 아님({len(ch)}개)')
                if not q.get('point'):
                    bad.append(f'{tag}: point(관련 개념) 없음')
                new.append(q)
                box = q.get('box') or ''
                t = norm(str(q['stem']) + (' '.join(map(str, box)) if isinstance(box, list) else str(box)))
                for oid, o in old + past:
                    if difflib.SequenceMatcher(None, t, o, autojunk=False).ratio() >= SAME:
                        bad.append(f'{tag}: {oid} 와 거의 같은 문제')
            old.append((tag, norm(str(q.get('stem', '')) + str(q.get('box') or ''))))
    pos = collections.Counter(q['answer'][0] if isinstance(q['answer'], list) else q['answer']
                              for q in new if q.get('choices') and q.get('answer'))
    if len(new) >= 8 and pos and max(pos.values()) > 0.4 * len(new):
        bad.append(f'새 문항 정답이 한 번호에 몰림: {dict(sorted(pos.items()))}')
    st = next((s for s in status({**ent, 'fill': ent.get('fill', 50)}, '') if s['lec'] == lec), None)
    if st is None:
        bad.append('정리본(1_설명.md)이 있는 대상 수업이 아님')
    elif st['need']:
        bad.append(f"아직 {st['need']}문제 모자람 ({st['have']}/{ent.get('fill', 50)})")
    for w in warn:
        print('[CHECK]', w)
    for b in bad:
        print('[FAIL]', b)
    if not bad:
        print(f"[OK] {ent['key']} {lec} 변형문제 {st['have']}문항 (새로 {len(new)}, 새 문항 정답 번호 {dict(sorted(pos.items()))})")
    return not bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', nargs='?', choices=['list', 'show', 'check'], default='list')
    ap.add_argument('subject', nargs='?')
    ap.add_argument('lecture', nargs='?')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    if a.cmd != 'list':
        if not (a.subject and a.lecture):
            ap.error(f'{a.cmd} 에는 과목과 수업 번호가 필요합니다')
        if a.cmd == 'show':
            return show(a.subject, a.lecture)
        sys.exit(0 if check(a.subject, a.lecture) else 1)
    today = datetime.datetime.now(KST).strftime('%Y-%m-%d')
    rows = [r for s in jload(os.path.join(QUIZ, 'index.json')) if s.get('fill') for r in status(s, today)]
    if a.json:
        print(json.dumps([r for r in rows if r['need']], ensure_ascii=False))
        return
    for r in rows:
        print(f"{'[모자람 %d]' % r['need'] if r['need'] else '[OK]'} {r['key']} {r['lec']} {r['title']} — {r['have']}문항")
    print(f"모자란 수업 {sum(1 for r in rows if r['need'])}개, 문제 {sum(r['need'] for r in rows)}개")


if __name__ == '__main__':
    main()
