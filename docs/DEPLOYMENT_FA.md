# راهنمای راه‌اندازی HAZER Cloud

## اجرای محلی API با Docker

1. Docker Desktop را نصب و اجرا کنید.
2. در PowerShell یک کلید تصادفی طولانی بسازید:
   `$env:HAZER_JWT_SECRET = [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(48))`
3. از ریشه مخزن اجرا کنید:
   `docker compose up --build`
4. وضعیت سرویس را در `http://localhost:8000/health` و مستندات را در `http://localhost:8000/docs` بررسی کنید.

برای اتصال موبایل روی گوشی واقعی، آدرس `EXPO_PUBLIC_API_BASE_URL` باید IP شبکه محلی رایانه یا دامنه HTTPS سرور باشد؛ `localhost` روی گوشی به خود گوشی اشاره می‌کند.

## استقرار عمومی

- برای محیط تولید، `HAZER_ENVIRONMENT=production` و `HAZER_DATABASE_URL` را روی آدرس PostgreSQL مدیریت‌شده با درایور `psycopg` تنظیم کنید. برنامه در حالت production با کلید JWT ضعیف یا SQLite شروع نمی‌شود.
- HTTPS را اجباری کنید و CORS را به دامنه‌های واقعی محدود کنید.
- `JWT_SECRET` تصادفی و محرمانه تعیین کنید.
- SMTP را برای بازیابی گذرواژه پیکربندی کنید.
- برای Push، پروژه EAS، اعتبارنامه FCM و APNs و در صورت نیاز Expo access token را تنظیم کنید.
- از دیتابیس نسخه پشتیبان منظم بگیرید.
- محدودسازی نرخ، پایش، migrationهای مدیریت‌شده و رسیدهای تحویل Push را پیش از استفاده پرترافیک اضافه کنید.

## ساخت اپ موبایل

در پوشه `mobile` دستورهای زیر را اجرا کنید:

```powershell
npm install
npm install -g eas-cli
eas login
eas build:configure
```

شناسه پروژه EAS ایجادشده را در `mobile/app.json` جایگزین placeholder کنید. در GitHub نیز متغیر مخزن `EAS_BUILD_ENABLED=true` و Secret با نام `EAS_TOKEN` بسازید. سپس Workflow با اجرای دستی می‌تواند build پروفایل preview را شروع کند.

ساخت iOS برای توزیع به گواهی و حساب Apple Developer نیاز دارد. CI فعلی بررسی TypeScript، تست بک‌اند و خروجی Expo Android را اجرا می‌کند؛ Native build اختیاری و وابسته به EAS است.
