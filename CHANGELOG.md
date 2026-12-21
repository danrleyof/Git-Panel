# Changelog

Todas as mudanças notáveis deste projeto são documentadas aqui.
O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/)
e o projeto adota [Semantic Versioning](https://semver.org/lang/pt-BR/).

## [1.1.1] - 2026-12-21

### Corrigido

- O socket de instância única (`/tmp/git-panel-single-instance`) é removido ao
  sair pelo app (X do cabeçalho ou Quit da bandeja), sem deixar arquivo órfão.
  Um socket de uma execução anterior nunca impede abrir de novo: o app o
  descarta antes de escutar.

## [1.1.0] - 2026-12-21

### Adicionado

- **Commit manual na tela:** campo de mensagem, botões **Commit**
  (`git add -A` + commit, sem push) e **Commit + Push** no card Principal.
- **Sugestão de mensagem** estilo Conventional Commits a partir dos arquivos
  alterados (`feat`, `docs`, `test`, `build`, `ci`, `refactor`,
  `chore`, com escopo quando todos os arquivos estão na mesma pasta). Campo
  vazio usa a sugestão; a sugestão aparece no placeholder enquanto há
  alterações locais.
- **Push manual protegido:** com alterações sem commit e nada à frente, o
  botão Push mostra um aviso ("Alterações sem commit") em vez de não fazer
  nada. Se houver commits locais, o Push envia normalmente.
- Testes para a sugestão de mensagem, para o commit manual (mensagem digitada,
  gerada, arquivos ignorados, detached HEAD, integração com o auto-sync) e
  para o fluxo na janela.

## [1.0.0] - 2026-12-21

### Adicionado

- **Painel desktop em PySide6** com tema Fluent 2 (claro, escuro e sistema),
  dock de navegação flutuante e cinco páginas: Repositório, Branches, Pull
  Requests, Histórico e Conflitos.
- **Gestão de repositórios:** adicionar pasta local, clonar por URL, remover,
  status de branch, commits à frente/atrás e alterações locais.
- **Ações Git:** fetch, pull (`--rebase --autostash`), push sem `--force` e
  abrir o repositório no GitHub.
- **Push automático agendado** por projeto: horário, dias da semana, modo
  `commit + push` ou `só push`, `pull --rebase` antes do push com abort limpo
  em conflito, histórico de sync e log em JSON por linha.
- **Daemon headless** (`git-panel daemon`) com integração de autostart:
  `systemd --user` no Linux e Task Scheduler no Windows.
- **Integração GitHub** via `gh auth token` ou Personal Access Token salvo
  localmente: avatar da conta, lista e merge de pull requests, detalhes/diff
  de PR, contribuidores da página de PRs e status das checagens.
- **Branches:** listagem local/remota, criação, troca, checkout e remoção.
- **Histórico:** últimos commits com autor, corpo, arquivos e diff colorido.
- **Conflitos:** detecção de rebase/merge em andamento, resolução com
  `ours`/`theirs`, editor manual com destaque de marcadores e
  continuar/abortar.
- **Visual:** ícone isométrico próprio, brilho espelhado no hover dos botões,
  cabeçalho minimalista com conta, sol/lua, reconectar e sair, ícones SVG
  próprios e notificações nativas pela bandeja.
- **Bandeja:** menu Open · Clone · Quit; fechar a janela esconde para a
  bandeja e o botão X do cabeçalho encerra de verdade.
- **Instância única:** abrir o app de novo apenas traz a janela existente para
  frente.
- **Empacotamento:** AppImage para Linux (`packaging/build_appimage.sh`) e
  executável `Git-Panel.exe` para Windows (`packaging/build_windows.ps1`),
  scripts de CI e de release em tags `v*`.

### Corrigido

- Processo que ficava vivo após fechar: a saída agora salva a configuração e
  encerra com `os._exit(0)`, sem travar no teardown das threads de rede.
- `SIGINT`/`SIGTERM` encerram o app imediatamente.

[1.1.1]: https://github.com/danrleyof/Git-Panel/releases/tag/v1.1.1
[1.1.0]: https://github.com/danrleyof/Git-Panel/releases/tag/v1.1.0
[1.0.0]: https://github.com/danrleyof/Git-Panel/releases/tag/v1.0.0
