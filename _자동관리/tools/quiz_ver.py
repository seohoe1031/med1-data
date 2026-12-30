"""기출 풀이 앱 문제 은행(bank.json)에 내용 버전을 찍는다 (사용자 요청, 2026-12-30: 문제 내용이 바뀔 때도 화면의 「ver.」가 바뀌게).

- `v` = 문제 내용이 마지막으로 바뀐 시각(한국 시간 YYMMDDHHmm), `h` = 그때 내용의 지문.
- 내용이 `h` 와 다르면 `v` 를 지금으로 바꾼다. 같으면 손대지 않으므로 몇 번 돌려도 된다.
- 앱(quiz/app.html)은 화면 버전(VER)과 `v` 중 늦은 것을 보여 준다.
- 「앱 현황 갱신」 워크플로가 bank.json 이 바뀔 때마다 돌린다. 직접 bank.json 을 고쳤으면 커밋 전에 돌리면 바로 반영된다.
"""
import datetime
import glob
import hashlib
import json
import os

Q = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'quiz')


def digest(bank):
    body = {k: v for k, v in bank.items() if k not in ('v', 'h')}
    return hashlib.sha1(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def main():
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%y%m%d%H%M')
    for bp in sorted(glob.glob(os.path.join(Q, '*', 'bank.json'))):
        raw = open(bp, encoding='utf-8').read()
        bank = json.loads(raw)
        h = digest(bank)
        if bank.get('h') == h and bank.get('v'):
            continue
        second = raw.split('\n', 2)[1] if '\n' in raw else ''
        body = {k: v for k, v in bank.items() if k not in ('v', 'h')}
        with open(bp, 'w', encoding='utf-8') as f:
            json.dump({'v': now, 'h': h, **body}, f, ensure_ascii=False, indent=len(second) - len(second.lstrip()))
            if raw.endswith('\n'):
                f.write('\n')
        print('[%s] 내용 버전 %s' % (os.path.basename(os.path.dirname(bp)), now))


if __name__ == '__main__':
    main()
