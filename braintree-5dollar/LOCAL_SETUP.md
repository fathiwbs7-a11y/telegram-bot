# 🖥️ تشغيل البوت على جهازك المحلي

## المتطلبات

1. **Python 3.11** أو أعلى
2. **PostgreSQL** مثبت على جهازك
3. **Git** (اختياري)

## خطوات التشغيل

### 1️⃣ تثبيت PostgreSQL

**على Windows:**
- حمل PostgreSQL من: https://www.postgresql.org/download/windows/
- ثبته واحفظ كلمة السر

**على Linux/Mac:**
```bash
# Ubuntu/Debian
sudo apt install postgresql postgresql-contrib

# Mac
brew install postgresql
```

### 2️⃣ إنشاء قاعدة البيانات

```bash
# افتح PostgreSQL
psql -U postgres

# أنشئ قاعدة بيانات جديدة
CREATE DATABASE telegram_bot;

# اخرج
\q
```

### 3️⃣ تحديث ملف .env

افتح ملف `.env` في المجلد `braintree-5dollar` وعدّل هذا السطر:

```bash
# قبل:
DATABASE_URL=

# بعد (غيّر username و password حسب إعداداتك):
DATABASE_URL=postgresql://postgres:your_password@localhost:5432/telegram_bot
```

**ملاحظة:** كل المفاتيح التانية موجودة بالفعل في الملف!

### 4️⃣ تثبيت المكتبات

```bash
cd braintree-5dollar
pip install -r requirements.txt
```

### 5️⃣ تثبيت متصفح Playwright (اختياري)

```bash
playwright install chromium --with-deps
```

### 6️⃣ تشغيل البوت

```bash
python src/bot.py
```

## ✅ تأكد من نجاح التشغيل

يجب أن ترى في Console:

```
✅ Database initialized successfully!
✅ Admin user initialized: 5548216456
🤖 Telegram Bot Starting...
✅ Bot is running! Send cards to test them.
```

## 🔧 حل المشاكل الشائعة

### مشكلة: `DATABASE_URL not set`
- تأكد أنك عدّلت ملف `.env` ووضعت رابط قاعدة البيانات

### مشكلة: `could not connect to database`
- تأكد أن PostgreSQL شغال على جهازك
- تأكد من username و password في `DATABASE_URL`

### مشكلة: البوت لا يستجيب
- تأكد من `BOT_CONTROL_TOKEN` صحيح
- تأكد من إنترنت شغال

## 📋 الفرق بين Replit والجهاز المحلي

| الميزة | Replit | جهازك المحلي |
|--------|--------|--------------|
| المتغيرات | Replit Secrets | ملف `.env` |
| قاعدة البيانات | تلقائي | يدوي (PostgreSQL) |
| التشغيل | دائماً أونلاين | يجب أن يكون الجهاز شغال |
| السهولة | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ |

## 🚀 نصائح

1. **للاختبار:** استخدم جهازك المحلي
2. **للإنتاج:** استخدم Replit (متاح 24/7)
3. **احفظ نسخة احتياطية** من ملف `.env` في مكان آمن
4. **لا تشارك** ملف `.env` مع أحد!

---

**ملاحظة:** ملف `.env` موجود بالفعل مع كل المفاتيح! فقط عدّل `DATABASE_URL` وشغّل البوت.
