# HAZER Pro Ultra

**مرکز کنترل فارسی برای ویندوز، اندروید و iOS**

این مخزن به‌صورت Monorepo سازمان‌دهی شده است. نسخه پایدار دسکتاپ ۶.۰ حفظ شده و اپ موبایل و API ابری در پوشه‌های جدا توسعه داده می‌شوند.

## ساختار پوشه‌ها

- `desktop/` — برنامه ویندوز با Python
- `mobile/` — برنامه اندروید و iOS با Expo و React Native
- `backend/` — API مشترک با FastAPI و SQLAlchemy
- `shared/` — قراردادهای داده و نسخه پشتیبان
- `docs/` — معماری، API و راهنمای استقرار
- `.github/workflows/` — گردش‌کارهای ساخت و آزمون

فایل‌های ریشه مانند `hazer_bot.py` و `run.bat` برای سازگاری با دستورهای قبلی باقی مانده‌اند؛ سورس اصلی دسکتاپ اکنون در پوشه `desktop/` قرار دارد.

## دسکتاپ

پیش‌نیاز: Windows 10/11، Python 3.10+ و Microsoft Edge.

```powershell
python -m pip install -r desktop/requirements.txt
python desktop/hazer_bot.py
```

برای ساخت EXE فایل `desktop/build.bat` را اجرا کنید.

## موبایل

پیش‌نیاز: Node.js 22 و npm.

```powershell
cd mobile
Copy-Item .env.example .env
npm install
npx expo start
```

آدرس API را در `EXPO_PUBLIC_API_BASE_URL` قرار دهید. برای گوشی واقعی، به‌جای localhost از IP رایانه در شبکه یا دامنه HTTPS استفاده کنید.

امکانات فعلی موبایل:
- ثبت‌نام و ورود با ایمیل و گذرواژه
- داشبورد فارسی و راست‌چین
- مدیریت گروه‌ها، نظرسنجی‌ها، زمان‌بندی، قوانین و گزارش‌ها
- ۱۰ تم قابل انتخاب
- آزمایش قانون کلیدواژه با اولویت کلمات ممنوع، بدون انجام هیچ اقدام واقعی
- مرکز اعلان، ثبت توکن Push و درخواست اعلان آزمایشی
- خروجی و بازیابی فایل JSON

ساخت APK/AAB و iOS با EAS انجام می‌شود. برای توزیع iOS به حساب و گواهی Apple Developer نیاز است. جزئیات در `mobile/README.md` آمده است.

## بک‌اند

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

مستندات API: `http://localhost:8000/docs`

یا از ریشه مخزن با Docker Compose اجرا کنید:

```powershell
$env:HAZER_JWT_SECRET = "یک-کلید-تصادفی-طولانی"
docker compose up --build
```

اولین حساب ثبت‌شده مدیر اولیه می‌شود. تعیین نقش و جداسازی داده کاربران در سرور انجام می‌شود؛ کاربران عادی فقط اطلاعات خودشان را می‌بینند و مدیر به آمار کلی سامانه دسترسی دارد.

## امنیت و محدودیت‌های فعلی

- گذرواژه‌ها با Argon2 هش می‌شوند و API از JWT کوتاه‌عمر استفاده می‌کند.
- بازیابی گذرواژه به SMTP پیکربندی‌شده نیاز دارد.
- فایل‌های محرمانه، کلیدها و نسخه‌های پشتیبان را در Git قرار ندهید.
- برای انتشار عمومی PostgreSQL، HTTPS، CORS محدود، JWT قوی، SMTP، پشتیبان دیتابیس و اعتبارنامه‌های Push لازم است.
- اپ موبایل مدیریت تنظیمات انجام می‌دهد و رأی ثبت نمی‌کند.
- اتصال زنده Rubika/Shad هنوز پیاده‌سازی و آزمایش نشده است.
- همگام‌سازی ابری دسکتاپ هنوز فعال نیست؛ Adapter دسکتاپ باید جداگانه پیاده‌سازی و تست شود.

## آزمون‌ها

بک‌اند:
```powershell
cd backend
pip install -r requirements.txt
pytest -q
```

موبایل:
```powershell
cd mobile
npm install
npm run typecheck
npm run export:android
```

GitHub Actions آزمون بک‌اند و بررسی TypeScript/خروجی Expo را اجرا می‌کند. تا پیش از موفقیت Workflow، ادعای بیلد موفق یا آماده انتشار نداریم.

راهنماها: `docs/ARCHITECTURE_FA.md`، `docs/API_FA.md`، `docs/DEPLOYMENT_FA.md` و `mobile/README.md`.

نسخه مبنای دسکتاپ: **6.0.0**.
