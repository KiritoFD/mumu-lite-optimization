import re, sys
for p in sys.argv[1:]:
    data = open(p, 'rb').read()
    hits = set()
    for enc in ('utf-16le', 'latin1'):
        s = data.decode(enc, 'ignore')
        for m in re.finditer(r'[ -~]{4,}', s):
            t = m.group(0)
            if re.search(r'MuMu|ScreenshotEnhanced|Screencap|TouchEnhanced|AdbLite|MaaTouch|Minitouch|nemu|Enhanced', t, re.I):
                hits.add(t[:200])
    print('===', p, len(hits))
    for h in sorted(hits)[:120]:
        print(h)
