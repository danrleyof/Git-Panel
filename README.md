# Git-Panel

[![CI](https://github.com/danrleyof/Git-Panel/actions/workflows/ci.yml/badge.svg)](https://github.com/danrleyof/Git-Panel/actions/workflows/ci.yml)
[![Release](https://github.com/danrleyof/Git-Panel/actions/workflows/release.yml/badge.svg)](https://github.com/danrleyof/Git-Panel/actions/workflows/release.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/Qt-PySide6-41CD52?logo=qt&logoColor=white)

Painel Git desktop com GitHub embutido e **push automático agendado** para
Linux e Windows. O `git` de verdade faz o trabalho local; a API REST do GitHub
cuida do que é remoto. Interface em PySide6 com tema Fluent 2 (claro, escuro
ou seguindo o sistema).

![Git-Panel — tema claro](docs/screenshots/repositorio-claro.png)

| Tema escuro | Pull Requests |
|---|---|
| ![Git-Panel — tema escuro](docs/screenshots/repositorio-escuro.png) | ![Pull Requests](docs/screenshots/pull-requests.png) |

| Histórico | Conflitos |
|---|---|
| ![Histórico](docs/screenshots/historico-escuro.png) | ![Conflitos](docs/screenshots/conflitos.png) |

> As capturas usam repositórios fictícios (`exemplo`, `portal`) e o exemplo
> público `octocat`.

## Recursos

- **Repositório:** adicionar pasta que já é repositório git, clonar por URL,
  ver branch, `↑` commits não enviados, `↓` não baixados e `●` alterações
  locais; atualizar (fetch), pull (`pull --rebase --autostash`), push (sem
  `--force`) e abrir no GitHub.
- **Commit manual:** campo de mensagem no card **Principal** com sugestão
  automática no estilo Conventional Commits gerada pelos arquivos alterados
  (ex.: `feat(ui): adiciona commit_edit.py, main_window.py`), botões
  **Commit** (só local, `git add -A`) e **Commit + Push**. Se o campo ficar
  vazio, vale a sugestão. **Push** com alterações sem commit avisa em vez de
  enviar nada.
- **Push automático agendado por projeto:** horário, dias da semana, modo
  `Commit + push` (commita o que não é ignorado com
  `chore(auto-sync): AAAA-MM-DD HH:MM`) ou `Só push`; `pull --rebase` antes do
  push com abort limpo em conflito; corre a cada 20 s enquanto a janela está
  aberta e, opcionalmente, com o daemon em segundo plano (`systemd --user` no
  Linux, Task Scheduler no Windows). Histórico na tela e `sync.log` em JSON por
  linha.
- **Branches:** lista local e remota, criar, trocar, remover.
- **Pull Requests:** lista de PRs abertos, método de merge (merge, squash,
  rebase), aceitar merge, abrir no GitHub, detalhes, arquivos e diff, quem
  contribuiu e status das checagens.
- **Histórico:** últimos 60 commits com assunto, autor, data e refs; ao
  selecionar, mostra corpo, arquivos com `+adições −remoções` e o diff completo
  colorido.
- **Conflitos:** detecta rebase ou merge em andamento, resolve com
  **Ours (HEAD)** ou **Theirs**, edita manualmente (marcadores destacados,
  salvar bloqueado enquanto houver marcadores), **Continuar** ou **Abortar**.
- **GitHub:** token lido do `gh auth token` ou de um arquivo local com
  permissão `600` (nunca fica no repositório); avatar da conta no cabeçalho.
- **Visual:** ícone isométrico próprio, brilho espelhado no hover dos botões,
  dock flutuante, cabeçalho minimalista com conta, sol/lua, reconectar e sair.
- **Bandeja e instância única:** o app vive na bandeja (menu **Open · Clone ·
  Quit**); abrir o app de novo só traz a janela existente para frente.

## Download

Arquivos prontos na página de [releases](https://github.com/danrleyof/Git-Panel/releases/latest):

| Plataforma | Arquivo | Observação |
|---|---|---|
| Linux x86_64 | `Git-Panel-x86_64.AppImage` | `chmod +x` e execute. Precisa do `git` instalado |
| Windows x64 | `Git-Panel.exe` | Executável único. Precisa do `git` no PATH |

## Rodando do código

Requer Python 3.11+ e `git`.

```bash
python3 -m venv .venv
.venv/bin/pip install -e .          # Windows: .venv\Scripts\pip install -e .
.venv/bin/git-panel                 # abre a janela
```

## CLI

```bash
git-panel list
git-panel add ~/projetos/app
git-panel clone https://github.com/usuario/repo.git
git-panel status
git-panel schedule ~/projetos/app --time 18:00 --days all --mode commit_push --enable
git-panel sync ~/projetos/app      # roda agora
git-panel daemon --once            # verifica a agenda uma vez
git-panel daemon                   # agendador headless (loop de 20 s)
git-panel autostart install        # registra o daemon para iniciar com o sistema
git-panel autostart status
git-panel autostart uninstall
```

## Onde ficam as coisas

| O quê | Linux | Windows |
|---|---|---|
| Config e agenda | `~/.config/git-panel/config.json` | `%APPDATA%\git-panel\config.json` |
| Token do GitHub (opcional) | `~/.config/git-panel/token` | `%APPDATA%\git-panel\token` |
| Log de sync | `~/.config/git-panel/sync.log` | `%APPDATA%\git-panel\sync.log` |
| Locks por repo | `~/.config/git-panel/locks/` | `%APPDATA%\git-panel\locks\` |
| Clones por URL | `~` | `C:\` (ou `C:\Users\<você>` sem permissão) |

## Estrutura

```
git_panel/
  cli.py               entrada de linha de comando e da GUI
  core/                git_runner, repo, sync, scheduler, daemon, github, config, autostart, paths
  ui/                  main_window, pages, components, effects, icons, theme, diff_view, notify, workers, app
  resources/           icon.png, icon.ico, icons/*.svg
packaging/             entry.py, AppRun, .desktop, build_appimage.sh, build_windows.ps1, make_icons.py
tests/                 suíte unittest (97 testes) com repos git reais em diretório temporário
docs/screenshots/      capturas usadas no README
.github/workflows/     ci.yml (testes) e release.yml (AppImage + exe em tags v*)
```

## Testes

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -t .
```

Os testes de sync usam repositórios git de verdade em diretório temporário
(bare + clones): commit/push, `no_changes`, `push_only`, divergência com
rebase, conflito, HEAD destacado, branch sem upstream, hook que falha, lock
concorrente e agenda vencida. Branches, diff, histórico e conflitos
(rebase/merge, ours/theirs, continuar/abortar) também rodam contra repos git
reais; o cliente GitHub é testado com `urllib` mockado; tema/tokens/QSS,
persistência e componentes visuais têm testes próprios. Os testes de UI abrem
a janela em modo offscreen.

## Build

```bash
# Linux — gera dist/Git-Panel-x86_64.AppImage (precisa de pyinstaller e curl)
pip install -e . pyinstaller
./packaging/build_appimage.sh

# Windows — gera dist\Git-Panel.exe (PowerShell, na raiz do projeto)
pip install -e . pyinstaller
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1

# Ícones (icon.png e icon.ico) a partir do renderer isométrico
python packaging/make_icons.py
```

As tags `v*` disparam o workflow de release, que testa, compila o AppImage e o
`Git-Panel.exe` e publica os dois com `SHA256SUMS`.

## Licença

[MIT](LICENSE). Créditos de componentes de terceiros em [NOTICE](NOTICE).
