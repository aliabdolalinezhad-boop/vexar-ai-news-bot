from __future__ import annotations

import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE_FILES = [ROOT / 'vexar_news_bot.py'] + sorted((ROOT / 'vexar').glob('*.py'))
README = ROOT / 'README.md'


def read_docx_text(path: Path) -> str:
    """Read text from a .docx file. Returns empty string if the file does not exist."""
    if not path.exists():
        return ''
    from docx import Document
    d = Document(path)
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts.extend(c.text for c in row.cells)
    return '\n'.join(parts)


def func_args(tree):
    out={}
    for n in ast.walk(tree):
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
            out[n.name]=[a.arg for a in n.args.args]
    return out


def main():
    code='\n'.join(p.read_text(encoding='utf-8') for p in CODE_FILES)
    args={}
    for p in CODE_FILES:
        args.update(func_args(ast.parse(p.read_text(encoding='utf-8'))))
    report=read_docx_text(README)
    checks=[]
    def check(name, ok, detail):
        checks.append({'check':name,'status':'PASS' if ok else 'FAIL','detail':detail})
    check('mark_sent signature', args.get('mark_sent') == ['entry_id','source','title','url','published_at'], str(args.get('mark_sent')))
    check('already_sent accepts URL', args.get('already_sent') == ['entry_id','url'], str(args.get('already_sent')))
    check('SQLite URL column', 'url TEXT' in code, 'url TEXT')
    check('SQLite published_at column', 'published_at TEXT' in code, 'published_at TEXT')
    check('Dedup OR by ID/URL', 'WHERE entry_id = ? OR url = ?' in code, 'OR query present')
    check('mark_sent called with URL/time', 'mark_sent, entry_id, source, title, link, published_at' in code, 'final call arguments present')
    check('No hard-coded Telegram token', not re.search(r'BOT_TOKEN\s*=\s*[A-Za-z0-9:_-]{25,}', code), 'token read from environment')
    check('Five final RSS sources', all(x in code for x in ['IGN','GameSpot','PCGamer','Variety','HollywoodReporter']), 'source list present')
    check('Old sources absent from report', not any(x in report for x in ['TechCrunch','The Verge','Ars Technica']), 'old-version sources absent')
    check('Farsi Cleaner claim absent', 'Farsi Cleaner' not in report and 'Cleaner Farsi' not in report, 'independent cleaner not claimed')
    check('Final chapter title', 'فصل چهارم: آزمون و نتایج پیاده‌سازی' in report, 'chapter 4 title aligned')
    check('Defense date absent', '26/6/1405' not in report and '26/06/1405' not in report, 'no fabricated defense date')
    check('Controlled-vs-live distinction', 'آزمون کنترل‌شده' in report and 'اجرای زنده' in report, 'report distinguishes evidence classes')
    check('Traceability matrix present', 'ردیابی ادعاها تا کد و شواهد آزمون' in report, 'crosswalk present')
    check('Code appendix evidence', 'پیوست ب- بخش‌های مهم کد نسخه نهایی' in report, 'appendix exists')
    check('Qwen reference', 'Qwen2.5-1.5B-Instruct' in report, 'model named')
    check('OPUS reference', 'Helsinki-NLP' in report, 'OPUS source present')
    check('pytest current result', '۱۲ تست PASS' in report or '12 تست PASS' in report, '12 current tests documented')
    check('Automatic repost disabled by default', 'ALLOW_REPOST = os.getenv("ALLOW_REPOST", "0") == "1"' in code, 'default false')
    check('Persian validation before publish', 'has_persian_text(final_title, 8)' in code and 'has_persian_text(final_body, 30)' in code, 'guard present')
    check('RSS fallback', 'source_summary = article_text or getattr(entry, "summary", "")' in code, 'fallback present')
    check('relative model configuration', 'str(MODEL_DIR / "mt5-en-fa")' in code and 'os.getenv("MODEL_MT5_EN_FA"' in code, 'relative/env model path')
    check('requirements present', (ROOT/'requirements.txt').exists(), 'requirements.txt')
    token_pattern = re.compile(r'\b\d{6,12}:[A-Za-z0-9_-]{20,}\b')
    log_files = list((ROOT / 'logs').glob('*.log')) if (ROOT / 'logs').exists() else []
    log_token_hits = any(token_pattern.search(f.read_text(encoding='utf-8', errors='ignore')) for f in log_files)
    check('No Telegram token in logs', not log_token_hits, 'log files are clean or absent')
    check('Secret redaction in logger', 'SecretRedactionFilter' in code and 'sanitize_log_file' in code, 'logger redaction implemented')
    out=ROOT/'evidence'/'submission_audit.json'; out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    fails=sum(x['status']=='FAIL' for x in checks)
    print(f'Submission audit: {len(checks)} checks | PASS={len(checks)-fails} | FAIL={fails}')
    for x in checks: print(f"{x['status']} | {x['check']} | {x['detail']}")
    return 1 if fails else 0

if __name__=='__main__': raise SystemExit(main())
