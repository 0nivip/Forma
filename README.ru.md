<div align="center">

<img src="docs/images/logo.png" width="112" alt="Логотип Forma">

# Forma

**Конвертируйте файлы прямо на своём компьютере. Быстро, приватно, бесплатно.**

Выделите файлы в Проводнике, нажмите **Ctrl**, выберите формат. Готово.

[![Скачать для Windows](https://img.shields.io/badge/%D0%A1%D0%BA%D0%B0%D1%87%D0%B0%D1%82%D1%8C-%D0%B4%D0%BB%D1%8F%20Windows-e11d2e?style=for-the-badge)](https://github.com/0nivip/Forma/releases/latest/download/Forma-Setup.exe)

[English](README.md) · Русский

<img src="docs/images/orbit.png" width="460" alt="Орбита, круговое меню Forma">

</div>

## Почему Forma

- **Одна клавиша.** Орбита, круговое меню, открывается у курсора и показывает только те форматы, в
  которые ваши файлы действительно можно превратить. Работает и при перетаскивании файлов.
- **Приватно.** Ничего не загружается в интернет. Ни аккаунта, ни статистики, ни рекламы.
- **Бережно.** Существующие файлы не перезаписываются, исходные остаются, о потерях Forma
  предупреждает.
- **Безопасно.** Офисные файлы LibreOffice открывает в песочнице: без сети и без доступа к вашим
  файлам.
- **Легко.** Ждёт в фоне и не нагружает процессор.
- **Под вас.** Своя раскладка Орбиты, пресеты, цвета и 9 языков.

## Форматы

| | Чтение и запись | Движок |
|---|---|---|
| 🖼️ **Картинки** | PNG, JPEG, WebP, AVIF, GIF, BMP, TIFF, ICO, JPEG 2000, TGA, QOI, DDS, PCX, PPM, ICNS, SGI *(чтение: PSD, CUR)* | встроен |
| 📄 **PDF** | в картинки и текст, из картинок и документов, склейка, выбор страниц | встроен |
| 📝 **Документы** | TXT, Markdown, HTML, PDF *(чтение: DOCX, ODT, EPUB, FB2)* | встроен |
| 📊 **Таблицы** | XLSX, CSV, JSON *(запись: HTML, Markdown)* | встроен |
| 🗜️ **Архивы** | ZIP, TAR, TGZ | встроен |
| 🎬 **Видео** | MP4, MKV, WebM, MOV, AVI, M4V, WMV, FLV, MPEG, TS, 3GP *(запись: GIF, только звук)* | FFmpeg, одна кнопка |
| 🎵 **Звук** | MP3, WAV, FLAC, AAC, M4A, OGG, Opus, WMA, AIFF, AC-3, MKA *(чтение: AMR)* | FFmpeg, одна кнопка |
| 💼 **Офис** | DOCX, DOC, ODT, RTF, XLSX, XLS, ODS, PPTX, PPT, ODP и PDF с исходным оформлением | LibreOffice 26.8, если установлен |

Подробности и ограничения (на английском): [docs/DETAILS.md](docs/DETAILS.md)

## Установка

1. Скачайте **[Forma-Setup.exe](https://github.com/0nivip/Forma/releases/latest/download/Forma-Setup.exe)**
   (Windows 10 версии 1809 или новее, 64 бита).
2. Запустите. Права администратора не нужны.
3. Выделите файлы в Проводнике и коротко нажмите **Ctrl**.

У Forma пока нет цифровой подписи, поэтому Windows может показать *«Система Windows защитила ваш
компьютер»*. Сравните файл с файлом `.sha256` из того же
[выпуска](https://github.com/0nivip/Forma/releases), затем *Подробнее → Выполнить в любом случае*.
Удаление: *Параметры → Приложения → Forma → Удалить*.

## Поддержать

Forma бесплатная. Если она помогла вам:

- ⭐ **поставьте звезду** на GitHub: это бесплатно и помогает другим найти программу
- ❤️ поддержите на [GitHub Sponsors](https://github.com/sponsors/0nivip),
  [Ko-fi](https://ko-fi.com/0nivip) или [Patreon](https://www.patreon.com/cw/0nivip)

## Идеи и участие

Идеи и сообщения об ошибках можно оставить
[здесь](https://github.com/0nivip/Forma/issues/new/choose). Pull request тоже рассматриваются:
ускорение, новые форматы, правки переводов. Как запустить, проверить и собрать Forma:
[CONTRIBUTING.md](CONTRIBUTING.md).

## Сделано с Claude Code

Forma делает [0nivip](https://github.com/0nivip) вместе с
[Claude Code](https://claude.com/claude-code): идеи, решения и проверка за человеком, большая часть
кода написана ИИ. Скрывать тут нечего: главное, что программа помогает.

## Лицензия

Forma бесплатна для личного и другого некоммерческого использования по лицензии
[PolyForm Noncommercial 1.0.0](LICENSE.md). Для коммерческого нужно отдельное разрешение автора.
Чужие программы в составе Forma сохраняют свои лицензии: [THIRD_PARTY.md](THIRD_PARTY.md).
