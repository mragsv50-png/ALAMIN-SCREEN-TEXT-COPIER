# ALAMIN SCREEN TEXT COPIER — Windows Desktop

**প্রস্তুতকারক:** Mr. Alamin  
**সংস্করণ:** 1.0.0  
**OCR:** OCR.space Free API — English, Engine 2

## কী কী আছে
- Windows desktop application (Qt interface)
- System Tray-তে মিনিমাইজ হয়ে চলবে
- Global shortcut `Alt+Q` দিয়ে যেকোনো অ্যাপ থেকে স্ক্রিনের অংশ নির্বাচন
- নির্বাচিত অংশ স্বয়ংক্রিয়ভাবে OCR হবে
- `Win+Shift+S` দিয়ে screenshot নিয়ে অ্যাপে `Ctrl+V` করলে OCR করা যাবে
- PNG/JPG/BMP/TIFF ফাইল খুলে OCR
- Editable text result
- Result-এর ভেতরে স্বাভাবিক `Ctrl+C` এবং `Ctrl+V`
- Local SQLite OCR history (সর্বশেষ ১০০টি ফলাফল)
- Optional contrast/sharpness image enhancement
- Copy result বাটন
- API key Windows Credential Manager-এ রাখা
- Windows startup-এ চালু করার অপশন
- Free API-র জন্য JPEG compression (সর্বোচ্চ 950 KB upload লক্ষ্য)

## ইনস্টল করার জন্য (ব্যবহারকারীর ধাপ)
এই repository GitHub-এ upload করার পর:
1. **Actions** tab খুলুন।
2. **Build Windows Installer** workflow নির্বাচন করুন।
3. **Run workflow** চাপুন।
4. Build শেষ হলে workflow run-এর নিচে **Artifacts** থেকে `ALAMIN-SCREEN-TEXT-COPIER-WINDOWS` ZIP ডাউনলোড করুন।
5. ZIP extract করুন।
6. `ALAMIN_SCREEN_TEXT_COPIER_Setup.exe` চালিয়ে ইনস্টল করুন।
7. Start Menu বা Desktop shortcut থেকে অ্যাপ চালান।
8. Settings-এ নিজের OCR.space API Key দিন।
9. `Alt+Q` চাপুন, স্ক্রিনের অংশ drag করে নির্বাচন করুন।
10. OCR শেষ হলে text box-এ `Ctrl+A`, `Ctrl+C`; অন্য অ্যাপে `Ctrl+V`।

## Shortcut
- `Alt+Q`: screen capture + OCR
- `Ctrl+C`: text box-এ selected text copy
- `Ctrl+V`: text box-এ স্বাভাবিক clipboard text paste; screenshot clipboard-এ থাকলে Paste screenshot বাটন ব্যবহার করুন
- `Win+Shift+S`: Windows screenshot tool; screenshot নেওয়ার পর অ্যাপে Paste screenshot বাটন

## নিরাপত্তা ও সীমাবদ্ধতা
- API Key এই PC-র Windows Credential Manager-এ রাখা হয়; source code-এ hardcode করা নেই।
- OCR-এর জন্য screenshot OCR.space-এর সার্ভারে পাঠানো হয়। ব্যক্তিগত/গোপন তথ্যের ছবি পাঠাবেন না।
- Free API-র quota, rate limit, upload size এবং availability OCR.space পরিবর্তন করতে পারে। বর্তমান সীমা তাদের অফিসিয়াল ডকুমেন্টেশন দেখুন: https://ocr.space/ocrapi
- `Alt+Q` অন্য কোনো অ্যাপের shortcut-এর সঙ্গে conflict করলে Settings থেকে এখনো পরিবর্তন করা যায় না; কোডে `keyboard.add_hotkey("alt+q", ...)` পরিবর্তন করে rebuild করতে হবে।
- Windows-এর security policy অনুযায়ী কিছু elevated/admin অ্যাপের উপর global hotkey কাজ নাও করতে পারে। প্রয়োজন হলে অ্যাপটিকেও একই privilege-এ চালাতে হতে পারে।
- OCR ভুল করতে পারে; কপি করার আগে যাচাই করুন।
- এই repository-তে source code ও Windows build workflow দেওয়া আছে। Windows installer তৈরি হবে GitHub Actions চালানোর পর; এই Linux environment-এ Windows `.exe` compile করা হয়নি।

## স্থানীয়ভাবে build
Python 3.11 Windows-এ ইনস্টল করে:
```powershell
py -3.11 -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean --windowed --onefile --name ALAMIN_SCREEN_TEXT_COPIER --collect-all keyring --collect-all PySide6 app/main.py
```
Inno Setup 6 ইনস্টল করে `installer/AlaminScreenTextCopier.iss` খুলে Compile করুন।

## Project files
- `app/main.py`: complete desktop application
- `requirements.txt`: dependencies
- `installer/AlaminScreenTextCopier.iss`: Windows installer recipe
- `.github/workflows/build-windows.yml`: cloud Windows build
