# Vexar News Bot

## Desktop app (Windows)

- **Author:** vegzam
- **Report bugs:** aliabdolalinezhad@gmail.com
- **GitHub:** https://github.com/vegzam
- **Windows installer:** download `VexarAINewsBot_Setup.exe` from the GitHub Releases page.

The desktop app opens its own window with a custom title bar. Close hides the app to the system tray, so it keeps running in the background. Open the app again to bring the running window back.

## درباره پروژه

Vexar یک نمونه عملی از «عامل هوشمند محتوا» است؛ یعنی برنامه‌ای که مراحل دریافت خبر، کنترل وضعیت، پردازش متن و انتشار را به‌صورت خودکار orchestrate می‌کند. پروژه مدل زبانی جدیدی آموزش نمی‌دهد؛ از مدل‌های موجود به‌عنوان اجزای محلی Pipeline استفاده می‌کند.

## امکانات نسخه نهایی

- دریافت خبر از RSS از پنج منبع تعریف‌شده در کد: IGN، GameSpot، PC Gamer، Variety و The Hollywood Reporter
- دسته‌بندی Gaming، PlayStation، PC و Hollywood
- مرتب‌سازی خبرها بر اساس زمان انتشار RSS
- جلوگیری از تکرار با `entry_id` یا URL
- ثبت منبع، شناسه، عنوان، URL، `fetched_at` و `published_at` در SQLite
- استخراج متن و تصویر از صفحه HTML
- استخراج تصویر از فیلدهای رایج RSS در صورت نبود تصویر HTML
- استفاده از خلاصه RSS به‌عنوان fallback در صورت خطای صفحه یا خالی بودن متن استخراج‌شده
- ترجمه محلی با MT5 و سپس OPUS به‌عنوان fallback
- نرمال‌سازی ساده اصطلاحات از طریق دیکشنری `TERM_FIXES`
- بازنویسی محلی با Qwen2.5-1.5B-Instruct
- اعتبارسنجی خروجی فارسی قبل از انتشار
- ارسال متن یا تصویر + کپشن HTML به Telegram
- نمایش وضعیت مراحل پردازش در Telegram
- `/start`، `/news`، `/auto` و `/status`
- ثبت آمار اجرای Pipeline و لاگ فایل
- جلوگیری از بازنشر خودکار خبر تکراری در تنظیمات پیش‌فرض (`ALLOW_REPOST=0`)

## ساختار

```text
Vexar_Final_Project/
├── vexar_news_bot.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── TEST_PLAN.md
├── REVIEW_CHECKLIST.md
├── PROFESSOR_REVIEW_MATRIX.md
├── LIVE_RUN_GUIDE.md
├── tests/
│   ├── __init__.py
│   ├── test_core.py
│   ├── test_verification.py
│   ├── verification_run.py
│   ├── live_evidence.py
│   ├── system_info.py
│   └── submission_audit.py
├── docs/
│   ├── architecture_vexar.png
│   └── FINAL_NOTES.md
├── evidence/
└── models/
```

## نصب در Windows / Python 3.13

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## تنظیم Token و مدل‌ها

از `.env.example` یک `.env` بساز و Token ربات را فقط داخل `.env` قرار بده. Token در کد منبع، README، گزارش یا Git ثبت نمی‌شود.

مسیر مدل‌ها به‌صورت نسبی تعریف شده است:

```text
models/mt5-en-fa/
models/opus-mt-en-fa/
models/qwen2.5-1.5b-instruct/
```

در صورت نیاز مسیر هر مدل از طریق Environment Variable قابل تغییر است.

## اجرا

```powershell
python vexar_news_bot.py
```

## دستورات Telegram

```text
/start
/news
/news gaming
/news playstation
/news pc
/news hollywood
/auto
/status
```

## تست خودکار

```powershell
pytest -q
python tests/verification_run.py
```

تست‌های خودکار منطق SQLite، dedup، استخراج متن و تصویر، مسیر fallback، ساخت خروجی فارسی، Publisher، handlerهای دستورات و کنترل `/auto` را بررسی می‌کنند. Adapterهای تست برای مدل و Telegram فقط برای آزمون کنترل‌شده هستند و جای اجرای واقعی مدل/شبکه را نمی‌گیرند.

## اجرای واقعی و جمع‌آوری شواهد

راهنمای کامل اجرای واقعی روی سیستم هدف در `LIVE_RUN_GUIDE.md` است. برای تحویل به استاد، نتایج واقعی Telegram، مدل‌های محلی و RSS اینترنتی باید از همان سیستم اجرا و در گزارش ثبت شوند.

## سیاست Dedup

در نسخه تحویلی، `ALLOW_REPOST=0` است. بنابراین پس از ثبت و انتشار یک خبر، دریافت دوباره همان `entry_id` یا همان URL به‌عنوان duplicate شناسایی می‌شود و انتشار دوم انجام نمی‌شود. قابلیت بازنشر تصادفی فقط در صورت تنظیم دستی `ALLOW_REPOST=1` فعال می‌شود.

## محدودیت‌های واقعی

کیفیت ترجمه و بازنویسی به مدل محلی وابسته است. برخی سایت‌ها ممکن است دسترسی مستقیم صفحه را محدود کنند. اجرای مدل‌های محلی روی CPU نیز می‌تواند زمان پردازش را افزایش دهد. پروژه ادعای ارائه الگوریتم جدید برای ترجمه یا LLM ندارد و تمرکز آن بر یکپارچه‌سازی اجزای موجود است.

## اجرای واقعی برای تولید شواهد استاد
برای اجرای واقعی روی سیستم هدف و تولید فایل evidence:

```powershell
python tests/live_evidence.py --category gaming --count 20 --publish
```

این اجرا از RSS اینترنتی و وزن‌های واقعی مدل استفاده می‌کند و در حالت `--publish` ارسال واقعی Telegram و سپس آزمون Duplicate روی همان خبر را انجام می‌دهد. خروجی در `evidence/live/` ذخیره می‌شود. این فایل‌ها را بعد از اجرای واقعی به‌عنوان شواهد نسخه نهایی نگه دار.


## امنیت لاگ
نسخه نهایی Logger را قبل از استفاده، از توکن‌های Telegram در `logs/vexar.log` پاک می‌کند و خود لاگر نیز رشته‌های token-like را redaction می‌کند. فایل `.env` و لاگ‌های شخصی هرگز نباید در ZIP یا Git قرار گیرند.

## بررسی امنیت و شواهد زنده
```powershell
python tests/security_audit.py
python tests/live_evidence.py --category gaming --count 20 --publish
python tests/verify_live_evidence.py
```
پس از موفقیت اجرای زنده، `evidence/live/live_run_results.json` منبع اصلی اعداد واقعی فصل چهارم است. برای وارد کردن خودکار نتایج واقعی به گزارش: `python tests/update_report_with_live.py`.
