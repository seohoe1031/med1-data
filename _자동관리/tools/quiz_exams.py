"""분류된 기출 → 기출 풀이 앱 기출 탭(bank.json 의 k='p' 문항).

`_자동관리/분류/<과목>/*.json`(수업), `_자동관리/해설/<과목>/*.json`(정답·해설),
작업 폴더(원본 PDF 추출 + 작업기록 fixes.json — 문제지와 같은 글)에서 문항 글·보기·그림을 읽어
`_자동관리/quiz/<과목키>/bank.json` 의 기출(k='p')과 `exams`(시험 목록)를 통째로 새로 만든다.
- 변형문제·연습문제(k≠'p')는 그대로 둔다. 그림은 `quiz/<과목키>/img/<시험x>-<번호>-<k>.png`.
- 시험 x = 시험id 앞 6자리(예 241106). exams[].t 는 「2024 (11/6)」 꼴 — quiz_sync_lectures.py 가 이 날짜로 분류 파일을 찾는다.
- 수업 번호: 과목정보 merged_into → quiz/index.json 의 alias. 수업 이름은 과목정보(show_name 우선).
- 정답이 없고 주관식 답(answer_text)도 없는 문항(원본에 그림·보기가 빠진 문항)은 넣지 않고 알린다.
- 정답·해설은 해설 JSON 그대로(지어내지 않음).

    python3 _자동관리/tools/quiz_exams.py <과목키> [<과목키> …]
"""
import glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, '_자동관리', 'tools'))
import build_lectures as BL  # noqa: E402  (ensure_work, 작업 폴더 재생성)
import quiz_practice as QP  # noqa: E402  (clean: <sup>/<sub> → 유니코드 첨자)
B = BL.B
A = os.path.join(ROOT, '_자동관리')
NO_STEM = '(문항 지문 없음 — 원본 PDF에 지문이 비어 있습니다)'   # 문제지(build.build_q)와 같은 문구


def stem_parts(q):
    """build.build_q 와 같은 규칙으로 문항 글(지문·회색 상자)과 그림 파일을 뽑는다."""
    n = q['n']
    fx = B.FX
    prose = set(fx.get('prose_boxes', []))
    out, figs = [], []

    def box(lines, is_prose, sp=()):
        h = B.box_html(n, lines, is_prose, sp)
        if not h:
            return
        paras = re.findall(r'<p[^>]*>(.*?)</p>', h, flags=re.S)
        out.append('\n'.join(QP.clean(p.replace('&nbsp;', ' ')) for p in paras))

    for bi, b in enumerate(q['blocks']):
        tag = f's{bi}'
        if b['t'] == 'fig':
            figs.append(os.path.join(B.FIG, b['file']))
        elif b['t'] == 'box':
            box(B.drop(n, tag, b['lines']), n in prose, B.spaces(n, tag))
        else:
            lines = b['lines']
            dl = set(fx.get('drop_lines', {}).get(f'{n}/{tag}', []))
            cut = fx.get('split_box', {}).get(f'{n}/{tag}')
            segs = ([('t', 0, cut[0]), ('x', cut[0], cut[1]), ('t', cut[1], len(lines))] if cut else [('t', 0, len(lines))])
            for kind, a, z in segs:
                ls = [(i, lines[i]) for i in range(a, z) if i not in dl]
                if not ls:
                    continue
                idxmap = {orig: k for k, (orig, _) in enumerate(ls)}
                sp = {idxmap[i] for i in B.spaces(n, tag) if i in idxmap and i + 1 in idxmap}
                if kind == 'x':
                    box([l for _, l in ls], True, sp)
                else:
                    out.append(QP.clean(B.text(B.apply_fixes(n, 'stem', B.join_lines([l for _, l in ls], sp)))))
        for e in fx.get('extra_figs', {}).get(str(n), []):
            if e.get('after_block') == bi:
                figs.append(extra_path(n, e))
    for e in fx.get('extra_figs', {}).get(str(n), []):
        if e.get('after_block') is None:
            figs.append(extra_path(n, e))
    for ml in fx.get('media', {}).get(str(n), []):
        out.append(ml)
    return out, figs


def extra_path(n, spec):
    h = B.extra_fig(n, spec)
    return os.path.join(B.FIG, os.path.basename(re.search(r'src="([^"]+)"', h).group(1)))


def choices(q):
    n = q['n']
    rg = B.FX.get('regroup', {}).get(str(n), {})
    opts, figs = [], []
    for i, c in enumerate(q['choices']):
        idx = i + 1
        lines = B.drop(n, f'c{idx}', rg.get(str(idx), c['lines']))
        s = QP.clean(B.text(B.apply_fixes(n, f'c{idx}', B.join_lines(lines, B.spaces(n, f'c{idx}')))))
        if c.get('label'):
            s = (s + ' ' + QP.clean(B.text(B.apply_fixes(n, f'l{idx}', c['label'])))).strip()
        if c['figs']:
            figs += [(idx, os.path.join(B.FIG, f)) for f in c['figs']]
            if not s:
                s = f'그림 {B.CIRCLE[i]}'
        opts.append(s or '(원본 PDF에 이 보기의 내용이 비어 있음)')
    return opts, figs


def small(src, maxw=1100):
    """휴대폰 앱용: 너비 1100px 이하로 줄인다(원본 추출 그림은 수천 px)."""
    from PIL import Image
    im = Image.open(src)
    if im.mode in ('RGBA', 'LA', 'P'):
        bg = Image.new('RGB', im.size, 'white')
        bg.paste(im.convert('RGBA'), mask=im.convert('RGBA').split()[-1])
        im = bg
    im = im.convert('RGB')
    if im.width > maxw:
        im = im.resize((maxw, round(im.height * maxw / im.width)), Image.LANCZOS)
    return im


def save(im, base):
    """PNG(흑백이면 회색조, 아니면 256색)과 JPEG(품질 85) 중 작은 쪽으로 저장. 파일 이름을 돌려준다."""
    import io
    from PIL import ImageChops
    r, g, b = im.split()
    gray = not ImageChops.difference(r, g).getbbox() and not ImageChops.difference(g, b).getbbox()
    pn, jp = io.BytesIO(), io.BytesIO()
    (im.convert('L') if gray else im.quantize(256)).save(pn, 'PNG', optimize=True)
    im.save(jp, 'JPEG', quality=85, optimize=True)
    ext, buf = ('.png', pn) if pn.tell() <= jp.tell() * 1.2 else ('.jpg', jp)
    open(base + ext, 'wb').write(buf.getvalue())
    return os.path.basename(base) + ext


def labeled(im, mark):
    from PIL import Image, ImageDraw, ImageFont
    size = max(28, im.width // 18)
    font = ImageFont.truetype(os.path.join(A, 'fonts', 'AppleSDGothicNeo-SemiBold.ttf'), size)
    band = int(size * 1.5)
    out = Image.new('RGB', (im.width, im.height + band), 'white')
    out.paste(im, (0, band))
    ImageDraw.Draw(out).text((size // 3, band // 2), mark, font=font, fill=(26, 79, 138), anchor='lm')
    return out


def lecture_map(subj, ent):
    info = json.load(open(os.path.join(A, '과목정보', subj + '.json'), encoding='utf-8'))
    merged = {l['id']: l['merged_into'] for l in info['lectures'] if l.get('merged_into')}
    alias = ent.get('alias', {})
    names, profs = {}, {}
    for l in info['lectures']:
        names[l['id']] = l.get('show_name') or l['name']
        ys = sorted(l.get('profs', {}))
        profs[l['id']] = '·'.join(l['profs'][ys[-1]]) if ys else ''
    conv = lambda lec: alias.get(merged.get(lec, lec), merged.get(lec, lec))
    return conv, names, profs


def main(subj):
    idx_path = os.path.join(A, 'quiz', 'index.json')
    index = json.load(open(idx_path, encoding='utf-8'))
    ent = next(s for s in index if s['key'] == subj)
    conv, names, profs = lecture_map(subj, ent)
    bp = os.path.join(A, 'quiz', subj, 'bank.json')
    bank = json.load(open(bp, encoding='utf-8')) if os.path.exists(bp) else {'lectures': [], 'items': []}
    imgdir = os.path.join(A, 'quiz', subj, 'img')
    os.makedirs(imgdir, exist_ok=True)
    for f in glob.glob(os.path.join(imgdir, '[0-9]' * 6 + '-*')):   # 이 도구가 만든 그림만 지우고 다시
        os.remove(f)

    exams, items, skipped = [], [], []
    for cp in sorted(glob.glob(os.path.join(A, '분류', subj, '*.json'))):
        cls = json.load(open(cp, encoding='utf-8'))
        ex = cls['exam']
        ans = json.load(open(os.path.join(A, '해설', subj, os.path.basename(cp)), encoding='utf-8'))['questions']
        x = ex['id'][:6]
        m = re.match(r'(\d{4})-(\d{2})-(\d{2})', ex['date'])
        label = f"{m.group(1)} ({int(m.group(2))}/{int(m.group(3))})" + (' 필기본 수록' if '필기본' in ex['id'] else '')
        exams.append({'x': x, 't': label})
        work = BL.ensure_work(subj, ex)
        B.load(work)
        for q in B.P:
            n = str(q['n'])
            c, a = cls['questions'].get(n), ans.get(n)
            if not c or not a:
                skipped.append(f'{x}-{n}(분류·해설 없음)')
                continue
            parts, figs = stem_parts(q)
            opts, cfigs = choices(q)
            it = {'id': f'{x}-{n}', 'k': 'p', 'l': conv(c['lecture']), 'y': str(ex['year']), 'x': x, 'n': int(n),
                  'au': c.get('author') or '', 'q': '\n'.join(p for p in parts if p) or NO_STEM,
                  'o': opts, 'a': [int(v) for v in a.get('answer') or []], 'e': a.get('explanation', '')}
            if not it['a']:
                if (a.get('answer_text') or '').strip():
                    it['o'], it['sa'] = [], a['answer_text'].strip()
                else:
                    skipped.append(f'{x}-{n}(정답 없음 — 원본에 그림·보기 빠짐)')
                    continue
            elif not opts or any(not 1 <= v <= len(opts) for v in it['a']):
                skipped.append(f'{x}-{n}(보기 {len(opts)}개, 정답 {it["a"]})')
                continue
            imgs = []
            for k, (ci, src) in enumerate([(None, p) for p in figs] + cfigs, 1):
                # 보기 그림: 앱은 그림을 보기 위에 차례로 보여 주므로 왼쪽 위에 ①~⑤ 를 찍는다
                im = small(src) if ci is None else labeled(small(src), B.CIRCLE[ci - 1])
                imgs.append(save(im, os.path.join(imgdir, f'{x}-{n}-{k}')))
            it['img'] = imgs
            items.append(it)

    have = {l['id']: l for l in bank['lectures']}
    for it in items:
        if it['l'] not in have:
            have[it['l']] = {'id': it['l'], 't': names.get(it['l'], it['l']), 'key': '', 'pr': ''}
    for l in have.values():
        if not l.get('pr'):
            l['pr'] = profs.get(l['id'], '')
    new = {'exams': exams, 'lectures': sorted(have.values(), key=lambda l: l['id']),
           'items': items + [i for i in bank['items'] if i.get('k') != 'p']}
    json.dump(new, open(bp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    ids = sorted(set(ent.get('lectures', [])) | set(have))
    ent['lectures'] = ids
    ent['sync_lectures'] = True
    json.dump(index, open(idx_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'{subj}: 시험 {len(exams)}개 · 기출 {len(items)}문항 · 수업 {len(have)}개')
    if skipped:
        print('  넣지 않음:', ', '.join(skipped))
    return len(exams), len(items), skipped


if __name__ == '__main__':
    for s in sys.argv[1:]:
        main(s)
