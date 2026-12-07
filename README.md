<h1 align="center">GeminiOS 2.0.0 ("Aurora")</h1>

<p align="center">
  <img src="src/themes/logo/geminios-logo.svg" alt="GeminiOS Logo" width="130" height="130" />
</p>

<p align="center">
  <strong>GeminiOS, powered by Linux — With Love, With Gemini</strong><br>
  <em>Дистрибутив на базе Arch Linux с KDE Plasma 6, центром управления, пакетным менеджером gem и опциональным ИИ.</em>
</p>

<p align="center">
  <a href="https://github.com/pon4ikisdonut/GeminiOS/actions/workflows/ci.yml"><img src="https://github.com/pon4ikisdonut/GeminiOS/actions/workflows/ci.yml/badge.svg" alt="GeminiOS CI" /></a>
  <img src="https://img.shields.io/badge/Release-2.0.0_Aurora-A8C7FA?logo=linux" alt="Version 2.0.0" />
  <img src="https://img.shields.io/badge/KDE-Plasma_6-blue?logo=kde" alt="KDE Plasma 6" />
</p>

## Что нового в Aurora

- **Центр GeminiOS** открывается при первом входе. На одном экране доступны состояние памяти и диска, диагностика, обои, приложения, настройки ИИ и обновление пакетов Arch. В Live-сеансе здесь запускается установщик.
- **Рабочий стол** включает Firefox, Dolphin, Kate, Ark, Okular, Gwenview, Spectacle и Haruna. Для сети и звука используются NetworkManager, Bluetooth и PipeWire. Включены UFW и синхронизация времени.
- **Установщик** работает без сети, предлагает ext4 и Btrfs, UEFI и BIOS, русский, украинский и английский языки системы. Он проверяет Live-образ, наличие свободного диска и его идентификатор перед разметкой.
- **Приватность**. ИИ работает от имени текущего пользователя через локальный Unix-сокет. Системная диагностика по умолчанию остаётся на компьютере. План агента требует ручного запуска команд. Буфер обмена открывается как черновик.
- **Обслуживание**. Ядро получает обновления вместе с системой. В образе сохранены документация, локализации и прошивки. При первой загрузке создаётся локальная связка ключей pacman.

Из сборки удалены перехват клавиатуры с принудительным kernel panic, имитация активации и правило polkit, разрешавшее произвольный запуск Python с правами root.

## Установка

**[Скачать GeminiOS 2.0.0 Aurora для x86_64](https://github.com/pon4ikisdonut/GeminiOS/releases/tag/v2.0.0)**

На GitHub образ разделён на два файла. Скачайте обе части `.iso.001` и `.iso.002` и файл `.iso.sha256` в одну папку. В Linux объедините части командой ниже. Для Windows в описании релиза есть команда для `cmd.exe`.

```bash
cat GeminiOS-2.0.0-x86_64.iso.001 GeminiOS-2.0.0-x86_64.iso.002 > GeminiOS-2.0.0-x86_64.iso
```

Если вы собрали ISO самостоятельно, сразу переходите к проверке контрольной суммы.

1. Для ПК x86_64 подготовьте флешку от 4 ГиБ. Проверьте образ командой из каталога с ISO и файлом контрольной суммы.
   ```bash
   sha256sum -c GeminiOS-2.0.0-x86_64.iso.sha256
   ```
2. Запишите образ на флешку в режиме образа диска и загрузитесь в нужном режиме UEFI или BIOS. Secure Boot без самостоятельной подписи не поддерживается. При проблемах с графикой выберите Safe Graphics в меню GRUB.
3. В Live-системе автоматически открывается Plasma. Логин и пароль — `gemini`. Доступ через `sudo` без пароля действует только в Live-сеансе. Для проверки системы без установки просто закройте центр.
4. Сделайте резервную копию данных. **Установщик стирает весь выбранный диск.** Для установки нужно от 12 ГиБ плюс выбранный swap. Введите путь диска для подтверждения. Установка рядом с другой ОС и шифрование разделов в мастере не предусмотрены.
5. После успешной установки отключите носитель и загрузитесь с диска. Войдите с созданным паролем. Root заблокирован, для администрирования используйте `sudo`.

Для перехода с 1.x рекомендуется чистая установка после резервного копирования. Архивы компонентов 2.0.0 предназначены для системы 2.x. Они не переносят старые службы, правила доступа и системные настройки.

## Пакеты Aurora

[Репозиторий для 2.x](https://github.com/pon4ikisdonut/geminios-repo/tree/2.x) · [Архивы компонентов и SHA-256](https://github.com/pon4ikisdonut/geminios-repo/releases/tag/v2.0.0)

Для первой сборки ISO 2.0.0 один раз [переключите источник пакетов на ветку `2.x`](https://github.com/pon4ikisdonut/geminios-repo/blob/2.x/README.md#использование-в-geminios-2x) в `/etc/gem/gem.conf`. Затем выполните `sudo gem update` и `gem system check`. Ветка `main` остаётся для 1.x.

## Ежедневное использование

| Действие | Команда или сочетание |
|---|---|
| Открыть центр управления | `gemini-center` |
| Обновить пакеты Arch и ядро | `sudo pacman -Syu` |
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

Путь к образу — `out/GeminiOS-2.0.0-x86_64.iso`. Рядом лежит файл `.sha256`. Внутри ISO доступны список версий `live/packages.txt` и контрольная сумма `live/filesystem.sha256`. Для проверки ISO нужны Python 3.11+ и bsdtar. Команда `python3 tests/verify_iso.py --boot` дополнительно запускает ядро образа в QEMU без сети и дисков и проверяет запуск Plasma, центра и ИИ. Для проверки подключения как USB-накопителя используйте `python3 tests/verify_iso.py --usb`. Интерфейс можно проверить командой `python3 tests/verify_ui.py` с установленным PyQt6. Загрузчик проверяйте отдельно через `bash build.sh --qemu`.

Архивы девяти компонентов попадают в `out/repo-releases/2.0.0/`. Скрипт обновляет SHA-256 в манифестах. Для распространения через `gem` нужно отдельно опубликовать архивы в [релизе пакетов](https://github.com/pon4ikisdonut/geminios-repo/releases/tag/v2.0.0) и обновить [манифесты в ветке 2.x](https://github.com/pon4ikisdonut/geminios-repo/tree/2.x). Сборка ничего не публикует. Добавляйте только доверенные репозитории, поскольку пакеты устанавливаются с правами администратора.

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
| `Dockerfile` | Окружение изолированного сборщика `geminios-builder:2.0.0` |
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
