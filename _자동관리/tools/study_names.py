"""학습자료(정리본) PDF 이름을 「번호_수업명.pdf」 로 맞춘다 (사용자 요청, 2026-12-22 — 「학습자료(수업 후)」는 붙이지 않음).

    python3 _자동관리/tools/study_names.py        # 앱 현황 갱신(app-index.yml) 이 매번 돌림

예전 이름(…_학습자료.pdf, …_학습자료(수업 전|수업 후).pdf)으로 만들어진 파일(옛 study.py, 다른 사람의 오래된 브랜치)을 새 이름으로 바꾼다.
한 수업에 수업 후판이 있으면 수업 전판은 지운다(PDF 표지의 「수업 전 자료」 줄로 판단).
같은 폴더의 다른 자료(…_한장정리.pdf, …_1장요약.pdf, …_연습문제2.pdf)는 이름 뒤에 「_종류」가 붙어 있어 건드리지 않는다.
"""
import glob, os, re

OLD = re.compile(r'^(\d{2}[a-z]?_.*)_학습자료(\(수업 [전후]\))?\.pdf$')     # 예전 이름
NEW = re.compile(r'^\d{2}[a-z]?_[^_]+\.pdf$')                               # 번호_수업명.pdf


def is_study(x):
    """학습자료 과목 폴더의 파일 이름 x 가 정리본인가 (예전 이름도 인정)"""
    return bool(OLD.match(x) or NEW.match(x))


def stage(path):
    import pymupdf
    try:
        return 'pre' if '수업 전 자료' in pymupdf.open(path)[0].get_text() else 'post'
    except Exception:
        return None


def main():
    changed = 0
    for sdir in sorted(glob.glob('학습자료/*/*/')):
        by_lid = {}
        for x in sorted(os.listdir(sdir)):
            if is_study(x) and os.path.isfile(sdir + x):
                by_lid.setdefault(x.split('_')[0], []).append(x)
        for files in by_lid.values():
            if len(files) > 1:                                  # 수업 후판이 있으면 수업 전판은 필요 없음
                st = {x: stage(sdir + x) for x in files}
                if 'post' in st.values():
                    for x in [x for x in files if st[x] == 'pre']:
                        os.remove(sdir + x); files.remove(x); changed += 1
                        print(f'지움(수업 후판이 있음): {sdir}{x}')
            for x in files:
                m = OLD.match(x)
                if not m:
                    continue
                want = m.group(1) + '.pdf'
                if os.path.exists(sdir + want):                 # 같은 단계 파일이 둘: 예전 이름 쪽을 지움
                    os.remove(sdir + x); print(f'지움(중복): {sdir}{x}')
                else:
                    os.rename(sdir + x, sdir + want); print(f'이름 바꿈: {sdir}{x} → {want}')
                changed += 1
    print(f'학습자료 이름 정리: {changed}개 바뀜')


if __name__ == '__main__':
    main()
