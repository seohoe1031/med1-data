"""시험이 1차·2차로 나뉜 과목(예: 정신건강의학)에 GitHub 에서 범위를 골라 들어가는 폴더를 만든다.

문제지·해설지·학습자료의 과목 폴더 맨 위에 「0. 1차 범위 (01~31강)」「0. 2차 범위 (32~52강)」 폴더가 생기고,
그 안 README.md 에 그 범위 수업의 문제지·정답해설·변형문제·학습자료·전사본 링크가 표로 정리된다.
파일은 옮기지 않는다(앱·워크플로·공유 링크가 지금 경로를 그대로 쓰므로). README 만 만든다.

범위는 _자동관리/quiz/index.json 의 terms(기출 풀이 앱과 같은 정의)를 gichul_index.json 에서 읽는다.
usage: python3 _자동관리/tools/term_nav.py     (make_app_index.py 다음에 — app-index.yml 이 돌린다)
"""
import glob, json, os, re, shutil, sys
from datetime import date
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import subjects as SJ  # noqa: E402

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))   # 저장소 맨 위
TOPS = ('문제지', '해설지', '학습자료')
NAV = re.compile(r'^0\. .*범위 \(')          # 이 프로그램이 만든 폴더 이름
WD = '월화수목금토일'


def term_of(terms, lid):
    for i, t in enumerate(terms):
        if not t.get('to') or lid <= t['to']:
            return i
    return len(terms) - 1


def short(t):
    return t['t'].replace(' 시험', '').strip()


def md_day(d):
    if not d:
        return ''
    y, m, dd = map(int, d.split('-'))
    return f'{m}/{dd}({WD[date(y, m, dd).weekday()]})'


def nav_name(t):
    """목차 폴더 이름 — 앱의 「범위 폴더」 링크도 같은 규칙(KTERM.nav)"""
    return f"0. {short(t)} 범위 ({t.get('a', '')}~{t.get('b', '')}강)"


def link(text, path):
    """README 가 있는 곳(<위>/<학기>/<과목>/<범위>/)에서 저장소 맨 위까지 ../ 네 번"""
    return f'[{text}](../../../../{quote(path)})'


def main():
    idx = json.load(open('_자동관리/app/gichul_index.json', encoding='utf-8'))
    made = set()
    for S in idx['subjects']:
        terms = S.get('terms') or []
        SF = SJ.folder(S['subject'])
        info_p = f"_자동관리/과목정보/{SJ.key(S['subject'])}.json"
        merged = set()
        if os.path.exists(info_p):
            merged = {L['id'] for L in json.load(open(info_p, encoding='utf-8'))['lectures'] if L.get('merged_into')}
        if not terms:
            continue
        groups = [[] for _ in terms]
        for L in S['lectures']:
            if L['id'] in merged:
                continue
            groups[term_of(terms, L['id'])].append(L)
        names = []
        for i, t in enumerate(terms):
            ls = groups[i]
            names.append(nav_name(t))
        for i, t in enumerate(terms):
            ls = groups[i]
            if not ls or not t.get('a'):
                continue
            nq = sum(sum((L.get('n') or {}).values()) for L in ls)
            other = ' · '.join(f'[{short(terms[j])} 범위]({quote("../" + names[j])})'
                               for j in range(len(terms)) if j != i and groups[j])
            out = [f"# {S['name']} {short(t)} 범위 — {t['a']}~{t['b']}강",
                   '',
                   f"{t['t']} {md_day(t.get('d'))} · 수업 {len(ls)}개 · 기출 {nq}문항" + (f' · 다른 범위: {other}' if other else ''),
                   '',
                   '| 수업 | 기출 | 문제지 | 정답·해설 | 변형문제 | 학습자료 | 전사본 |',
                   '|---|---:|---|---|---|---|---|']
            for L in ls:
                n = sum((L.get('n') or {}).values())
                nm = L.get('show') or L['name']
                tag = ' (실습·미출제)' if L.get('exam') is False else ''
                cells = [
                    f"{L['id']}. {nm}{tag}",
                    str(n) if n else '',
                    link('문제지', L['q']) if L.get('q') else '',
                    link('정답·해설', L['a']) if L.get('a') else '',
                    ' '.join(x for x in (link('문제', L['pq']) if L.get('pq') else '',
                                         link('정답·해설', L['pa']) if L.get('pa') else '') if x),
                    link('학습자료', L['s']) if L.get('s') else '',
                    link(f"{len(L['tx'])}개", L['dir'] + '/전사본') if L.get('tx') and L.get('dir') else '',
                ]
                out.append('| ' + ' | '.join(c.replace('|', '/') for c in cells) + ' |')
            out += ['', '이 폴더는 범위별로 골라 보기 위한 목차입니다. 파일은 그대로 위 폴더(과목 폴더)에 있어요.',
                    '수업이나 파일이 바뀌면 「앱 현황 갱신」이 자동으로 다시 만듭니다.', '']
            text = '\n'.join(out)
            for top in TOPS:
                if not os.path.isdir(f'{top}/{SF}'):
                    continue
                d = f'{top}/{SF}/{names[i]}'
                os.makedirs(d, exist_ok=True)
                p = f'{d}/README.md'
                if not os.path.exists(p) or open(p, encoding='utf-8').read() != text:
                    open(p, 'w', encoding='utf-8').write(text)
                    print('만듦', p)
                made.add(d)
    # 범위가 바뀌었거나 없어진 과목의 옛 목차 폴더 지우기 (이 프로그램이 만든 이름만, README 만 있을 때만)
    for top in TOPS:
        for d in glob.glob(f'{top}/*/*/0. *'):
            if os.path.isdir(d) and NAV.match(os.path.basename(d)) and d not in made \
                    and set(os.listdir(d)) <= {'README.md'}:
                shutil.rmtree(d)
                print('지움', d)


if __name__ == '__main__':
    main()
