# تحميل والتحقق من FarmWeave v0.9.2

## ملفات الإصدار

- `FarmWeave_v0.9.2.zip` — الخيار الافتراضي.
- `FarmWeave_v0.9.2.tar.gz` — بديل عند تعذر تنزيل ZIP.
- لكل أرشيف ملف `.sha256` منفصل. راجع ورقة التسليم الخارجية لمعرفة الأحجام والبصمات الدقيقة لهذه النسخة، ولا تستخدم بصمات إصدار سابق.

## Windows PowerShell

بعد تنزيل الملفات إلى المجلد نفسه، نفّذ:

```powershell
Get-FileHash .\FarmWeave_v0.9.2.zip -Algorithm SHA256
Get-FileHash .\FarmWeave_v0.9.2.tar.gz -Algorithm SHA256
```

قارن القيمة مع ملف checksum الموافق. لا تفك الضغط إذا اختلفت البصمة. يمكنك فك ZIP من File Explorer أو 7-Zip، وTAR.GZ باستخدام 7-Zip أو أداة tar متاحة في Windows.

## Linux / macOS

```bash
sha256sum -c FarmWeave_v0.9.2.zip.sha256
sha256sum -c FarmWeave_v0.9.2.tar.gz.sha256
unzip -t FarmWeave_v0.9.2.zip
tar -tzf FarmWeave_v0.9.2.tar.gz >/dev/null
```

## التشغيل

1. فك الضغط إلى مجلد جديد.
2. افتح مجلد `FarmWeave` الرئيسي.
3. شغّل `start_windows.bat` على Windows، أو `./start_unix.sh` على Linux/macOS.
4. في المرة الأولى، اقرأ رمز إنشاء المشرف من نافذة الخادم واستخدمه مرة واحدة في المتصفح.
5. لا تفتح `web/index.html` مباشرة؛ التطبيق يحتاج الخادم المحلي.

## ملاحظة عن التنزيل

فُحصت الأرشيفات في بيئة البناء واختُبرت بعد الاستخراج. لا يمكن ضمان أن وسيط التنزيل في كل متصفح/شبكة لن يقطع الاتصال؛ إذا فشل ZIP جرّب TAR.GZ، ثم تحقق من SHA-256 قبل التشغيل.
