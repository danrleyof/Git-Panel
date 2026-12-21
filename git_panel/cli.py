"""CLI do Git Panel: GUI, daemon, sync manual, agenda e autostart."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime

from .core import autostart, daemon, paths, scheduler
from .core.config import ConfigStore, MODE_COMMIT_PUSH, MODE_PUSH_ONLY
from .core.repo import clone_repo, inspect_repo
from .core.sync import run_sync

DAY_NAMES = {"seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "dom": 6}


def _parse_days(value: str) -> tuple[int, ...]:
    text = value.strip().lower()
    if text in ("all", "todos", "todo"):
        return (0, 1, 2, 3, 4, 5, 6)
    if text in ("weekdays", "uteis", "dias-uteis"):
        return (0, 1, 2, 3, 4)
    days: list[int] = []
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if part.isdigit():
            day = int(part)
        elif part in DAY_NAMES:
            day = DAY_NAMES[part]
        else:
            raise ValueError(f"dia invalido: {part!r} (use seg,ter,qua,qui,sex,sab,dom ou all)")
        if not 0 <= day <= 6:
            raise ValueError(f"dia fora do intervalo: {part!r}")
        days.append(day)
    if not days:
        raise ValueError("nenhum dia informado")
    return tuple(sorted(set(days)))


def _cmd_list(_args: argparse.Namespace) -> int:
    store = ConfigStore()
    if not store.repos:
        print("nenhum repositorio cadastrado")
        return 0
    for repo in store.repos:
        auto = repo.auto_sync
        state = "ligado" if auto.enabled else "desligado"
        nxt = scheduler.next_run_after(auto, datetime.now())
        nxt_text = nxt.strftime("%d/%m %H:%M") if nxt else "-"
        last = repo.last_sync.get("status") if repo.last_sync else "-"
        print(f"{repo.name:24} {repo.path}\n  auto-sync: {state}  {auto.time}  modo={auto.mode}  proximo={nxt_text}  ultimo={last}")
    return 0


def _cmd_add(args: argparse.Namespace) -> int:
    status = inspect_repo(args.path)
    if not status.is_repo:
        print(f"erro: {status.error or 'nao e um repositorio git'}", file=sys.stderr)
        return 1
    store = ConfigStore()
    entry = store.add_repo(status.path, args.name)
    print(f"adicionado: {entry.name} -> {entry.path}")
    return 0


def _cmd_remove(args: argparse.Namespace) -> int:
    store = ConfigStore()
    print("removido" if store.remove_repo(args.path) else "nao encontrado")
    return 0


def _cmd_clone(args: argparse.Namespace) -> int:
    result = clone_repo(args.url, root=args.root)
    print(f"{'ok' if result.ok else 'erro'}: {result.path} {result.message}")
    if result.ok:
        store = ConfigStore()
        store.add_repo(result.path)
    return 0 if result.ok else 1


def _cmd_status(args: argparse.Namespace) -> int:
    store = ConfigStore()
    entries = [store.get(args.path)] if args.path else store.repos
    for entry in entries:
        if entry is None:
            print(f"nao cadastrado: {args.path}", file=sys.stderr)
            return 1
        st = inspect_repo(entry.path, entry.remote)
        print(f"{entry.name}: {st.summary}  remote={st.slug or '-'}  ({st.path})")
        for change in st.dirty[:20]:
            print(f"    {change.label}")
    return 0


def _cmd_sync(args: argparse.Namespace) -> int:
    store = ConfigStore()
    entry = store.get(args.path)
    if entry is None:
        status = inspect_repo(args.path)
        if not status.is_repo:
            print(f"erro: {status.error}", file=sys.stderr)
            return 1
        entry = store.add_repo(status.path)
    result = run_sync(entry, now=datetime.now(), store=store)
    print(f"{result.status}: {result.detail}")
    for action in result.actions:
        print(f"  - {action}")
    return 0 if result.ok else 1


def _cmd_schedule(args: argparse.Namespace) -> int:
    store = ConfigStore()
    entry = store.get(args.path)
    if entry is None:
        print(f"repositorio nao cadastrado: {args.path}", file=sys.stderr)
        return 1
    auto = entry.auto_sync
    if args.time:
        try:
            auto.time = scheduler.format_time(scheduler.parse_time(args.time))
        except ValueError as exc:
            print(f"erro: {exc}", file=sys.stderr)
            return 1
    if args.days:
        try:
            auto.days = _parse_days(args.days)
        except ValueError as exc:
            print(f"erro: {exc}", file=sys.stderr)
            return 1
    if args.mode:
        auto.mode = args.mode
    if args.pull is not None:
        auto.pull_before_push = args.pull
    if args.skip_hooks is not None:
        auto.skip_hooks = args.skip_hooks
    if args.message:
        auto.commit_message = args.message
    if args.disable:
        auto.enabled = False
    elif args.enable:
        auto.enabled = True
    store.save()
    nxt = scheduler.next_run_after(auto, datetime.now())
    print(
        f"{entry.name}: auto-sync={'ligado' if auto.enabled else 'desligado'} "
        f"hora={auto.time} modo={auto.mode} proximo={nxt.strftime('%d/%m %H:%M') if nxt else '-'}"
    )
    return 0


def _cmd_daemon(args: argparse.Namespace) -> int:
    return daemon.daemon_loop(tick_seconds=args.tick, once=args.once)


def _cmd_autostart(args: argparse.Namespace) -> int:
    if args.action == "install":
        ok, msg = autostart.install_autostart()
    elif args.action == "uninstall":
        ok, msg = autostart.uninstall_autostart()
    else:
        print(autostart.autostart_status())
        return 0
    print(msg)
    return 0 if ok else 1


def _cmd_gui(_args: argparse.Namespace) -> int:
    from .ui.app import main as gui_main

    return gui_main()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="git-panel", description="Painel Git com push automatico agendado")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("gui", help="abre a janela do painel")
    p.set_defaults(func=_cmd_gui)

    p = sub.add_parser("list", help="lista repositorios cadastrados")
    p.set_defaults(func=_cmd_list)

    p = sub.add_parser("add", help="cadastra uma pasta que ja e repositorio git")
    p.add_argument("path")
    p.add_argument("--name")
    p.set_defaults(func=_cmd_add)

    p = sub.add_parser("remove", help="remove um repositorio do painel")
    p.add_argument("path")
    p.set_defaults(func=_cmd_remove)

    p = sub.add_parser("clone", help="clona uma URL na raiz do usuario e cadastra")
    p.add_argument("url")
    p.add_argument("--root")
    p.set_defaults(func=_cmd_clone)

    p = sub.add_parser("status", help="mostra branch, ahead/behind e alteracoes")
    p.add_argument("path", nargs="?")
    p.set_defaults(func=_cmd_status)

    p = sub.add_parser("sync", help="roda o sync agora (fetch, commit, rebase, push)")
    p.add_argument("path")
    p.set_defaults(func=_cmd_sync)

    p = sub.add_parser("schedule", help="configura o push automatico agendado")
    p.add_argument("path")
    p.add_argument("--time", help="HH:MM, ex.: 18:00")
    p.add_argument("--days", help="all | weekdays | seg,ter,qua,qui,sex,sab,dom")
    p.add_argument("--mode", choices=(MODE_COMMIT_PUSH, MODE_PUSH_ONLY))
    p.add_argument("--message", help="template da mensagem de commit ({date} {time})")
    p.add_argument("--pull", dest="pull", action="store_true", default=None, help="faz pull --rebase antes do push")
    p.add_argument("--no-pull", dest="pull", action="store_false", help="nao faz pull antes do push")
    p.add_argument("--skip-hooks", dest="skip_hooks", action="store_true", default=None)
    p.add_argument("--run-hooks", dest="skip_hooks", action="store_false")
    p.add_argument("--enable", action="store_true")
    p.add_argument("--disable", action="store_true")
    p.set_defaults(func=_cmd_schedule)

    p = sub.add_parser("daemon", help="roda o agendador headless")
    p.add_argument("--tick", type=float, default=20.0, help="intervalo de verificacao em segundos")
    p.add_argument("--once", action="store_true", help="verifica uma vez e sai")
    p.set_defaults(func=_cmd_daemon)

    p = sub.add_parser("autostart", help="inicia o daemon com o sistema (systemd --user / schtasks)")
    p.add_argument("action", choices=("install", "uninstall", "status"))
    p.set_defaults(func=_cmd_autostart)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        return _cmd_gui(args)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
