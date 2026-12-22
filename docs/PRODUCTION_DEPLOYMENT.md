# نشر يمناك — Render وSupabase

## محلياً

ملف `.env` الموجود عند كل عضو يبقى خاصاً به، وتبقى قيم التطوير:

```dotenv
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
```

وجود SECRET_KEY صالح في ملف البيئة إلزامي كما في النسخة السابقة. لا تستبدل قاعدة البيانات المحلية ولا ترفعها.

```powershell
python -m pip install -r requirements.txt
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py collectstatic --noinput
```

## Supabase

1. أنشئ مشروعاً جديداً، ثم من Connect اختر **Session pooler** (عادة port 5432) وانسخ رابط PostgreSQL بعد إدخال كلمة مرور قاعدة البيانات. يجب ترميز أحرف كلمة المرور الخاصة إذا كانت ضمن URI.
2. عطّل Data API (PostgREST) من إعدادات Supabase ما دام Django يتصل مباشرة بقاعدة PostgreSQL، ولا تستخدمه من الواجهة. راجع عدم تعريض جداول Django للمستخدم العام.
3. أنشئ Storage bucket خاصاً (Private) باسم `yemnak-media`؛ استخدم حد رفع مناسباً وصيغ الصور اللازمة.
4. في إعدادات Storage فعّل S3 connection وأنشئ Access Key وSecret Key مخصصين للخادم.
5. انسخ S3 endpoint وregion كما يظهران في إعدادات المشروع؛ لا تستبدلهما برابط قاعدة البيانات أو Project URL.
6. لا تنشر أي مفاتيح أو سلسلة اتصال في GitHub.

## Render

- Service: Web Service / Python.
- Root Directory: `Yemnak`.
- Build Command: `bash build.sh`.
- Start Command: `bash start.sh`.
- اضبط إصدار Python 3.13 (بواسطة PYTHON_VERSION مع إصدار كامل تدعمه Render).
- يتم تنفيذ migrations عند بدء الخدمة. التصنيفات الأولية موجودة في migration المشروع.

متغيرات البيئة التالية تُضبط في Render Dashboard، وليست في مستودع Git:

| Variable | Value |
|---|---|
| SECRET_KEY | مفتاح Django عشوائي جديد مخصص للإنتاج |
| DEBUG | False |
| ALLOWED_HOSTS | اسم نطاق الخدمة فقط، دون https؛ Render يضيف نطاقه تلقائياً |
| CSRF_TRUSTED_ORIGINS | https://اسم-الخدمة.onrender.com (وأي نطاق موثوق إضافي) |
| DATABASE_URL | رابط PostgreSQL Session pooler السري |
| YEMNAK_S3_BUCKET | yemnak-media |
| YEMNAK_S3_ENDPOINT | S3 endpoint من Supabase |
| YEMNAK_S3_REGION | Region من Supabase |
| YEMNAK_S3_ACCESS_KEY | Access Key ID من Supabase |
| YEMNAK_S3_SECRET_KEY | Secret Access Key من Supabase |
| GEMINI_API_KEY | المفتاح الفعلي إن لزم |
| GEMINI_MODEL | اسم النموذج المتاح للحساب |
| YEMNAK_EMAIL_ENABLED | 0 مؤقتاً |
| YEMNAK_EMAIL_ACTIONS_ENABLED | 0 مؤقتاً |
| YEMNAK_PUBLIC_BASE_URL | https://اسم-الخدمة.onrender.com (يستخدم Render URL تلقائياً عند غيابه) |

توليد مفتاح Django محلياً:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

لا تشارك الناتج.

## ملاحظات

- لا تنقل SQLite إلى GitHub، ولا تنقل بيانات العملاء أو بيانات الاختبار الحقيقية إلى الخادم. PostgreSQL يبدأ ببيانات مستقلة.
- التخزين الخاص يصدر روابط S3 موقعة لمدة ساعة. لا تحفظ تلك الروابط كقيم ثابتة في قاعدة البيانات، وخذ رابط الصورة من ImageField.url.
- WhiteNoise مخصص للملفات الثابتة فقط، وليس للصور المرفوعة من المستخدمين.
- لا تفعل الإرسال SMTP على خطة Render المجانية. يحتاج تكامل البريد الحالي إلى ناقل HTTPS مستقل.
- لا تنشئ حساب إدارة بكلمة مرور مشتركة أو ثابتة في الكود؛ جهز الحساب بعد التحقق من قاعدة البيانات.
- اختبر تسجيل المستخدم، تحميل شعار المزود وصورة الخدمة، الحجز، الإشعارات، ومراجعة الصلاحيات وHTTPS بعد النشر.
- ملفات إعدادات الإنتاج الحالية لا تنقل بيانات أو ملفات media محلية تلقائياً.
- رابط مشاركة الموقع وصورته يعتمدان على HTTPS والملفات الثابتة بعد collectstatic.

مراجع:
- https://render.com/docs/deploy-django
- https://render.com/docs/free
- https://supabase.com/docs/guides/database/connecting-to-postgres
- https://supabase.com/docs/guides/storage/s3/authentication
- https://whitenoise.readthedocs.io/en/stable/django.html
