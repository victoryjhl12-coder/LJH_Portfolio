"""푸터 알약 이미지의 실제 윤곽선 추출 → 프로필코딩.html 의 SHAPES 코드 생성

알약 이미지를 바꿨을 때 실행해서, 출력된 `var SHAPES = { ... };` 블록으로
프로필코딩.html 푸터 스크립트의 SHAPES 를 통째로 바꿔 넣으면 됩니다.

사용법 (v2 폴더에서):
    python tools/contour.py
    python tools/contour.py images/v2/pill-1.png images/v2/pill-2.png images/v2/pill-3.png images/v2/pill-4.png

- 인자를 주지 않으면 images/v2/pill-1~4.png 를 순서대로 읽습니다 (1 구름, 2 스마일, 3 하트, 4 동그라미).
- 인자로 준 순서가 곧 이미지 번호(1, 2, 3, 4…)가 됩니다.
- 8비트 RGBA, 비인터레이스 PNG 만 지원합니다 (PIL 등 외부 라이브러리 불필요).

방식: 알파(투명도) 40% 이상을 알약으로 보고, 몸통 중심에서 120개 방향으로 바깥 경계까지의 점을 구해
이미지 크기 대비 비율(0~1)로 저장합니다. 경계 바깥에 떨어져 있는 작은 잡티는 무시합니다.
"""
import math
import os
import struct
import sys
import zlib

THRESH = 102      # 알파 40% 이상을 알약으로 판단
N = 120           # 윤곽 점 개수
GAP = 25          # 경계 바깥으로 이 거리(px) 이상 비어 있으면 그 뒤의 잡티는 무시

LABELS = {1: '구름', 2: '스마일', 3: '하트', 4: '동그라미'}


def decode_alpha(path):
    """PNG 를 직접 풀어 각 줄의 알파 값만 반환"""
    data = open(path, 'rb').read()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise SystemExit(path + ': PNG 파일이 아닙니다')
    pos, idat = 8, b''
    w = h = 0
    while pos < len(data):
        n, kind = struct.unpack('>I4s', data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b'IHDR':
            w, h, bd, ct, _, _, il = struct.unpack('>IIBBBBB', body)
            if not (bd == 8 and ct == 6 and il == 0):
                raise SystemExit(path + ': 8비트 RGBA, 비인터레이스 PNG 만 지원합니다 (bitdepth=%d colortype=%d interlace=%d)' % (bd, ct, il))
        elif kind == b'IDAT':
            idat += body
        pos += 12 + n
    raw = zlib.decompress(idat)
    bpp, stride = 4, w * 4
    prev = bytearray(stride)
    alpha = []
    p = 0
    for _ in range(h):
        f = raw[p]; p += 1
        row = bytearray(raw[p:p + stride]); p += stride
        if f == 1:      # Sub
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 255
        elif f == 2:    # Up
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 255
        elif f == 3:    # Average
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev[i]) >> 1)) & 255
        elif f == 4:    # Paeth
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 255
        alpha.append(bytes(row[3::4]))
        prev = row
    return w, h, alpha


def contour(w, h, alpha):
    """몸통 중심에서 N 방향으로 바깥 경계까지의 점 (이미지 크기 대비 비율)"""
    sx = sy = cnt = 0
    for y in range(0, h, 2):
        r = alpha[y]
        for x in range(0, w, 2):
            if r[x] >= THRESH:
                sx += x; sy += y; cnt += 1
    if not cnt:
        raise SystemExit('불투명한 부분이 없습니다')
    cx, cy = sx / cnt, sy / cnt
    pts = []
    for k in range(N):
        t = 2 * math.pi * k / N
        dx, dy = math.cos(t), math.sin(t)
        last, empty, seen, r = 0.0, 0, False, 0.0
        while True:
            r += 1.0
            x, y = int(round(cx + dx * r)), int(round(cy + dy * r))
            if x < 0 or y < 0 or x >= w or y >= h:
                break
            if alpha[y][x] >= THRESH:
                last, empty, seen = r, 0, True
            elif seen:
                empty += 1
                if empty > GAP:
                    break
        pts.append(((cx + dx * last) / w, (cy + dy * last) / h))
    return pts


def num(v):
    s = '%.3f' % v
    return s[1:] if s.startswith('0.') else s   # 0.172 → .172 (코드 길이 줄이기)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    paths = sys.argv[1:] or [os.path.join(here, '..', 'images', 'v2', 'pill-%d.png' % i) for i in range(1, 5)]
    lines = [
        '    // 알약 이미지 4종의 실제 윤곽선 (PNG 투명도 40%% 이상 경계, %d점, 이미지 크기 대비 x,y 비율을 번갈아 나열)' % N,
        '    // 이미지 번호: 1 구름, 2 스마일, 3 하트, 4 동그라미 — 이미지를 바꾸면 tools/contour.py 로 다시 추출',
        '    var SHAPES = {',
    ]
    for i, path in enumerate(paths, 1):
        w, h, a = decode_alpha(path)
        pts = contour(w, h, a)
        flat = ','.join(num(x) + ',' + num(y) for x, y in pts)
        comma = ',' if i < len(paths) else ''
        lines.append('      %d: [%s]%s   // %s' % (i, flat, comma, LABELS.get(i, os.path.basename(path))))
        xs = [x for x, _ in pts]; ys = [y for _, y in pts]
        print('%s: %dx%d, 알약 범위 x %.3f~%.3f, y %.3f~%.3f' % (os.path.basename(path), w, h, min(xs), max(xs), min(ys), max(ys)), file=sys.stderr)
    lines.append('    };')
    sys.stdout.reconfigure(encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
