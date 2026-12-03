"""Русский."""

# ruff: noqa: E501, RUF001

TEXTS = {
    # main window
    "Add Files…": "Добавить файлы",
    "Remove Selected": "Убрать из списка",
    "Cancel Selected": "Отменить",
    "Retry Failed": "Повторить неудачные",
    "Combine into One PDF": "Собрать в один PDF",
    "Merge the selected images and PDFs, in list order, into a single PDF file.": (
        "Объединить выбранные картинки в один PDF в порядке списка."
    ),
    "Run the selected failed jobs again (all failed jobs if none is selected), with the same "
    "settings and output folder. Successful and cancelled jobs are not rerun.": (
        "Запустить неудачные задания ещё раз (выбранные или все) с теми же настройками и папкой. "
        "Успешные и отменённые не запускаются."
    ),
    "Settings": "Настройки",
    "Clear Finished": "Очистить готовые",
    "Drop files here": "Перетащите файлы сюда",
    "or click to choose them": "или нажмите, чтобы выбрать",
    "Select files in Explorer and press {0}": "Выделите файлы в Проводнике и нажмите {0}",
    "Convert to:": "Формат",
    "Output folder:": "Папка",
    "Choose…": "Выберите…",
    "Same folder as each file": "Рядом с исходным файлом",
    "Browse…": "Обзор…",
    "Preserve metadata (may include personal information)": (
        "Сохранять метаданные (могут содержать личные сведения)"
    ),
    "When disabled, Forma attempts to remove transferable metadata during conversion. Some "
    "format-specific information may remain.": (
        "Если выключено, Forma старается удалить метаданные (место съёмки, камера, автор). "
        "Часть сведений, зависящих от формата, может остаться."
    ),
    "Convert": "Конвертировать",
    "{0} file(s) already in the list were not added again.": "Уже в списке, пропущено: {0}.",
    "Folders are not supported yet; add the files inside instead.": (
        "Папки пока не поддерживаются, добавьте файлы из неё."
    ),
    "The file does not exist.": "Файл не существует.",
    "{0} files cannot be converted yet.": "Файлы {0} пока нельзя конвертировать.",
    "All supported files ({0})": "Все поддерживаемые файлы ({0})",
    "Images ({0})": "Картинки ({0})",
    "Video ({0})": "Видео ({0})",
    "Audio ({0})": "Аудио ({0})",
    "Documents ({0})": "Документы ({0})",
    "Archives ({0})": "Архивы ({0})",
    "All files (*)": "Все файлы (*)",
    "Add Files": "Добавить файлы",
    "{0}:": "{0}:",
    "Choose Output Folder": "Папка для результатов",
    "Output folder not found": "Папка не найдена",
    "The output folder does not exist:\n{0}": "Папка для результатов не существует:\n{0}",
    "Converting {0} file(s)…": "Конвертируется файлов: {0}…",
    "Retrying {0} failed job(s)…": "Повторяется заданий: {0}…",
    "Some jobs cannot be retried": "Некоторые задания нельзя повторить",
    "the file {0} no longer exists.": "файла {0} больше нет.",
    "the output folder {0} no longer exists.": "папки {0} больше нет.",
    "Finished: {0} converted, {1} failed, {2} cancelled.": (
        "Готово: {0}, с ошибкой: {1}, отменено: {2}."
    ),
    "Stopping conversions… The window will close when they have stopped.": (
        "Останавливаю конвертацию… Окно закроется, когда она остановится."
    ),
    "Conversions in progress": "Идёт конвертация",
    "Some files are still being converted. Cancel them and close?": (
        "Некоторые файлы ещё конвертируются. Отменить и закрыть?"
    ),
    # job list
    "File": "Файл",
    "Convert to": "Формат",
    "Status": "Состояние",
    "Details": "Подробности",
    "{0} + {1} more": "{0} и ещё {1}",
    "{0} (attempt {1})": "{0} (попытка {1})",
    "… and {0} more": "… и ещё {0}",
    "Ready": "Готов к запуску",
    "Waiting": "В очереди",
    "Converting…": "Конвертируется…",
    "Converting {0}%": "Конвертируется {0}%",
    "Cancelling…": "Отменяется…",
    "Done": "Готово",
    "Failed (retried)": "Ошибка (повторено)",
    "Failed": "Ошибка",
    "Cancelled": "Отменено",
    "Not supported": "Не поддерживается",
    "Saved as {0}": "Сохранено: {0}",
    "Saved {0} files: {1} … {2}": "Сохранено файлов: {0} ({1} … {2})",
    "The file was already saved when cancellation was requested.": (
        "Файл уже был сохранён, когда вы нажали отмену."
    ),
    "Stopping at the next safe point…": "Останавливается в безопасной точке…",
    "Cancelled before it started.": "Отменено до начала.",
    "Stopped before finishing; no file was saved.": "Остановлено, файл не сохранён.",
    "The file may be very large, very complex or damaged.": (
        "Возможно, файл очень большой, сложный или повреждён."
    ),
    "There is nothing to convert.": "Конвертировать нечего.",
    "Install the missing tool, then restart the application.": (
        "Установите недостающую программу и перезапустите Forma."
    ),
    "Check that the file exists and is not damaged.": (
        "Проверьте, что файл существует и не повреждён."
    ),
    "This file type is not supported.": "Этот тип файлов не поддерживается.",
    "Choose a different target format.": "Выберите другой формат.",
    "Check the conversion settings.": "Проверьте настройки конвертации.",
    "Check that the output folder exists, is writable and has free space.": (
        "Проверьте, что папка существует, доступна для записи и на диске есть место."
    ),
    "This is probably a bug in Forma.": "Похоже на ошибку в самой Forma.",
    # tray, radial menu, settings
    # pages
    "Convert files": "Конвертация файлов",
    "Home": "Главная",
    "Orbit": "Орбита",
    "Presets": "Пресеты",
    "Shortcuts": "Клавиши",
    "Theme": "Тема",
    "Engines": "Движки",
    "About": "О программе",
    "Images": "Картинки",
    "PDF files": "PDF",
    "Documents": "Документы",
    "Tables": "Таблицы",
    "Presentations": "Презентации",
    "Video": "Видео",
    "Audio": "Аудио",
    "Archives": "Архивы",
    "Arrange what Orbit shows for every kind of file. Drag a segment onto "
    "another one to swap them; the wheel of the mouse turns the page.": (
        "Настройте, что показывает Орбита для каждого вида файлов. Перетащите сектор на "
        "другой, чтобы поменять их местами; колёсико мыши листает страницы."
    ),
    "Remove": "Убрать",
    "Search": "Поиск",
    "Add to Orbit": "Добавить в Орбиту",
    "Not in Orbit": "Нет в Орбите",
    "A preset is a format with your own settings, such as a small JPEG. It is put "
    "into Orbit like any other format.": (
        "Пресет — это формат с вашими настройками, например маленький JPEG. Его можно "
        "поставить в Орбиту, как обычный формат."
    ),
    "New preset": "Новый пресет",
    "Delete": "Удалить",
    "Show in Orbit": "Показывать в Орбите",
    "Name": "Название",
    "For files": "Для файлов",
    "Format": "Формат",
    "Choose a segment": "Выбрать сектор",
    "Walk around Orbit and choose": "Идти по кругу и выбрать",
    "Next page (or the mouse wheel)": "Следующая страница (или колёсико мыши)",
    "Close Orbit": "Закрыть Орбиту",
    "While Orbit is open": "Когда Орбита открыта",
    "{0} opens Orbit.": "{0} открывает Орбиту.",
    "{0} is not available.": "{0}: клавиша недоступна.",
    "Black": "Чёрная",
    "Graphite": "Графит",
    "Light": "Светлая",
    "Red": "Красный",
    "Orange": "Оранжевый",
    "Pink": "Розовый",
    "Violet": "Фиолетовый",
    "Blue": "Синий",
    "Green": "Зелёный",
    "Background": "Фон",
    "Colour": "Цвет",
    "Privacy": "Приватность",
    "Files never leave this computer: no upload, no account, no statistics. Forma "
    "goes online only if you install an engine or open a link.": (
        "Файлы не покидают компьютер: ни загрузки, ни аккаунта, ни статистики. Forma "
        "выходит в интернет, только если вы устанавливаете движок или открываете ссылку."
    ),
    "Images, PDF, text, tables and archives work without any extra program.": (
        "Картинки, PDF, тексты, таблицы и архивы работают без дополнительных программ."
    ),
    "Install (78 MB)": "Установить (78 МБ)",
    "Video and audio, including sound taken from a video. Downloaded from GitHub "
    "into Forma's own folder; the file is checked before it is used.": (
        "Видео и аудио, в том числе звук из видео. Скачивается с GitHub в папку Forma; "
        "перед использованием файл проверяется."
    ),
    "Website": "Сайт",
    "Check again": "Проверить снова",
    "Word, Excel and PowerPoint files with their original layout. It runs in a "
    "sandbox without network and without access to your files.": (
        "Файлы Word, Excel и PowerPoint с исходным оформлением. Работает в песочнице без "
        "сети и без доступа к вашим файлам."
    ),
    "Not installed": "Не установлено",
    "Version {0} is not supported, {1}x is needed.": ("Версия {0} не поддерживается, нужна {1}x."),
    "Ready: {0}": "Готово: {0}",
    "FFmpeg is in use. Try again after the conversions.": (
        "FFmpeg занят. Попробуйте после конвертаций."
    ),
    "Log folder": "Папка журнала",
    "Converts files on this computer, quickly and privately.": (
        "Конвертирует файлы на этом компьютере, быстро и приватно."
    ),
    "License": "Лицензия",
    "PolyForm Noncommercial 1.0.0: free for personal and other noncommercial use. "
    "Selling it or using it in a business needs the author's permission.": (
        "PolyForm Noncommercial 1.0.0: бесплатно для личного и другого некоммерческого "
        "использования. Для продажи или работы в бизнесе нужно разрешение автора."
    ),
    "Made with": "Сделано с помощью",
    "The download was redirected to an insecure address.": (
        "Загрузку перенаправили на небезопасный адрес, отказ."
    ),
    "The downloaded file is damaged.": "Скачанный файл повреждён.",
    "The download or installation failed. Check the connection and disk.": (
        "Не удалось скачать или установить. Проверьте интернет и место на диске."
    ),
    "The downloaded file is not the expected one and was deleted.": (
        "Скачан не тот файл, что ожидался. Он удалён."
    ),
    "Converted by LibreOffice in a sandbox without network access. Macros are not run.": (
        "Конвертирует LibreOffice в песочнице без сети. Макросы не выполняются."
    ),
    "An animation without sound; only the first 60 seconds.": (
        "Анимация без звука, только первые 60 секунд."
    ),
    "Picture height": "Высота кадра",
    "Keep": "Как есть",
    "Sound": "Звук",
    "Sound quality": "Качество звука",
    "Standard": "Обычное",
    "Larger videos are scaled down to this height; smaller ones are not enlarged.": (
        "Большое видео уменьшится до этой высоты, маленькое не увеличится."
    ),
    "Width": "Ширина",
    "Frames per second": "Кадров в секунду",
    "Minimize": "Свернуть",
    "Maximize": "Развернуть",
    "Close": "Закрыть",
    "Support": "Поддержать",
    "Support the project": "Поддержать проект",
    "Own keys": "Свои клавиши",
    "Key that opens Orbit": "Клавиша, которая открывает Орбиту",
    "Select files in Explorer and tap the key, or hold files with the mouse and "
    "press it. It works only while Explorer or the desktop is in front, and not "
    "together with other keys, so Ctrl+C and clicks with Shift stay as they are.": (
        "Выделите файлы в Проводнике и коротко нажмите клавишу или тащите файлы мышью "
        "и нажмите её. Работает, только когда открыт Проводник или рабочий стол, и не "
        "вместе с другими клавишами, поэтому Ctrl+C и щелчки с Shift работают как "
        "обычно."
    ),
    "Keep them": "Оставлять",
    "Move to Recycle Bin": "В Корзину",
    "Next to the original": "Рядом с исходным",
    "Subfolder": "В подпапку",
    "One folder": "В одну папку",
    "For example: _new": "Например: _new",
    "Files": "Файлы",
    "Originals after conversion": "Исходные файлы после конвертации",
    "The Recycle Bin is used only if one new file of the same kind replaces the "
    "original without losses that Forma knows of. Otherwise the original stays.": (
        "В Корзину файл уходит, только если его заменил один новый файл того же вида и "
        "Forma не знает о потерях. Иначе исходный файл остаётся."
    ),
    "Where to save": "Куда сохранять",
    "Add to the name": "Добавлять к имени",
    "Existing files are never overwritten, whatever is set here.": (
        "Существующие файлы никогда не перезаписываются."
    ),
    "Auto": "Авто",
    "Notifications": "Уведомления",
    "Work": "Работа",
    "Conversions at the same time": "Одновременных конвертаций",
    "More is faster, but loads the computer more.": (
        "Больше — быстрее, но сильнее нагружает компьютер."
    ),
    "Show a message when files were converted in the background.": (
        "Сообщать, когда файлы сконвертированы в фоне."
    ),
    "Keep running": "Оставить в фоне",
    "Quit Forma": "Закрыть Forma",
    "Program": "Программа",
    "Close button": "Кнопка закрытия",
    "Running in the background, Forma opens Orbit at any time.": (
        "В фоне Forma может открыть Орбиту в любой момент."
    ),
    "Subfolder “{0}”": "Подпапка «{0}»",
    "Converted": "Готовое",
    "The original is in the Recycle Bin.": "Исходный файл в Корзине.",
    "The original was kept.": "Исходный файл оставлен.",
    "Open Forma": "Открыть Forma",
    "Settings…": "Настройки…",
    "Quit": "Выход",
    "The hotkey {0} is used by another program. Choose another one in the settings.": (
        "Клавиша {0} занята другой программой. Выберите другую в настройках."
    ),
    "hotkey unavailable": "клавиша недоступна",
    "Select files in Explorer": "Выделите файлы",
    "Drag files here": "Ведите файлы сюда",
    "Reading…": "Читаю…",
    "No common format": "Нет общего формата",
    "{0} file(s)": "Файлов: {0}",
    "{0} skipped": "пропущено: {0}",
    "{0} file(s) cannot be converted to this format.": (
        "Нельзя перевести в этот формат файлов: {0}."
    ),
    "{0} converted, {1} failed.": "Готово: {0}, с ошибкой: {1}.",
    "Windows refused to change the autostart setting.": (
        "Windows не разрешила изменить автозапуск."
    ),
    "Click the field and press the new keys. Ctrl, Alt or Win plus a key, or a single key "
    "F1–F11 (handy while dragging files).": (
        "Щёлкните по полю и нажмите новые клавиши: Ctrl, Alt или Win с любой клавишей либо одну "
        "клавишу F1–F11 (её удобно жать, когда тащите файлы)."
    ),
    "This key cannot be used or belongs to another program. The old one was kept.": (
        "Эту клавишу нельзя использовать, или она занята другой программой. Оставлена прежняя."
    ),
    "Reset": "Сбросить",
    "Start with Windows": "Запускать вместе с Windows",
    "Language": "Язык",
    "Like Windows": "Как в Windows",
    "Save": "Сохранить",
    "Cancel": "Отмена",
    # conversion options and notes
    "Transparent areas will be filled with white.": "Прозрачные области станут белыми.",
    "Lossy format: some image detail is lost.": "Формат с потерями: часть деталей пропадёт.",
    "Metadata (EXIF, GPS location, camera info) is removed unless 'Preserve metadata' is on.": (
        "Метаданные (место съёмки, камера) удаляются, если не включено их сохранение."
    ),
    "Preset": "Профиль",
    "Custom (use Quality)": "Свой (по качеству)",
    "High quality": "Высокое качество",
    "Balanced": "Баланс",
    "Smaller file": "Меньше размер",
    "Quality": "Качество",
    "GIF stores at most 256 colours and only fully transparent or opaque pixels.": (
        "GIF хранит до 256 цветов, полупрозрачности нет."
    ),
    "Icons are square: the image is centred on a transparent square (never stretched), limited "
    "to 256 x 256, and saved in the standard sizes from 16 x 16 up.": (
        "Значок квадратный: картинка не растягивается, максимум 256 x 256."
    ),
    "One page per image at its original resolution; JPEGs are embedded unchanged, other images "
    "losslessly. Transparency becomes white; metadata is removed unless 'Preserve metadata' is "
    "on.": (
        "Одна страница на картинку, без потери качества. Прозрачность станет белой; метаданные "
        "удаляются, если не включено их сохранение."
    ),
    "Animations keep every frame, the frame timing, looping and transparency.": (
        "Анимация сохраняется целиком."
    ),
    "Only the first frame or page of an animated or multi-page image is converted; the "
    "animation is not kept.": "Из анимации сохраняется только первый кадр.",
    "Creates one image file per page (rendered pixels, not editable text or vectors).": (
        "Отдельная картинка для каждой страницы."
    ),
    "Resolution (DPI)": "Разрешение (DPI)",
    "Pages": "Страницы",
    "All pages (e.g. 1-3, 5)": "Все (или 1-3, 5)",
    "Plain text: formatting and images are dropped.": ("Только текст, без оформления и картинок."),
    "Semantic HTML: headings, lists, tables and links; Word layout is not reproduced.": (
        "Заголовки, списки, таблицы и ссылки; вид страницы Word не сохраняется."
    ),
    "Creates one CSV file per worksheet (UTF-8 with BOM). Formatting, charts and live formulas "
    "are not kept.": (
        "Отдельный CSV для каждого листа. Оформление, диаграммы и формулы не сохраняются."
    ),
    "Worksheet": "Лист",
    "Text, lists, tables and pictures; the original page layout is not reproduced.": (
        "Текст, списки, таблицы и картинки; вид исходной страницы не сохраняется."
    ),
    "Markdown: headings, lists, tables and links; pictures are dropped.": (
        "Заголовки, списки, таблицы и ссылки; картинки не сохраняются."
    ),
    "Values only: formatting, formulas and charts are not kept.": (
        "Только значения: оформление, формулы и диаграммы не сохраняются."
    ),
    "Needs a list of records; nested values are written as JSON text.": (
        "Нужен список записей; вложенные значения станут текстом."
    ),
    "Files and folders are copied; links, permissions and comments are not.": (
        "Копируются файлы и папки; ссылки, права и комментарии не сохраняются."
    ),
    "The text of the pages, without layout. Scanned pages contain no text.": (
        "Текст страниц без оформления. В сканах текста нет."
    ),
    "Copies the chosen pages into a new PDF. To join several files, select them and use "
    "'Combine into One PDF'.": (
        "Выбранные страницы в новый PDF. Чтобы соединить файлы, выделите их и нажмите "
        "«Собрать в один PDF»."
    ),
    "Icons are square and stored in all sizes up to 1024 x 1024.": (
        "Значок квадратный, хранится во всех размерах до 1024 x 1024."
    ),
    "All worksheets (or a number / name)": "Все (или номер / название)",
    "Delimiter": "Разделитель",
    "Semicolon (;)": "Точка с запятой (;)",
    "Comma (,)": "Запятая (,)",
    "Tab": "Табуляция",
    "Decimal separator": "Дробная часть",
    "Used for numeric cells only (1.5 becomes 1,5 with Comma). Text cells, dates and formulas "
    "are written unchanged.": "Только для чисел (1.5 или 1,5). Текст и даты не меняются.",
    "Dot (.)": "Точка (.)",
    "Formula-like text": "Текст как формула",
    "Protect: text cells starting with = + - @ are prefixed with ' so that spreadsheet programs "
    "show them as text instead of running them as formulas (the ' may be visible). Raw: values "
    "are written exactly as stored.": (
        "Защита: к тексту, который начинается с = + - @, добавляется ', чтобы таблица не "
        "выполнила его как формулу. Без изменений: как в файле."
    ),
    "Protect (prefix ')": "Защитить (знак ')",
    "Keep unchanged (raw)": "Без изменений",
    "AVIF quality: High 85, Balanced 65, Smaller file 45. "
    "Choosing a preset sets Quality; changing Quality yourself switches back to Custom.": (
        "Качество AVIF: высокое 85, среднее 65, маленький файл 45. Выбор меняет поле "
        "«Качество», а ручное изменение возвращает «Свой»."
    ),
    "JPEG quality: High 92, Balanced 82, Smaller file 65. "
    "Choosing a preset sets Quality; changing Quality yourself switches back to Custom.": (
        "Качество JPEG: высокое 92, среднее 82, маленький файл 65. Выбор меняет поле "
        "«Качество», а ручное изменение возвращает «Свой»."
    ),
    "WEBP quality: High 90, Balanced 80, Smaller file 60. "
    "Choosing a preset sets Quality; changing Quality yourself switches back to Custom.": (
        "Качество WEBP: высокое 90, среднее 80, маленький файл 60. Выбор меняет поле "
        "«Качество», а ручное изменение возвращает «Свой»."
    ),
    # MSIX: key switched off, first start, startup task
    "Version from GitHub": "Версия с GitHub",
    "Not in the Microsoft Store version": "Нет в версии из Microsoft Store",
    "Word, Excel and PowerPoint files need a protected environment that does not work inside a Microsoft Store app yet. The version of Forma from GitHub converts them.": "Файлам Word, Excel и PowerPoint нужна защищённая среда, которая пока не работает внутри приложения из Microsoft Store. Их конвертирует версия Forma с GitHub.",
    "Back": "Назад",
    "Next": "Далее",
    "Off": "Выключено",
    "No key opens Orbit, and Forma does not listen to the keyboard. Files can still be converted in this window.": "Ни одна клавиша не открывает Орбиту, и Forma не следит за клавиатурой. Конвертировать файлы можно в этом окне.",
    "Orbit is off": "Орбита выключена",
    "Select files in File Explorer and press {0}: Orbit opens at the mouse pointer with the formats these files can become. Forma reacts only to this key and does not record or send anything you type. You can choose another key or turn it off at any time under Shortcuts.": "Выделите файлы в Проводнике и нажмите {0}: у указателя мыши откроется Орбита с форматами, в которые их можно превратить. Forma реагирует только на эту клавишу и не записывает и не отправляет то, что вы печатаете. Выбрать другую клавишу или выключить её можно в любой момент в разделе «Клавиши».",
    "Got it": "Понятно",
    "Change or turn off": "Изменить или выключить",
    "Autostart was switched off in Windows. Switch Forma on in Settings → Apps → Startup.": "Автозапуск выключен в Windows. Включите Forma в разделе Параметры → Приложения → Автозагрузка.",
}

# Messages of the engines: regular expression, translation with the groups.
MESSAGES = (
    (r"'(.*)' is not in a supported format\.?", "«{0}»: формат не поддерживается."),
    (r"'(.*)' is empty\.?", "«{0}» пуст."),
    (r"'(.*)' does not exist\.?", "«{0}» не существует."),
    (r"'(.*)' is too large to process safely\.?", "«{0}» слишком большой."),
    (r"'(.*)' is damaged.*", "«{0}» повреждён или это не тот формат."),
    (r"'(.*)' is corrupted or unreadable.*", "«{0}» повреждён или не читается."),
    (r"'(.*)' is password-protected.*", "«{0}» защищён паролем."),
    (r"'(.*)' contains no text or images to export\.?", "В «{0}» нет текста и картинок."),
    (r"'(.*)' contains no text \(it may be a scan\)\.?", "В «{0}» нет текста: это скан."),
    (r"'(.*)' contains no files\.?", "В «{0}» нет файлов."),
    (r"The archive contains unsafe file names.*", "В архиве опасные имена файлов, отказ."),
    (r"The archive is too large.*", "Архив слишком большой."),
    (r"'(.*)' has no pages\.?", "В «{0}» нет страниц."),
    (r"Cannot read '(.*)': .*", "Не удалось прочитать «{0}»."),
    (r"Cannot write to '(.*)': .*", "Нет доступа на запись в «{0}»."),
    (r"This format needs LibreOffice.*", "Для этого формата нужен LibreOffice."),
    (r"The protected environment for LibreOffice.*", "Песочница не запустилась, отказ."),
    (r"This version of LibreOffice.*", "Эта версия LibreOffice не поддерживается."),
    (r"Cannot save '(.*)': .*", "Не удалось сохранить «{0}»."),
    (r"Output folder '(.*)' does not exist\.?", "Папка «{0}» не существует."),
    (
        r"Audio and video conversion needs FFmpeg.*",
        "Для аудио и видео нужен FFmpeg: установите его на странице «Движки».",
    ),
    (
        r"'(.*)' is a link or special file and was left out\.",
        "«{0}» — ссылка или особый файл, пропущен.",
    ),
    (
        r"(\d+) image\(s\) in formats that browsers.*",
        "Картинок в неподдерживаемых форматах пропущено: {0}.",
    ),
    (
        r"(\d+) part\(s\) of the document could not be converted exactly.*",
        "Частей документа, перенесённых неточно: {0} (подробности в журнале).",
    ),
    (
        r"(\d+) image\(s\) that are not part of the file were left out\.",
        "Картинок, которых нет в самом файле, пропущено: {0}.",
    ),
    (r"Cannot start the document converter: .*", "Не удалось запустить конвертер документов."),
    (
        r"Converting '(.*)' took longer than (\d+) seconds and was stopped\.",
        "«{0}»: дольше {1} с, остановлено.",
    ),
    (
        r"The document converter stopped unexpectedly on '(.*)' \(.*",
        "Конвертер документов неожиданно остановился на «{0}».",
    ),
    (r"'(.*)' contains no audio or video\.", "В «{0}» нет звука и видео."),
    (r"'(.*)' could not be inspected\.", "Не удалось изучить «{0}»."),
    (r"Cannot run (ffprobe|FFmpeg): .*", "Не удалось запустить {0}."),
    (
        r"Inspecting '(.*)' took too long.*",
        "«{0}» изучается слишком долго, возможно, файл повреждён.",
    ),
    (r"16-bit color was reduced.*", "Цвет 16 бит уменьшен до 8 бит на канал."),
    (r"16-bit grayscale was reduced.*", "Серый 16 бит уменьшен до 8 бит: больше формат не хранит."),
    (r"CMYK colors were converted.*", "Цвета CMYK переведены в RGB и могут немного отличаться."),
    (r"Could not write (.*) (?:animation|file): .*", "Не удалось записать {0}."),
    (r"Metadata is not kept when converting animations\.", "У анимаций метаданные не сохраняются."),
    (r"Output is (.*), expected (.*)\.", "Получился формат {0} вместо {1}."),
    (r"Semi-transparent pixels became.*", "Полупрозрачность потеряна: GIF её не хранит."),
    (
        r"The (\d+) x (\d+) image was centred.*",
        "Картинка {0} x {1} помещена в центр прозрачного квадрата, без растягивания.",
    ),
    (
        r"The TIFF file was saved uncompressed.*",
        "TIFF сохранён без сжатия, чтобы остались данные EXIF и GPS.",
    ),
    (r"The animation is too large.*", "Анимация слишком большая."),
    (
        r"The animation was not kept: .* first of (\d+) frames.*",
        "Анимация не сохранена: взят первый из {0} кадров.",
    ),
    (
        r"The image has (\d+) pages; only the first was converted\.",
        "В картинке страниц: {0}, взята только первая.",
    ),
    (
        r"The image was reduced from (.*) to (.*), the largest icon size\.",
        "Картинка уменьшена с {0} до {1}: больше значок не бывает.",
    ),
    (
        r"The image was scaled to the fixed icon sizes.*",
        "Картинка приведена к стандартным размерам значка.",
    ),
    (
        r"The loop count was written to the AVIF.*",
        "Число повторов записано в AVIF, но проверить его нельзя.",
    ),
    (
        r"The source does not say how often.*",
        "Число повторов неизвестно, анимация будет бесконечной.",
    ),
    (r"The written file is not a valid image: .*", "Записанная картинка не открывается."),
    (
        r"Transparent areas were filled with white.*",
        "Прозрачные места стали белыми: формат не хранит прозрачность.",
    ),
    (r"'(.*)' contains no audio track\.", "В «{0}» нет звука."),
    (
        r"'(.*)' contains no video; choose an audio format instead\.",
        "В «{0}» нет видео, выберите формат звука.",
    ),
    (
        r"(.*) encoding is not available in this FFmpeg build; (.*) was used instead\.",
        "Кодека {0} нет в этом FFmpeg, взят {1}.",
    ),
    (r"FFmpeg did not produce a valid file\.", "FFmpeg создал негодный файл."),
    (r"FFmpeg failed \(exit code (.*?)\): .*", "FFmpeg завершился с ошибкой {0}."),
    (r"Only the first 60 seconds were converted\.", "Взяты только первые 60 секунд."),
    (r"Only the first of several audio tracks was kept\.", "Взята первая звуковая дорожка."),
    (r"Only the first of several video tracks was kept\.", "Взята первая видеодорожка."),
    (r"Subtitles were not copied\.", "Субтитры не перенесены."),
    (r"The converted file contains no audio\.", "В новом файле нет звука."),
    (r"The converted file contains no video\.", "В новом файле нет видео."),
    (r"The video was dropped; only the audio was converted\.", "Взят только звук, без видео."),
    (r"There is not enough free disk space\.", "На диске не хватает места."),
    (r"Permission was denied while reading or writing a file\.", "Нет доступа к файлу."),
    (
        r"The file is damaged or not a supported media file\.",
        "Файл повреждён или это не видео и не звук.",
    ),
    (r"The file is incomplete or damaged\.", "Файл неполный или повреждён."),
    (r"This FFmpeg build lacks a required encoder\.", "В этом FFmpeg нет нужного кодека."),
    (
        r"The target format cannot store this kind of media\.",
        "Формат не может хранить такие данные.",
    ),
    (r"The installed FFmpeg cannot create (.*) files.*", "Установленный FFmpeg не создаёт {0}."),
    (r"'.*' .* contradicts .*", "Настройки противоречат друг другу."),
    (r"Option '(.*)' (?:is too long|must be).*", "Недопустимое значение настройки «{0}»."),
    (r"Unsupported option\(s\) for (.*) -> (.*): .*", "Эти настройки не подходят для {0} → {1}."),
    (r"LibreOffice did not produce a valid file\.", "LibreOffice создал негодный файл."),
    (r"Could not find a free file name.*", "Не удалось подобрать свободное имя файла."),
    (r"Could not write the PDF: .*", "Не удалось записать PDF."),
    (r"Could not write the image of page (\d+): .*", "Не удалось записать картинку страницы {0}."),
    (r"(?:Damaged JPEG structure|Not a JPEG file)\.", "JPEG повреждён."),
    (
        r"Invalid page range '(.*)'\. .* has (\d+) pages\)\.",
        "Неверные страницы «{0}», всего страниц: {1}. Пример: 1-3, 5.",
    ),
    (r"Page (\d+) could not be rendered\.", "Страницу {0} не удалось нарисовать."),
    (r"Page (\d+) has no size\.", "У страницы {0} нет размера."),
    (
        r"Page (\d+) is very large; it was rendered at (\S+) DPI.*",
        "Страница {0} очень большая, качество снижено до {1} DPI.",
    ),
    (
        r"Pages cannot be chosen when several files are combined\.",
        "При склейке файлов страницы выбрать нельзя.",
    ),
    (
        r"That is (\d+) pages; convert at most (\d+) pages.*",
        "Страниц {0}, а за раз можно не больше {1}.",
    ),
    (r"The PDF would have too many pages\.", "В PDF получилось бы слишком много страниц."),
    (
        r"The metadata of '(.*)' cannot be stored in the PDF.*",
        "Метаданные «{0}» в PDF не сохранены.",
    ),
    (r"The written PDF (?:cannot be opened|has .*)\.", "Записанный PDF не прошёл проверку."),
    (r"Conversion from (.*) to (.*) is not supported\.", "{0} в {1} не конвертируется."),
    (r"Unknown format '(.*)'\.", "Неизвестный формат «{0}»."),
    (r"'(.*)' cannot be combined with '(.*)'\.", "«{0}» нельзя соединить с «{1}»."),
    (
        r"'(.*)' has the extension '(.*)' but actually contains (.*) data\.",
        "У «{0}» расширение {1}, но внутри {2}.",
    ),
    (r"'(.*)' is not a file\.", "«{0}» — не файл."),
    (
        r"(?:Missing output file '.*'|The converter did not produce any output)\.",
        "Результат не получился.",
    ),
    (
        r"Several files cannot be combined into one (.*) file\.",
        "Несколько файлов нельзя соединить в один {0}.",
    ),
    (r"Unexpected error: .*", "Неожиданная ошибка (подробности в журнале)."),
    (r"No worksheet '(.*)'\. Available: (.*)\.", "Листа «{0}» нет. Есть: {1}."),
    (r"The workbook contains no worksheets\.", "В книге нет листов."),
    (r"Worksheet '(.*)' is empty; its CSV file is empty\.", "Лист «{0}» пуст."),
    (
        r"Worksheet '(.*)': (\d+) formula cell\(s\).*",
        "Лист «{0}»: формул без сохранённого результата: {1}, записан их текст.",
    ),
    (
        r"Worksheet '(.*)': (\d+) text cell\(s\).*",
        "Лист «{0}»: ячеек, защищённых от превращения в формулу: {1}.",
    ),
    (
        r"(\d+) formula cell\(s\) had no saved result.*",
        "Формул без сохранённого результата: {0}, записан их текст.",
    ),
    (r"(\d+) text cell\(s\) starting with.*", "Ячеек, защищённых от превращения в формулу: {0}."),
    (
        r"(\d+) cell\(s\) were longer than Excel allows.*",
        "Слишком длинных для Excel ячеек укорочено: {0}.",
    ),
    (
        r"The table is too large for an Excel worksheet\.",
        "Таблица слишком большая для листа Excel.",
    ),
    (
        r"Parts of the book are encrypted and may be missing\.",
        "Часть книги зашифрована и может отсутствовать.",
    ),
    (r"The text is not Unicode; it was read as (.*)\.", "Текст не в Юникоде, прочитан как {0}."),
)
