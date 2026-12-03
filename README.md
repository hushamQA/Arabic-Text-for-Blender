# Arabic Text 2.0 — Blender Extension

اكتب نصاً عربياً (وفارسياً وأردياً) متصل الحروف ومن اليمين إلى اليسار داخل كائنات النص في بلندر، **بأي خط عربي**.

Type connected, right-to-left Arabic, Persian and Urdu text in Blender text objects, with **any Arabic font**.

![«وَقُلْ رَبِّ زِدْنِي عِلْمًا» بستة خطوط مشكولة داخل بلندر / A fully vowelled phrase in six fonts inside Blender](docs/images/harakat-fonts.png)

<sub>«وَقُلْ رَبِّ زِدْنِي عِلْمًا» بستة خطوط، نصوص ثلاثية الأبعاد في نافذة بلندر مع الشدة والسكون والتنوين /
A fully vowelled phrase (shadda, sukun, tanween) as 3D text in six fonts, in the Blender viewport.</sub>

## التثبيت / Install

1. Blender 4.2 أو أحدث (تم الاختبار على 5.2.2 LTS).
2. حمّل `arabic_text-2.0.1.zip` من صفحة [Releases](https://github.com/hushamQA/Arabic-Text-for-Blender/releases) واسحبه وأفلته داخل نافذة بلندر،
   أو: Edit > Preferences > Get Extensions > ▾ (أعلى اليمين) > **Install from Disk…**
3. يتفعّل تلقائياً باسم **Arabic Text**.

## الاستخدام / Usage

- **Add > Arabic Text**: كائن نص جديد وتبدأ الكتابة مباشرة.
- أو حدّد كائن نص واضغط **Ctrl+F1** (والمؤشر فوق نافذة 3D)، أو زر **Arabic** في شريط نافذة 3D.
- **Esc** أو **Tab** أو **Ctrl+F1** لإنهاء الكتابة.
- الشريط الجانبي (N) > تبويب **Arabic**: الحالة، معاينة النص، الخيارات، الخط، الأدوات.

### تبديل اللغة بالزر الأيمن / Right-click language switch

في وضع التحرير (Edit Mode) اضغط بالزر الأيمن على النص واختر **Switch to Arabic Typing**.
النص الذي كُتب بتحرير بلندر العادي (معكوساً ومنفصل الحروف) يتحول فوراً إلى نص عربي متصل.

In Edit Mode, right-click the text and choose **Switch to Arabic Typing**.

![قائمة الزر الأيمن في وضع التحرير / Edit Mode right-click menu](docs/images/edit-mode-menu.png)

وأثناء الكتابة العربية اختر **Switch to Blender Typing** من قائمة الزر الأيمن للعودة إلى تحرير بلندر العادي.
التعديلات التي تكتبها في وضع التحرير تُحفظ في النص العربي عند العودة.

While typing Arabic, choose **Switch to Blender Typing** to go back to Blender's own editing; your edits are kept.

### هل البلقنز يعمل الآن؟

أثناء الكتابة: زر أحمر **Arabic: ON** في شريط نافذة 3D، وشارة خضراء **ARABIC TYPING** أسفل النافذة،
ونص في شريط الحالة. والشريط الجانبي يعرض **Typing: ON / OFF**.

While typing: a red **Arabic: ON** button in the 3D header, a green **ARABIC TYPING** badge at the bottom
of the viewport, and the right-click menu offers **Switch to Blender Typing**.

![أثناء الكتابة العربية: زر Arabic: ON والشارة وقائمة الزر الأيمن / Arabic typing active](docs/images/typing-object-menu.png)

### مفاتيح أثناء الكتابة

| المفتاح | العمل |
|---|---|
| ← → ↑ ↓ / Home / End | تحريك المؤشر (حسب اتجاه النص) |
| Ctrl + ← → | كلمة كاملة |
| Backspace / Delete (+Ctrl) | حذف حرف (أو كلمة) |
| Enter | سطر جديد |
| Ctrl+V / Ctrl+C | لصق / نسخ النص كاملاً |
| Ctrl+Z / Ctrl+Shift+Z | تراجع / إعادة |
| Esc / Tab | إنهاء |

اختصارات بلندر الأخرى (مثل Ctrl+S) تعمل كالمعتاد، وأي محرر غير نافذة 3D يحتفظ بلوحة المفاتيح.
يمكن تغيير الاختصار من إعدادات الإضافة.

## كيف يدعم أي خط؟ / How any font works

بلندر يرسم الحروف كما هي ولا يطبق قواعد OpenType التي تختار شكل الحرف (أول/وسط/آخر/منفرد).
الإضافة لا تعتمد على خط معيّن: تقرأ قواعد الخط نفسه بالترتيب الذي يستخدمه محرك التشكيل —
`ccmp` ثم `isol/init/medi/fina` ثم `rlig/liga` من GSUB، ومواضع النقاط من GPOS — وتبني نسخة
مصححة من الخط في مجلد المستخدم الخاص بالإضافة، دون تعديل الخط الأصلي.

- الخطوط القديمة التي تحتوي الأشكال جاهزة تُستخدم كما هي.
- الخطوط التي ترسم الحرف هيكلاً + نقاطاً منفصلة (مثل Reem Kufi وAldhabi) تُبنى لها حروف مركبة.
- الخطوط المتغيرة (Variable) تُستخدم بشكلها الافتراضي، وهو ما يعرضه بلندر أصلاً.
- الحركات (التشكيل): تُعطى عرضاً صفرياً وارتفاع الحركة الذي تحدده نقاط ارتكاز الخط نفسه (GPOS)،
  فيضعها بلندر فوق الحرف أو تحته ويبعدها تلقائياً عن الحروف الطويلة والذيول.
- خط بلا حروف عربية (مثل خط بلندر الافتراضي) يُستبدل بخط عربي من النظام (Tahoma/Arial…) أو بالخط الذي تحدده في الإعدادات.
- **Pack Fonts** يحفظ الخطوط داخل ملف ‎.blend‎ لفتحه على أي جهاز.

## حدود معروفة / Known limits

- التفاف النص داخل Text Boxes يعكس ترتيب الأسطر العربية؛ استخدم Enter لكسر الأسطر.
- خطوط النستعليق (ميلان عمودي عبر GPOS) تظهر بلا ميلانها.
- خطوط CFF/OTF التي ترسم النقاط منفصلة تعرض تلك الحروف بشكلها المنفرد.
- تنسيق حرف منفرد (عريض/مائل لحرف واحد) يُعاد ضبطه عند إعادة التشكيل.

## البنية / Layout

```
arabic_text/  حزمة الإضافة (Blender Extension)
core/        Python خالص بلا bpy: arabic_data, shaper, bidi, layout, editing,
             sfnt (ملف الخط/cmap), otl (GSUB/GPOS), glyf (حروف مركبة), fontpatch
utils/       ربط bpy: fonts, textobj, session, overlay, prefs, keymaps, registration
operators/   typing (الكتابة الحية), actions (إضافة، تحويل، فحص الخط، حزم الخطوط)
ui/          panels (الشريط الجانبي), menus (زر الحالة وقائمة Add)
handlers.py  الحفظ/التحميل وتتبّع تغيير الخط
```

## التطوير / Development

```
python -m pytest tests          # اختبارات النواة بلا بلندر / core tests, no Blender needed
blender --command extension validate arabic_text
blender --command extension build --source-dir arabic_text --output-dir .
```

License: GPL-3.0-or-later. Based on the idea of "Farsi/Arabic Text for Blender" 1.0 by Hossein Jenabi.
