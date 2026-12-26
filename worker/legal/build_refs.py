#!/usr/bin/env python3
"""legalize-kr 저장소에서 AI 상담용 법 조문을 뽑아 worker/legal_refs.js 로 저장한다.
사용: python3 build_refs.py [legalize-kr 폴더]  (폴더가 없으면 필요한 법만 얕게 내려받음)"""
import json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "legal_refs.js")
REPO = "https://github.com/legalize-kr/legalize-kr.git"
MAX_ART = 1500  # 조문 하나당 최대 글자 수 (너무 긴 조문은 앞부분만)

def ensure_repo(targets, path=None):
    if path and os.path.isdir(path):
        return path
    d = tempfile.mkdtemp(prefix="lkr-")
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--sparse", REPO, d], check=True)
    dirs = sorted({os.path.dirname(t["path"]) for t in targets})
    subprocess.run(["git", "-C", d, "sparse-checkout", "set", *dirs], check=True)
    return d

def meta(text):
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    out = {}
    for line in (m.group(1).splitlines() if m else []):
        if ":" in line and not line.startswith(" ") and not line.startswith("-"):
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip("'\"")
    return out

def article(text, no):
    pat = re.compile(r"^#{2,6} 제" + re.escape(no) + r"조 \(([^)]*)\)\s*$", re.M)
    m = pat.search(text)
    if not m:
        return None, None
    rest = text[m.end():]
    nxt = re.search(r"^#{1,6} ", rest, re.M)
    body = rest[: nxt.start()] if nxt else rest
    body = re.sub(r"\n{2,}", "\n", body).strip()
    body = re.sub(r"<[^>]+>", "", body).replace("**", "")
    if len(body) > MAX_ART:
        body = body[:MAX_ART].rsplit("\n", 1)[0] + "\n(이하 생략)"
    return m.group(1), body

def main():
    cfg = json.load(open(os.path.join(HERE, "targets.json"), encoding="utf-8"))
    root = ensure_repo(cfg["laws"], sys.argv[1] if len(sys.argv) > 1 else None)
    parts, missing, items = [], [], []
    for t in cfg["laws"]:
        text = open(os.path.join(root, t["path"]), encoding="utf-8").read()
        md = meta(text)
        name = md.get("제목", t["path"].split("/")[1])
        for no in t["articles"]:
            title, body = article(text, no)
            if body is None:
                missing.append(f"{name} 제{no}조")
                continue
            parts.append(f"[{name} 제{no}조({title}) · 시행 {md.get('시행일자','?')}]\n{body}")
            items.append({"key": f"{t.get('key', name)}{no}", "text": parts[-1]})
    if missing:
        print("찾지 못한 조문:", ", ".join(missing), file=sys.stderr)
        sys.exit(1)
    kb = "\n\n".join(parts).replace("\\", "\\\\").replace("`", "'").replace("${", "$ {")
    js = ("// 자동 생성 파일 - 직접 고치지 말고 worker/legal/targets.json 을 고친 뒤 build_refs.py 를 실행하세요.\n"
          "// 출처: legalize-kr (국가법령정보센터 OpenAPI 원문), https://github.com/legalize-kr/legalize-kr\n"
          f"export const LEGAL_REFS = `\n[법령 원문 — 아래 조문만 번호를 들어 인용할 수 있음]\n{kb}\n`;\n"
          f"export const LEGAL_REF_LIST = {json.dumps(items, ensure_ascii=False, indent=0)};\n")
    open(OUT, "w", encoding="utf-8").write(js)
    print(f"조문 {len(parts)}개 → {os.path.relpath(OUT)} ({len(js)}자)")

if __name__ == "__main__":
    main()
