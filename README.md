<h1 align="center">GeminiOS 2.1.0 ("Aurora")</h1>

<p align="center">
  <img src="src/themes/logo/geminios-logo.svg" alt="GeminiOS Logo" width="130" height="130" />
</p>

<p align="center">
  <strong>GeminiOS, powered by Linux — With Love, With Gemini</strong><br>
  <em>Дистрибутив на базе Arch Linux с KDE Plasma 6, центром управления, пакетным менеджером gem и опциональным ИИ.</em>
</p>

<p align="center">
  <a href="https://github.com/pon4ikisdonut/GeminiOS/actions/workflows/ci.yml"><img src="https://github.com/pon4ikisdonut/GeminiOS/actions/workflows/ci.yml/badge.svg" alt="GeminiOS CI" /></a>
  <img src="https://img.shields.io/badge/Release-2.1.0_Aurora-A8C7FA?logo=linux" alt="Version 2.1.0" />
  <img src="https://img.shields.io/badge/KDE-Plasma_6-blue?logo=kde" alt="KDE Plasma 6" />
</p>

## GeminiOS 2.1.0 Aurora · NetInstall

[Скачать NetInstall ISO для x86_64, 1,22 ГиБ](https://github.com/pon4ikisdonut/GeminiOS/releases/download/v2.1.0/GeminiOS-2.1.0-NetInstall-x86_64.iso) · [SHA-256](https://github.com/pon4ikisdonut/GeminiOS/releases/download/v2.1.0/GeminiOS-2.1.0-NetInstall-x86_64.iso.sha256) · [Описание релиза](https://github.com/pon4ikisdonut/GeminiOS/releases/tag/v2.1.0)

![Первый вход в GeminiOS 2.1.0 после сетевой установки](docs/images/aurora-2.1.png)

- **Сетевая установка** запускает графический мастер прямо с флешки. На ISO есть ядро, прошивки, NetworkManager, средства разметки и компоненты GeminiOS. Подключите интернет по кабелю или через кнопку Wi-Fi. Для установки без сети доступен [прошлый выпуск 2.0.0 Core](https://github.com/pon4ikisdonut/GeminiOS/releases/tag/v2.0.0).
- **Полный рабочий стол при первом входе** включает KDE Plasma 6, Firefox, Dolphin, Konsole, Kate, Ark, Okular, Gwenview, Spectacle, Haruna, локализации, драйверы Vulkan и средства разработки. Мастер загружает и проверяет подписанные пакеты Arch во время установки. Объём зависит от актуальных версий на зеркалах.
- **Google и Диск** открывает сетевые учётные записи KDE и Google Диск в Dolphin. Выберите «Добавить аккаунт» и Google. Почта, календарь, документы, Meet, Фото и Gemini открываются в Firefox. Сеанс браузера и аккаунт KDE настраиваются отдельно. Вход в Linux остаётся локальным.
- **Приватность** позволяет по отдельности выбрать статистику профилей, установок, страны, CPU, RAM, GPU и сбоев служб. Изначально всё выключено. Доступны предпросмотр и полный отказ. [Состав отчётов, хранение и отключение](firebase/README.md).
- **Установщик** поддерживает UEFI, BIOS, ext4 и Btrfs. Интерфейс установленной системы доступен на русском, украинском и английском языках. Образ и выбранный диск проверяются до разметки.

## Установка

![Мастер сетевой установки GeminiOS 2.1.0 в режиме UEFI](docs/images/netinstall.png)

Скачайте ISO и файл контрольной суммы в одну папку. Образ NetInstall распространяется одним файлом.

1. Для ПК x86_64 подготовьте флешку от 4 ГиБ. Проверьте образ командой из каталога с ISO и файлом контрольной суммы.
   ```bash
   sha256sum -c GeminiOS-2.1.0-NetInstall-x86_64.iso.sha256
   ```
2. Запишите образ на флешку в режиме образа диска и загрузитесь в нужном режиме UEFI или BIOS. Secure Boot без самостоятельной подписи не поддерживается. При проблемах с графикой выберите Safe Graphics в меню GRUB.
3. В мастере подключитесь к сети. Для Wi-Fi нажмите «Connect to Wi-Fi / Network settings», выберите «Activate a connection», сеть и введите пароль. Закройте nmtui через «Quit». Рекомендуется от 4 ГиБ оперативной памяти. Скачиваемые пакеты временно хранятся в ОЗУ.
4. Сделайте резервную копию. **Установщик стирает весь выбранный диск.** Выберите диск от 12 ГиБ плюс swap, рекомендуется 24 ГиБ или больше. Укажите имя, пароль и путь диска для подтверждения. Перед разметкой мастер проверит образ, скачает пакеты (при выпуске около 1,04 ГиБ), проверит подписи и повторно проверит диск. При сбое загрузки нажмите «Back to setup», восстановите сеть и повторите попытку. Установка рядом с другой ОС и шифрование разделов в мастере не предусмотрены.
5. После успешной установки отключите носитель и загрузитесь с диска. Войдите с созданным паролем. Root заблокирован, для администрирования используйте `sudo`.

Для перехода с 1.x рекомендуется чистая установка после резервного копирования. Архивы компонентов 2.1.0 предназначены для системы 2.x. Они не переносят старые службы, правила доступа и системные настройки.

## Пакеты Aurora

[Репозиторий для 2.x](https://github.com/pon4ikisdonut/geminios-repo/tree/2.x) · [Архивы компонентов и SHA-256](https://github.com/pon4ikisdonut/geminios-repo/releases/tag/v2.1.0-1)

В NetInstall и 2.0.0 Core уже включён канал `2.x`. Переустановка при переходе с 2.0.0 Core не требуется. Для добавления полного комплекта программ после обновления выполните `sudo gemini-update desktop`. В Центре выберите «Обновления и приложения» или запустите `sudo gemini-update`. Менеджер предварительно проверит версии, манифесты и SHA-256 всех девяти компонентов, если доступна новая сборка. После подтверждения pacman обновит Arch, затем установится комплект GeminiOS. При ошибке копирования обновлятор восстановит заменённые им файлы. Обновления Arch откатываются отдельно. Перед обновлением сохраняйте резервную копию.

Если вы устанавливали первый образ 2.0.0 из двух частей, см. [инструкцию для прежней сборки](https://github.com/pon4ikisdonut/geminios-repo/tree/2.x#использование-в-geminios-2x). Канал `main` оставлен для 1.x.

## Ежедневное использование

| Действие | Команда или сочетание |
|---|---|
| Открыть центр управления | `gemini-center` |
| Проверить доступный выпуск | `gemini-update check` |
| Обновить систему и ядро | `sudo gemini-update` |
| Установить или восстановить набор приложений | `sudo gemini-update desktop` |
| Проверить компоненты GeminiOS по локальному индексу | `gem system check` |
| Диагностика без отправки данных | `gemini-doctor` или `gemini-doctor --json` |
| Открыть Spotlight | Super + G |
| Подготовить запрос из буфера обмена | Super + Shift + G |
| Проверить настройки ИИ | `gemini status` |
| Ввести API-ключ без записи в историю команд | `gemini set-key` |
| Использовать только локальную модель | `gemini --local "Объясни команду lsblk"` |
| Получить план действий | `gemini --agent "Проверь состояние сети"` |

Облачные запросы отправляют текст и контекст диалога поставщику модели. Команды `gemini-doctor --ai` и `--fix` передают сводку ассистенту. Не отправляйте пароли, токены или конфиденциальные файлы. Диалоги Spotlight хранятся в `~/.local/share/geminios/chats.json`, ключ после настройки — в `~/.config/geminid/geminid.conf` с правами 0600. Проверить службу можно через `systemctl --user status geminid`.

Для локальной Gemma запустите мастер «Настроить Gemini» или установите Ollama вручную. Модель загружается отдельно, для первой загрузки нужны сеть и свободное место.

```bash
sudo pacman -Syu ollama
sudo systemctl enable --now ollama
gemini enable-gemma
```

## Сборка и проверка

На Linux x86_64 с Docker и поддержкой привилегированных контейнеров выполните следующие команды из корня проекта. Зависимости Arch обновляются, поэтому версии пакетов разных сборок могут отличаться.

```bash
bash build.sh --repo-tarballs
python3 tests/verify_geminios.py
bash build.sh --docker
python3 tests/verify_iso.py
bash build.sh --qemu
```

Путь к образу — `out/GeminiOS-2.1.0-NetInstall-x86_64.iso`. Рядом лежит файл `.sha256`. Внутри ISO доступны список пакетов установщика `live/packages.txt`, план установки `live/target.list` и контрольная сумма `live/filesystem.sha256`. Для проверки ISO нужны Python 3.11+ и bsdtar. Команда `python3 tests/verify_iso.py --boot` дополнительно запускает ядро образа в QEMU без сети и дисков и проверяет запуск графического мастера, сетевые инструменты и список пакетов. Для проверки подключения как USB-накопителя используйте `python3 tests/verify_iso.py --usb`. Интерфейс можно проверить командой `python3 tests/verify_ui.py` с установленным PyQt6. Загрузчик проверяйте отдельно через `bash build.sh --qemu`.

Архивы девяти компонентов попадают в `out/repo-releases/2.1.0-1/`. Скрипт обновляет SHA-256 в манифестах. Для распространения через `gem` нужно отдельно опубликовать архивы в [релизе пакетов](https://github.com/pon4ikisdonut/geminios-repo/releases/tag/v2.1.0-1) и обновить [манифесты в ветке 2.x](https://github.com/pon4ikisdonut/geminios-repo/tree/2.x). Ограничение сборки составляет 1900 МиБ на один образ. Сборка ничего не публикует. Для новых выпусков используйте [инструкцию по публикации](CONTRIBUTING.md#образы-netinstall). Добавляйте только доверенные репозитории, поскольку пакеты устанавливаются с правами администратора.

## 🚀 Как внести свой вклад (Fork & Pull Requests)

Мы приветствуем пулл-реквесты от всех участников сообщества! Любой желающий может сделать форк, улучшить систему и отправить свои изменения на ревью:

1. **Форкните репозиторий:** Нажмите кнопку **Fork** в правом верхнем углу страницы репозитория [pon4ikisdonut/GeminiOS](https://github.com/pon4ikisdonut/GeminiOS).
2. **Склонируйте свой форк:**
   ```bash
   git clone https://github.com/<ваш-логин>/GeminiOS.git
   cd GeminiOS
   ```
3. **Создайте ветку для новой функции или фикса:**
   ```bash
   git checkout -b feat/super-feature
   ```
4. **Внесите изменения и запустите автотесты:**
   ```bash
   python tests/verify_geminios.py
   ```
   *Проверьте итоговую строку и отсутствие ошибок.*
5. **Закоммитьте изменения по стандарту Conventional Commits:**
   ```bash
   git commit -m "feat: add support for new Material 3 icon theme"
   ```
6. **Запушьте ветку и откройте Pull Request:**
   Перейдите на GitHub и откройте **Pull Request** в ветку `main` репозитория `pon4ikisdonut/GeminiOS`.
7. **Ревью и мердж:** Мейнтейнер (@pon4ikisdonut) проверит предложенные изменения и примет ваш PR в дистрибутив!

Подробные инструкции смотрите в документе [CONTRIBUTING.md](CONTRIBUTING.md).

---

## 📁 Структура репозитория

| Каталог / Файл | Назначение |
|---|---|
| `build.sh` | Главный скрипт сборки ISO, Docker-контейнера и пакетов |
| `Dockerfile` | Окружение изолированного сборщика `geminios-builder:2.1.0` |
| `config/` | Системный брендинг, `os-release`, `geminios-release`, настройки sysctl |
| `geminios-repo/` | Локальные манифесты репозитория `gem` (`index.json` + `*.gem.toml`) |
| `src/gem/` | Исходный код пакетного менеджера `gem` и bash-completion |
| `src/geminid/` | Пользовательская служба ИИ, Gemini/Gemma и планировщик |
| `src/installer/` | Графический PyQt6 установщик на диск и бэкенд разметки/установки |
| `src/integrations/` | Центр управления, настройка OOBE, оверлей `Super+G`, плагины Dolphin, CLI |
| `src/live-initcpio/` | Хуки mkinitcpio для Live-носителя (overlayfs и обнаружение метки) |
| `src/themes/` | Оформление: KDE Plasma 6 M3 Dark, SDDM, Plymouth, GRUB2, обои |
| `tests/` | Набор автоматических тестов верификации целостности `verify_geminios.py` |

---

## 💬 Контакты и сообщество

- **GitHub репозиторий пакетов:** [pon4ikisdonut/geminios-repo](https://github.com/pon4ikisdonut/geminios-repo)
- **Мейнтейнер:** [@pon4ikisdonut](https://github.com/pon4ikisdonut)
- **Лицензия:** GPLv3 / MIT
