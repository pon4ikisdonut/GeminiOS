# GeminiOS Official Package Repository (`gem`)

**Official package manifest repository for GeminiOS 2.2.1 ("Aurora")**

Этот репозиторий содержит манифесты пакетов для нативного пакетного менеджера `gem` операционной системы GeminiOS.

GeminiOS — независимая фанатская разработка, не продукт Google.

## Структура репозитория

- `index.json` — основной индекс репозитория со списком и метаданными всех доступных пакетов.
- `packages/` — манифесты пакетов в формате `.gem.toml`.
- `.github/workflows/publish-repo.yml` — автоматический CI workflow, который валидирует манифесты и пересобирает `index.json` при каждом коммите.

## Доступные пакеты

| Пакет | Версия | Описание |
|---|---|---|
| `geminios-core` | 2.2.1-1 | Менеджер gem, обновление системы, оформление GRUB и настройки |
| `geminid` | 2.2.1-1 | Пользовательский сервис ИИ с поддержкой Gemini API, авто-фоллбэком на локальную Gemma и Agent Mode |
| `gemini-cli` | 2.2.1-1 | Консольный ассистент (`gemini`, `ask`), утилита диагностики `gemini-doctor` и шелл-хуки |
| `gemini-overlay` | 2.2.1-1 | Material Design 3 Spotlight / AI Agent оверлей (Super+G) и интеграция с Dolphin |
| `gemini-oobe` | 2.2.1-1 | Центр GeminiOS, интеграция Google, настройка статистики |
| `geminios-plasma-m3` | 2.2.1-1 | Тема оформления KDE Plasma 6 в стиле Google Material Design 3 Dark, обои и виджеты |
| `geminios-plymouth` | 2.2.1-1 | OLED Dark Plymouth экран загрузки |
| `geminios-sddm` | 2.2.1-1 | Material Design 3 Dark экран входа SDDM на QML |
| `ollama-gemma` | 2.2.1-1 | Хелпер локальной модели Gemma AI через Ollama под управлением hwcheck |

## Использование в GeminiOS 2.x

[Скачать девять архивов и SHA-256](https://github.com/pon4ikisdonut/geminios-repo/releases/tag/v2.2.1-1) · [Скачать ISO Aurora](https://github.com/pon4ikisdonut/GeminiOS/releases/tag/v2.2.1)

Ветка `2.x` предназначена для Aurora. Для Spark 1.x сохранена ветка `main`. Установка этих пакетов поверх Spark не переносит настройки и системные службы. Для перехода с 1.x сохраните данные и выполните чистую установку.

В ISO **2.2.1 NetInstall** и **2.0.0 Core** канал `2.x` уже выбран. Откройте «Обновления и приложения» в Центре или выполните `sudo gemini-update`. Проверить версию без установки можно командой `gemini-update check`. Номер `2.2.1-1` обозначает первую сборку компонентов для выпуска ОС 2.2.1.

Только в первом ISO 2.0.0 из двух частей указан старый канал `main`. В установленной Aurora откройте `sudoedit /etc/gem/gem.conf`, найдите раздел `[repo.geminios-main]` и обновите в нём значения `branch`, `base_url` и `index_url` по образцу ниже. Сохраните файл и выполните `sudo gem system update`, затем `gem system check`. После этого станет доступен `sudo gemini-update`.

Конфигурация в `/etc/gem/gem.conf`:

```toml
[repo.geminios-main]
enabled = true
type = "github-manifest"
owner = "pon4ikisdonut"
repo = "geminios-repo"
branch = "2.x"
base_url = "https://raw.githubusercontent.com/pon4ikisdonut/geminios-repo/2.x"
index_url = "https://raw.githubusercontent.com/pon4ikisdonut/geminios-repo/2.x/index.json"
```

Команды управления:

```bash
# Обновить индекс манифестов
sudo gem update

# Поиск пакетов с AI
gem search --ai "video editor"

# Установка пакета
sudo gem install gemini-cli

# Установка из Arch Linux / AUR через мост
sudo gem repo enable arch
sudo gem repo enable aur
sudo gem install arch:fastfetch aur:visual-studio-code-bin
```
