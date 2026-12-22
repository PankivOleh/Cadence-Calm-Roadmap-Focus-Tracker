# Cadence — Calm Roadmap & Focus Tracker

**Cadence** — спокійний офлайн десктоп-трекер навчання, звичок і дорожніх карт без вигорання та агресивної гейміфікації. Побудовано на **HTML5 / CSS3 / ES2022** усередині нативного вікна **`pywebview`** (Edge WebView2 на Windows, WebKit на macOS, GTK/Qt WebKit на Linux), із повністю локальним збереженням усіх даних та налаштувань у **SQLite**.

---

## Можливості

- **Кастомізований тижневий графік без вигорання**
  - Кожен день тижня (**Пн–Нд**) налаштовується окремо: *Навчання* / *Відновлення* / *Вихідний*.
  - 4 швидкі шаблони графіка (зокрема стандартний: *Вт–Пт — навчання*, *Пн — відновлення*, *Сб–Нд — робочі зміни / вихідні*).
  - Налаштовуваний щоденний мінімум і ціль у хвилинах.
  - Правило **«Ніколи не пропускати двічі»** та захист серії (streak) у дні відпочинку/робочих змін.
- **Таймер фокусу та «Журнал маленьких перемог»**
  - Режими `20 хв (Мінімум)`, `25/5 (Pomodoro)`, `50/10 (Глибокий фокус)` та легке повторення у день відновлення.
  - М’які звукові сигнали Web Audio API (4 пресети + регулювання гучності).
  - Картка «Перший крок на сьогодні» для швидкого старту.
  - День зараховується через таймер, запис маленької перемоги або позначену тему в дорожній карті.
- **Дорожні карти (Список + Візуальна «Карта»)**
  - Вбудована карта підготовки **Python Backend / FastAPI → ML** (етапи 0–6 із маркером *Min. Job Ready*).
  - **2 режими відображення:** компактний акордеон **`Список`** та інтерактивна візуальна **`Карта`** з кільцевими діаграмами етапів і SVG-з’єднувачами.
  - Імпорт власних дорожніх карт із `.md`, `.txt`, `.json` + експорт шаблону.
  - Нотатки, посилання, фільтри та пошук по кожній темі.
- **Тема, атмосфера, Liquid Glass і фонове фото**
  - **6 тем:** *Warm Obsidian*, *Warm Paper* (світла), *Nordic Forest*, *Deep Space*, *Midnight Ocean*, *Kyoto Zen*.
  - Незалежний вибір мінерального акцентного кольору, щільності, заокруглень і розміру тексту.
  - Режим **Liquid Glass** (напівпрозорі панелі, іконки й кнопки з `backdrop-filter`).
  - Власне фонове зображення з тематичною вуаллю, налаштуванням затемнення та розмиття.
- **Плаваючий музичний плеєр**
  - Перетягуване віконце поверх вкладок (YouTube, Spotify або прямі радіо/MP3-потоки).
  - Згортання в міні-капсулу, перейменування власних станцій та анімація звукової хвилі.

---

## Приватність і збереження даних

**Усі персональні дані та 100% кастомізації зберігаються виключно локально в одній базі SQLite** (включно з прогресом, нотатками, графіком, темою, акцентом, Liquid Glass, режимом дорожньої карти, станціями плеєра та бінарним фоновим зображенням):

```text
%LOCALAPPDATA%\BackendDevRoadMap\roadmap_tracker.db
```

У Git-репозиторії лежить **лише чистий код застосунку** — жодні бази даних, шпалери чи особисті налаштування сюди не потрапляють. Також у програмі є експорт/імпорт JSON-бекапів та експорт у Markdown.

---

## Структура проєкту

```text
.
├── main.py                      # Точка входу (pywebview + Edge WebView2)
├── build_exe.py                 # Збірка автономного dist/Cadence.exe
├── requirements.txt             # pywebview, pyinstaller, pytest
├── assets/
│   └── app_icon.ico             # Іконка застосунку
├── app/
│   ├── config.py                # Константи, назва, статуси, пресети таймера
│   ├── web_api.py               # Потокобезпечний Python ↔ JS міст
│   ├── web/
│   │   ├── index.html           # Розмітка, діалоги та поповер тем
│   │   ├── tokens.css           # Семантичні змінні, 6 тем і Liquid Glass токени
│   │   ├── styles.css           # Компонентні стилі без захардкоджених hex-кольорів
│   │   └── app.js               # Логіка UI, таймер, візуальна карта, плеєр
│   ├── data/
│   │   └── roadmap_seed.py      # Початкова дорожня карта (Етапи 0–6)
│   ├── storage/
│   │   ├── paths.py             # Шляхи до локальної БД та ресурсів
│   │   ├── database.py          # SQLite схема, налаштування та BLOB-асети
│   │   ├── backup.py            # JSON / Markdown експорт та імпорт
│   │   └── roadmap_import.py    # Парсер .md / .txt / .json карт
│   └── services/
│       ├── schedule.py          # Гнучкий графік, стріки, Never-Miss-Twice
│       └── sound.py             # Системний резервний сигнал Windows
└── tests/                       # Юніт-тести (pytest)
```

---

## Встановлення та запуск

**Вимоги:** Python **3.11+** (перевірити: `python --version` або `python3 --version`).

### Windows (PowerShell)

> На Windows 10/11 рушій **Microsoft Edge WebView2** зазвичай уже встановлено в системі. Якщо вікно не відкривається, встановіть [Edge WebView2 Runtime](https://developer.microsoft.com/en-us/microsoft-edge/webview2/).

```powershell
# 1. Створити віртуальне середовище
python -m venv .venv

# 2. Активувати його
.\.venv\Scripts\Activate.ps1

# 3. Встановити залежності
python -m pip install -r requirements.txt

# 4. Запустити програму
python main.py
```

### macOS (Terminal)

> На macOS `pywebview` використовує системний **WebKit (Cocoa)** — додаткові браузерні рушії не потрібні.

```bash
# 1. Створити та активувати віртуальне середовище
python3 -m venv .venv
source .venv/bin/activate

# 2. Встановити залежності
python3 -m pip install -r requirements.txt

# 3. Запустити програму
python3 main.py
```

### Linux (Ubuntu / Debian, Fedora, Arch)

На Linux `pywebview` потребує системного WebKit-бекенду (GTK або Qt).

**1. Встановіть системні пакети для GTK + WebKitGTK:**

- **Ubuntu / Debian:**
  ```bash
  sudo apt update
  sudo apt install -y python3-venv python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1
  ```
- **Fedora:**
  ```bash
  sudo dnf install -y python3-gobject gtk3 webkit2gtk4.1
  ```
- **Arch Linux:**
  ```bash
  sudo pacman -S python-gobject gtk3 webkit2gtk-4.1
  ```

**2. Створіть середовище (з доступом до системного `PyGObject`) та запустіть застосунок:**

```bash
python3 -m venv .venv --system-site-packages
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 main.py
```

> **Порада:** за бажанням шлях до файлу бази даних можна перевизначити через прапорець `python main.py --db-path /шлях/до/roadmap.db` або змінну середовища `ROADMAP_DB_PATH`.

---

## Тести та збірка `.exe` (Windows)

```powershell
# Юніт-тести (працюють на всіх ОС)
.\.venv\Scripts\python.exe -m pytest -v

# Збірка автономного Windows-файлу (dist\Cadence.exe)
.\.venv\Scripts\python.exe build_exe.py
```

Готовий автономний файл з’явиться у `dist\Cadence.exe`.
