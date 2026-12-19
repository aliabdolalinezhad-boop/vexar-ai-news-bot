# Vexar News Bot

VEXAR AI NEWS BOT is a Windows desktop app that reads gaming and entertainment news, translates and rewrites the text with AI (local or online), and publishes it to a Telegram channel. It has its own window with a custom title bar. Close hides the app to the system tray, so it keeps running in the background.

- **Author:** vegzam
- **Report bugs:** aliabdolalinezhad@gmail.com
- **GitHub:** https://github.com/vegzam
- **License:** MIT (see `LICENSE`). Third-party parts keep their own licenses (see `THIRD_PARTY_NOTICES.md`).

## How to install and run — English

1. Open the **Releases** page on GitHub and download `VexarAINewsBot_Setup.exe`.
2. Run `VexarAINewsBot_Setup.exe`. Windows asks for admin approval for a Defender exclusion; you can skip it.
3. Start **VEXAR AI NEWS BOT** from the Start menu or the desktop shortcut.
4. On first start, pick your language.
5. Open the **System** page. Add your Telegram bot token, channel ID and tags.
6. Choose the AI mode:
   - **Online models:** pick a provider, paste a free API key, press **Test connection**, then **Save model settings**.
   - **Local models:** pick model sizes, press **Save model settings**, then download the models.
7. Use **Run now** on the Dashboard to publish one article.
8. The **Close** button hides the app to the system tray. The app keeps running. Click the tray icon to open it again. Right-click the tray icon and choose **Quit** to stop the app.
9. If the app is already open and you start it again, the running window comes to the front. Only one copy runs.

## راهنمای نصب و اجرا — فارسی

1. صفحه **Releases** در گیت‌هاب را باز کنید و فایل `VexarAINewsBot_Setup.exe` را دانلود کنید.
2. فایل `VexarAINewsBot_Setup.exe` را اجرا کنید. ویندوز برای افزودن برنامه به استثناهای Defender اجازه ادمین می‌خواهد؛ می‌توانید رد کنید.
3. برنامه **VEXAR AI NEWS BOT** را از منوی Start یا میانبر دسکتاپ باز کنید.
4. در اولین اجرا، زبان خود را انتخاب کنید.
5. به صفحه **سیستم** بروید و توکن ربات تلگرام، آیدی کانال و هشتگ‌ها را وارد کنید.
6. حالت هوش مصنوعی را انتخاب کنید:
   - **مدل آنلاین:** سرویس‌دهنده را انتخاب کنید، کلید API رایگان را جای‌گذاری کنید، **تست اتصال** را بزنید و سپس **ذخیره تنظیمات مدل** را بزنید.
   - **مدل محلی:** اندازه مدل‌ها را انتخاب کنید، **ذخیره تنظیمات مدل** را بزنید و بعد مدل‌ها را دانلود کنید.
7. در داشبورد دکمه **اجرای خط تولید** را بزنید تا یک خبر منتشر شود.
8. دکمه **بستن** پنجره را در سینی سیستم (System Tray) پنهان می‌کند و برنامه در پس‌زمینه کار می‌کند. با کلیک روی آیکون سینی، پنجره دوباره باز می‌شود. برای بستن کامل، روی آیکون سینی کلیک راست کنید و **Quit** را بزنید.
9. اگر برنامه باز است و دوباره آن را اجرا کنید، پنجره فعلی به جلو می‌آید و نسخه دوم اجرا نمی‌شود.

## Установка и запуск — Русский

1. Откройте страницу **Releases** на GitHub и скачайте `VexarAINewsBot_Setup.exe`.
2. Запустите `VexarAINewsBot_Setup.exe`. Windows запросит права администратора для исключения в Defender; этот шаг можно пропустить.
3. Откройте **VEXAR AI NEWS BOT** из меню «Пуск» или с ярлыка на рабочем столе.
4. При первом запуске выберите язык.
5. Откройте страницу **Система** и укажите токен Telegram-бота, ID канала и теги.
6. Выберите режим ИИ:
   - **Онлайн-модели:** выберите провайдера, вставьте бесплатный API-ключ, нажмите **Проверить соединение**, затем **Сохранить настройки модели**.
   - **Локальные модели:** выберите размер моделей, нажмите **Сохранить настройки модели**, затем скачайте модели.
7. На панели управления нажмите **Запустить конвейер**, чтобы опубликовать одну новость.
8. Кнопка **Закрыть** скрывает окно в системный трей, и приложение продолжает работать в фоне. Нажмите на значок в трее, чтобы открыть окно снова. Для полного выхода нажмите правой кнопкой на значок в трее и выберите **Quit**.
9. Если приложение уже открыто и вы запускаете его снова, текущее окно выходит вперёд. Вторая копия не запускается.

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
