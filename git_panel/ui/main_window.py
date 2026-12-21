"""Janela principal do Git Panel: Repositorio, Branches, PRs, Historico e Conflitos."""

from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QSize, Qt, QThreadPool, QTime, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QSizePolicy,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QSystemTrayIcon,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from ..core import daemon, github, scheduler
from ..core.config import (
    THEME_DARK,
    THEME_LIGHT,
    MODE_COMMIT_PUSH,
    MODE_PUSH_ONLY,
    THEME_DARK,
    THEME_LIGHT,
    THEME_SYSTEM,
    ConfigStore,
    RepoEntry,
)
from ..core.git_runner import run_git
from ..core.repo import (
    abort_conflict_op,
    clone_repo,
    commit_detail,
    commit_diff,
    commit_history,
    conflict_sides,
    conflict_state,
    continue_conflict_op,
    create_branch,
    delete_branch,
    diff_for_file,
    has_conflict_markers,
    inspect_repo,
    list_branches,
    publish_branch,
    read_working_file,
    resolve_conflict,
    save_resolution,
    switch_branch,
    switch_to_remote_branch,
    suggest_commit_message,
)
from ..core.sync import SyncResult, manual_commit, read_log, run_sync
from .components import Badge, Card, DayChip, FloatingDock, InfoBar, NavDelegate, ToggleSwitch
from .diff_view import ConflictEdit, DiffView
from .effects import install_hover_sheen
from .icons import icon, make_app_icon, make_tray_icon, pixmap
from .notify import notify
from .theme import apply_theme, resolve_theme, tokens
from .workers import FunctionWorker

DAY_LABELS = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
TICK_MS = 20_000
TAB_REPO, TAB_BRANCHES, TAB_PRS, TAB_HISTORY, TAB_CONFLICTS = 0, 1, 2, 3, 4
MERGE_METHODS = (("Merge commit", "merge"), ("Squash", "squash"), ("Rebase", "rebase"))


def _format_pr_detail(pr: dict, detail: dict | None = None, files: list[dict] | None = None) -> str:
    author = (pr.get("user") or {}).get("login", "?")
    head = (pr.get("head") or {}).get("ref", "?")
    base = (pr.get("base") or {}).get("ref", "?")
    lines = [f"#{pr.get('number')}  {pr.get('title', '')}", f"autor: @{author}   {head} → {base}"]
    if detail:
        mergeable = detail.get("mergeable")
        state = detail.get("mergeable_state") or "?"
        merge_text = {True: "sim", False: "não (conflito)", None: "calculando…"}.get(mergeable, str(mergeable))
        lines.append(
            f"estado: {detail.get('state', '?')}   mergeable: {merge_text}   checks: {state}   "
            f"+{detail.get('additions', 0)} −{detail.get('deletions', 0)} em {detail.get('changed_files', 0)} arquivo(s)"
        )
    body = (pr.get("body") or "").strip()
    if body:
        lines.append("")
        lines.append(body[:800] + ("…" if len(body) > 800 else ""))
    if files:
        lines.append("")
        lines.append("Arquivos:")
        for f in files[:60]:
            lines.append(
                f"  {f.get('status', '?')}  {f.get('filename', '?')}  (+{f.get('additions', 0)} −{f.get('deletions', 0)})"
            )
        if len(files) > 60:
            lines.append(f"  … +{len(files) - 60} arquivo(s)")
    return "\n".join(lines)


class MainWindow(QMainWindow):
    def __init__(self, store: ConfigStore | None = None) -> None:
        super().__init__()
        self.store = store or ConfigStore()
        self.pool = QThreadPool.globalInstance()
        self.busy = False
        self._active_worker: FunctionWorker | None = None
        self.current_path: str | None = None
        self.gh_login: str | None = None
        self.tray: QSystemTrayIcon | None = None
        self._quitting = False
        self.pulls: list[dict] = []
        self.current_pr: dict | None = None
        self._pulls_loaded_for: str | None = None
        self._action_buttons: list[QPushButton] = []
        self._dirty_changes: list[Any] = []
        self._conflict_buttons: list[QPushButton] = []
        self.commits: list[dict] = []
        self.current_commit: dict | None = None
        self._history_loaded_for: str | None = None
        self._conflict_state: dict = {"rebase": False, "merge": False, "in_progress": False, "files": []}
        self.current_conflict_file: str | None = None
        self.theme_mode: str = self.store.theme
        self.resolved_theme: str = resolve_theme(self.theme_mode)
        self._themed_icons: list[tuple[QPushButton, str, str]] = []

        self.setWindowTitle("Git Panel")
        self.setWindowIcon(make_app_icon())
        self.resize(1160, 800)

        self._build_ui()
        self._apply_theme(self.theme_mode)
        app_instance = QApplication.instance()
        if app_instance is not None:
            install_hover_sheen(app_instance, lambda: self.resolved_theme)
        self._build_tray()
        self._refresh_repos()
        self._refresh_github()
        self._update_log()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick_schedules)
        self.timer.start(TICK_MS)

        app = QApplication.instance()
        hints = app.styleHints() if app is not None else None
        if hints is not None and hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(lambda *_: self._on_system_scheme_changed())

    # --- construcao da UI -------------------------------------------------

    def _set_icon(self, btn: QPushButton, name: str, tone: str = "text") -> None:
        self._themed_icons.append((btn, name, tone))
        btn.setIconSize(QSize(16, 16))

    def _refresh_icons(self) -> None:
        t = tokens(self.resolved_theme)
        color_for = {
            "text": t["text"],
            "muted": t["muted"],
            "accent": t["accent"],
            "accent_text": t["accent_text"],
            "danger": t["error"],
        }
        for btn, name, tone in self._themed_icons:
            btn.setIcon(icon(name, color_for.get(tone, t["text"]), 16))
        if self.gh_login is None and hasattr(self, "btn_account"):
            self.btn_account.setIcon(icon("user", t["text"], 16))
        self.logo_label.setPixmap(make_app_icon(self.resolved_theme).pixmap(28, 28))
        self.setWindowIcon(make_app_icon(self.resolved_theme))
        if self.tray is not None:
            self.tray.setIcon(make_tray_icon(self.resolved_theme))

    def _build_ui(self) -> None:
        central = QWidget(self)
        central.setObjectName("central")
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # CommandBar: so o icone do app no centro; conta, tema e acoes a direita
        bar = QWidget()
        bar.setObjectName("commandbar")
        bar.setFixedHeight(56)
        self.commandbar = bar
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(16, 0, 16, 0)
        bl.setSpacing(8)
        self.logo_label = QLabel(bar)
        self.logo_label.setFixedSize(28, 28)
        self.logo_label.setToolTip("Git-Panel")
        bl.addWidget(self.logo_label, 0, Qt.AlignmentFlag.AlignVCenter)
        wordmark = QLabel("Git-Panel", bar)
        wordmark.setObjectName("wordmark")
        bl.addWidget(wordmark, 0, Qt.AlignmentFlag.AlignVCenter)
        bl.addStretch(1)

        self.btn_account = QPushButton("Entrar", bar)
        self.btn_account.setToolTip("Entrar com o GitHub")
        self.btn_account.setProperty("ghost", True)
        self.btn_account.setProperty("compact", True)
        self.btn_account.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_account.setIcon(icon("user", tokens(self.resolved_theme)["text"], 16))
        self.btn_account.setIconSize(QSize(16, 16))
        self.btn_account.clicked.connect(self._on_account_clicked)
        bl.addWidget(self.btn_account)

        self.btn_theme_light = self._icon_button("sun", "Tema claro")
        self.btn_theme_dark = self._icon_button("moon", "Tema escuro")
        for btn in (self.btn_theme_light, self.btn_theme_dark):
            btn.setCheckable(True)
        self._theme_group = QButtonGroup(self)
        self._theme_group.setExclusive(True)
        self._theme_group.addButton(self.btn_theme_light)
        self._theme_group.addButton(self.btn_theme_dark)
        self.btn_theme_light.clicked.connect(lambda: self._set_theme_mode(THEME_LIGHT))
        self.btn_theme_dark.clicked.connect(lambda: self._set_theme_mode(THEME_DARK))
        bl.addWidget(self.btn_theme_light)
        bl.addWidget(self.btn_theme_dark)
        bl.addSpacing(4)

        self.btn_reconnect = self._icon_button("refresh", "Reconectar ao GitHub")
        self.btn_reconnect.clicked.connect(self._refresh_github)
        self.btn_exit = self._icon_button("close", "Sair")
        self.btn_exit.clicked.connect(self._quit)
        bl.addWidget(self.btn_reconnect)
        bl.addWidget(self.btn_exit)
        root.addWidget(bar)

        # corpo: NavigationView + conteudo
        body = QWidget()
        body_lay = QHBoxLayout(body)
        body_lay.setContentsMargins(16, 10, 16, 78)
        body_lay.setSpacing(14)

        nav = QWidget()
        nav.setFixedWidth(280)
        nav_lay = QVBoxLayout(nav)
        nav_lay.setContentsMargins(0, 0, 0, 0)
        nav_lay.setSpacing(8)
        nav_head = QHBoxLayout()
        nav_title = QLabel("Repositórios")
        nav_title.setProperty("role", "section")
        nav_head.addWidget(nav_title)
        self.repo_count_badge = Badge("0", "neutral")
        nav_head.addWidget(self.repo_count_badge)
        nav_head.addStretch(1)
        nav_lay.addLayout(nav_head)

        self.repo_list = QListWidget()
        self.repo_list.setProperty("flat", True)
        self.repo_list.setMouseTracking(True)
        self.repo_list.setMinimumWidth(268)
        self.repo_delegate = NavDelegate(self.repo_list)
        self.repo_list.setItemDelegate(self.repo_delegate)
        self.repo_list.currentItemChanged.connect(self._on_repo_selected)
        nav_lay.addWidget(self.repo_list, 1)
        self.btn_remove = QPushButton("Remover do painel")
        self.btn_remove.setProperty("ghost", True)
        self.btn_remove.setProperty("compact", True)
        self.btn_remove.setProperty("danger", True)
        self._set_icon(self.btn_remove, "trash", "danger")
        self.btn_remove.clicked.connect(self._remove_repo)
        nav_lay.addWidget(self.btn_remove)
        body_lay.addWidget(nav)

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(4, 0, 0, 0)
        cl.setSpacing(10)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self.name_label = QLabel("Nenhum repositório selecionado")
        self.name_label.setProperty("role", "title")
        self.name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.name_label.setMinimumWidth(160)
        title_row.addWidget(self.name_label, 1)
        title_row.addStretch(1)
        self.badge_branch = Badge("", "accent")
        self.badge_ahead = Badge("", "accent")
        self.badge_behind = Badge("", "warn")
        self.badge_dirty = Badge("", "error")
        self.badge_schedule = Badge("Agenda desligada", "neutral")
        for badge in (self.badge_branch, self.badge_ahead, self.badge_behind, self.badge_dirty, self.badge_schedule):
            title_row.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        cl.addLayout(title_row)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(14)
        self.path_label = QLabel("")
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.path_label.setProperty("muted", True)
        self.path_label.setProperty("role", "caption")
        meta_row.addWidget(self.path_label)
        sep = QLabel("·")
        sep.setProperty("muted", True)
        sep.setProperty("role", "caption")
        meta_row.addWidget(sep)
        self.remote_label = QLabel("")
        self.remote_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.remote_label.setProperty("muted", True)
        self.remote_label.setProperty("role", "caption")
        meta_row.addWidget(self.remote_label)
        meta_row.addStretch(1)
        cl.addLayout(meta_row)

        self.status_label = QLabel("")
        self.status_label.setProperty("mono", True)
        self.status_label.setProperty("muted", True)
        cl.addWidget(self.status_label)

        self.info_bar = InfoBar()
        cl.addWidget(self.info_bar)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_repo_tab())
        self.pages.addWidget(self._build_branches_tab())
        self.pages.addWidget(self._build_prs_tab())
        self.pages.addWidget(self._build_history_tab())
        self.pages.addWidget(self._build_conflicts_tab())
        cl.addWidget(self.pages, 1)
        body_lay.addWidget(content, 1)
        root.addWidget(body, 1)
        self.setCentralWidget(central)
        central.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        central.setFocus()

        # dock flutuante de opcoes: filho do central, centralizado no rodape, sobre o conteudo
        self.tabs = FloatingDock(central)
        for label, tip, icon_name in (
            ("Repositório", "Alterações locais, ações e push automático", "repo"),
            ("Branches", "Branches locais e remotas", "branch"),
            ("Pull Requests", "PRs abertos no GitHub", "pr"),
            ("Histórico", "Commits recentes e diff", "history"),
            ("Conflitos", "Resolver conflitos de rebase ou merge", "conflict"),
        ):
            self.tabs.add_item(label, icon_name, tip)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.tabs.setCurrentIndex(0)
        self.tabs.raise_()
        self.tabs.reposition()

        self._action_buttons = [
            self.btn_refresh,
            self.btn_pull,
            self.btn_push,
            self.btn_commit,
            self.btn_commit_push,
            self.btn_save,
            self.btn_run_now,
            self.btn_br_new,
            self.btn_br_switch,
            self.btn_br_publish,
            self.btn_br_delete,
            self.btn_br_refresh,
            self.btn_pr_refresh,
            self.btn_pr_merge,
            self.btn_hist_refresh,
        ]

    def _icon_button(self, icon_name: str, tooltip: str) -> QPushButton:
        btn = QPushButton()
        btn.setProperty("ghost", True)
        btn.setProperty("icononly", True)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFixedSize(32, 32)
        btn.setIconSize(QSize(16, 16))
        self._set_icon(btn, icon_name)
        return btn

    def _repolish(self, widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if hasattr(self, "tabs"):
            self.tabs.reposition()

    def _build_repo_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 8, 8)
        lay.setSpacing(12)

        # Acoes do painel: adicionar, clonar e atualizar todos os repositorios
        tools = QHBoxLayout()
        tools.setSpacing(8)
        self.btn_add = QPushButton("Adicionar pasta")
        self.btn_add.setProperty("accent", True)
        self._set_icon(self.btn_add, "folder-plus", "accent_text")
        self.btn_add.clicked.connect(self._add_folder)
        self.btn_clone = QPushButton("Clonar")
        self.btn_clone.setToolTip("Clonar um repositório do GitHub")
        self._set_icon(self.btn_clone, "clone")
        self.btn_clone.clicked.connect(self._clone_url)
        self.btn_refresh_all = QPushButton("Atualizar tudo")
        self._set_icon(self.btn_refresh_all, "refresh")
        self.btn_refresh_all.setToolTip("git fetch --prune em todos os repositórios do painel")
        self.btn_refresh_all.clicked.connect(self._refresh_all_repos)
        tools.addWidget(self.btn_add)
        tools.addWidget(self.btn_clone)
        tools.addWidget(self.btn_refresh_all)
        tools.addStretch(1)
        lay.addLayout(tools)

        # Card: estado principal e acoes do repositorio
        summary = Card("Principal")
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.btn_refresh = QPushButton("Atualizar (fetch)")
        self._set_icon(self.btn_refresh, "refresh")
        self.btn_refresh.clicked.connect(lambda: self._manual_action("fetch"))
        self.btn_pull = QPushButton("Pull")
        self._set_icon(self.btn_pull, "pull")
        self.btn_pull.clicked.connect(lambda: self._manual_action("pull"))
        self.btn_push = QPushButton("Push")
        self.btn_push.setProperty("accent", True)
        self._set_icon(self.btn_push, "push", "accent_text")
        self.btn_push.clicked.connect(lambda: self._manual_action("push"))
        self.btn_open = QPushButton("Abrir no GitHub")
        self._set_icon(self.btn_open, "external")
        self.btn_open.clicked.connect(self._open_on_github)
        actions.addWidget(self.btn_refresh)
        actions.addWidget(self.btn_pull)
        actions.addWidget(self.btn_push)
        actions.addWidget(self.btn_open)
        actions.addStretch(1)
        summary.body.addLayout(actions)
        commit_row = QHBoxLayout()
        commit_row.setSpacing(8)
        self.commit_edit = QLineEdit()
        self.commit_edit.setPlaceholderText("Mensagem do commit (vazio = sugestão automática)")
        self.commit_edit.setClearButtonEnabled(True)
        self.commit_edit.returnPressed.connect(lambda: self._manual_commit(False))
        self.btn_commit = QPushButton("Commit")
        self._set_icon(self.btn_commit, "check-circle")
        self.btn_commit.setToolTip("Commita todas as alterações locais (git add -A) sem enviar")
        self.btn_commit.clicked.connect(lambda: self._manual_commit(False))
        self.btn_commit_push = QPushButton("Commit + Push")
        self._set_icon(self.btn_commit_push, "push")
        self.btn_commit_push.setToolTip("Commita as alterações locais e envia para a remota")
        self.btn_commit_push.clicked.connect(lambda: self._manual_commit(True))
        commit_row.addWidget(self.commit_edit, 1)
        commit_row.addWidget(self.btn_commit)
        commit_row.addWidget(self.btn_commit_push)
        summary.body.addLayout(commit_row)
        lay.addWidget(summary)

        # Card: alteracoes locais (lista | diff lado a lado)
        changes_card = Card("Alterações locais")
        self.changes_badge = Badge("0", "neutral")
        changes_card.add_header_widget(self.changes_badge)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.changes_list = QListWidget()
        self.changes_list.setProperty("flat", True)
        self.changes_list.setMinimumHeight(150)
        self.changes_list.currentItemChanged.connect(self._on_change_selected)
        self.diff_view = DiffView()
        self.diff_view.setPlaceholderText("Selecione uma alteração para ver o diff.")
        split.addWidget(self.changes_list)
        split.addWidget(self.diff_view)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([240, 560])
        changes_card.body.addWidget(split, 1)
        lay.addWidget(changes_card, 1)

        # Card: push automatico agendado
        group = Card("Push automático agendado")

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        self.chk_enabled = ToggleSwitch("Ativar neste projeto")
        self.chk_enabled.toggled.connect(self._update_next_preview)
        row1.addWidget(self.chk_enabled)
        row1.addStretch(1)
        clock_icon = QLabel()
        clock_icon.setPixmap(pixmap("clock", tokens(self.resolved_theme)["muted"], 16))
        self._clock_icon = clock_icon
        row1.addWidget(clock_icon)
        self.time_edit = QTimeEdit()
        self.time_edit.setDisplayFormat("HH:mm")
        self.time_edit.setTime(QTime(18, 0))
        self.time_edit.timeChanged.connect(self._update_next_preview)
        row1.addWidget(self.time_edit)
        self.next_label = QLabel("Agenda desligada")
        self.next_label.setProperty("muted", True)
        self.next_label.setProperty("role", "caption")
        row1.addWidget(self.next_label)
        group.body.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(6)
        days_label = QLabel("Dias")
        days_label.setProperty("muted", True)
        days_label.setFixedWidth(44)
        row2.addWidget(days_label)
        self.day_checks: list[DayChip] = []
        for label in DAY_LABELS:
            chip = DayChip(label)
            chip.setChecked(True)
            chip.toggled.connect(self._update_next_preview)
            self.day_checks.append(chip)
            row2.addWidget(chip)
        row2.addStretch(1)
        group.body.addLayout(row2)

        row3 = QHBoxLayout()
        row3.setSpacing(6)
        mode_label = QLabel("Modo")
        mode_label.setProperty("muted", True)
        mode_label.setFixedWidth(44)
        row3.addWidget(mode_label)
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Commit + push (commita tudo que não for ignorado)", MODE_COMMIT_PUSH)
        self.mode_combo.addItem("Só push (commits já feitos; não commita nada)", MODE_PUSH_ONLY)
        self.mode_combo.currentIndexChanged.connect(self._update_next_preview)
        self.mode_combo.setMaximumWidth(430)
        row3.addWidget(self.mode_combo)
        self.chk_pull = ToggleSwitch("Pull --rebase antes do push")
        self.chk_pull.setChecked(True)
        row3.addWidget(self.chk_pull)
        row3.addStretch(1)
        group.body.addLayout(row3)

        row4 = QHBoxLayout()
        row4.setSpacing(8)
        self.btn_save = QPushButton("Salvar agenda")
        self.btn_save.setProperty("accent", True)
        self._set_icon(self.btn_save, "save", "accent_text")
        self.btn_save.clicked.connect(self._save_schedule)
        self.btn_run_now = QPushButton("Executar agora")
        self._set_icon(self.btn_run_now, "play")
        self.btn_run_now.clicked.connect(self._execute_now)
        row4.addWidget(self.btn_save)
        row4.addWidget(self.btn_run_now)
        self.last_label = QLabel("Nunca rodou")
        self.last_label.setProperty("muted", True)
        self.last_label.setProperty("role", "caption")
        self.last_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
        row4.addWidget(self.last_label, 1)
        group.body.addLayout(row4)
        lay.addWidget(group)

        # Card: historico de sync
        log_card = Card("Histórico de sync")
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setProperty("mono", True)
        self.log_view.setMinimumHeight(100)
        self.log_view.setMaximumHeight(140)
        log_card.body.addWidget(self.log_view)
        lay.addWidget(log_card)

        scroll.setWidget(inner)
        return scroll

    def _build_branches_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        card = Card("Branches locais e remotas")
        self.branches_status = QLabel("Selecione um repositório.")
        self.branches_status.setProperty("muted", True)
        self.branches_status.setWordWrap(True)
        card.body.addWidget(self.branches_status)
        self.branches_list = QListWidget()
        self.branches_list.setProperty("flat", True)
        self.branches_list.currentItemChanged.connect(lambda *_: self._update_branch_buttons())
        card.body.addWidget(self.branches_list, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_br_new = QPushButton("Nova branch")
        self.btn_br_new.setProperty("accent", True)
        self._set_icon(self.btn_br_new, "branch", "accent_text")
        self.btn_br_new.clicked.connect(self._prompt_new_branch)
        self.btn_br_switch = QPushButton("Trocar para selecionada")
        self._set_icon(self.btn_br_switch, "check")
        self.btn_br_switch.clicked.connect(self._prompt_switch_branch)
        self.btn_br_publish = QPushButton("Publicar (push -u)")
        self._set_icon(self.btn_br_publish, "push")
        self.btn_br_publish.clicked.connect(self._prompt_publish_branch)
        self.btn_br_delete = QPushButton("Apagar")
        self.btn_br_delete.setProperty("danger", True)
        self._set_icon(self.btn_br_delete, "trash", "danger")
        self.btn_br_delete.clicked.connect(self._prompt_delete_branch)
        self.btn_br_refresh = QPushButton("Atualizar")
        self._set_icon(self.btn_br_refresh, "refresh")
        self.btn_br_refresh.clicked.connect(lambda: self._load_branches(self.current_path) if self.current_path else None)
        for btn in (self.btn_br_new, self.btn_br_switch, self.btn_br_publish, self.btn_br_delete, self.btn_br_refresh):
            row.addWidget(btn)
        row.addStretch(1)
        card.body.addLayout(row)
        lay.addWidget(card, 1)
        return page

    def _build_prs_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        top = Card("Pull requests abertos")
        self.btn_pr_refresh = QPushButton("Atualizar PRs")
        self.btn_pr_refresh.setProperty("compact", True)
        self._set_icon(self.btn_pr_refresh, "refresh")
        self.btn_pr_refresh.clicked.connect(self._refresh_pulls)
        top.add_header_action(self.btn_pr_refresh)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("Método do merge:"))
        self.merge_combo = QComboBox()
        for label, value in MERGE_METHODS:
            self.merge_combo.addItem(label, value)
        row.addWidget(self.merge_combo)
        row.addStretch(1)
        self.btn_pr_merge = QPushButton("Aceitar merge")
        self.btn_pr_merge.setProperty("accent", True)
        self._set_icon(self.btn_pr_merge, "merge", "accent_text")
        self.btn_pr_merge.clicked.connect(self._prompt_merge_pull)
        self.btn_pr_open = QPushButton("Abrir no GitHub")
        self._set_icon(self.btn_pr_open, "external")
        self.btn_pr_open.clicked.connect(self._open_pr_on_github)
        row.addWidget(self.btn_pr_merge)
        row.addWidget(self.btn_pr_open)
        top.body.addLayout(row)
        self.pulls_list = QListWidget()
        self.pulls_list.setProperty("flat", True)
        self.pulls_list.setMinimumHeight(130)
        self.pulls_list.currentItemChanged.connect(self._on_pr_selected)
        top.body.addWidget(self.pulls_list, 1)
        lay.addWidget(top, 3)

        bottom = QHBoxLayout()
        bottom.setSpacing(10)
        details = Card("Detalhes do PR")
        self.pr_detail = QPlainTextEdit()
        self.pr_detail.setReadOnly(True)
        self.pr_detail.setPlaceholderText("Selecione um pull request para ver detalhes, arquivos e checks.")
        details.body.addWidget(self.pr_detail, 1)
        bottom.addWidget(details, 2)
        contrib = Card("Quem contribuiu")
        self.contributors_list = QListWidget()
        self.contributors_list.setProperty("flat", True)
        self.contributors_list.setWordWrap(True)
        self.contributors_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        contrib.body.addWidget(self.contributors_list, 1)
        bottom.addWidget(contrib, 1)
        lay.addLayout(bottom, 2)
        return page

    def _build_history_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        card = Card("Histórico de commits")
        self.btn_hist_refresh = QPushButton("Atualizar histórico")
        self.btn_hist_refresh.setProperty("compact", True)
        self._set_icon(self.btn_hist_refresh, "refresh")
        self.btn_hist_refresh.clicked.connect(lambda: self._load_history(self.current_path) if self.current_path else None)
        card.add_header_action(self.btn_hist_refresh)

        self.commits_list = QListWidget()
        self.commits_list.setProperty("flat", True)
        self.commits_list.setMaximumHeight(190)
        self.commits_list.currentItemChanged.connect(self._on_commit_selected)
        card.body.addWidget(self.commits_list)

        self.commit_meta = QLabel("Selecione um commit para ver detalhes e diff.")
        self.commit_meta.setProperty("muted", True)
        self.commit_meta.setWordWrap(True)
        self.commit_meta.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        card.body.addWidget(self.commit_meta)

        self.commit_diff_view = DiffView()
        self.commit_diff_view.setPlaceholderText("O diff do commit selecionado aparece aqui.")
        card.body.addWidget(self.commit_diff_view, 1)
        lay.addWidget(card, 1)
        return page

    def _build_conflicts_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        card = Card("Conflitos de rebase ou merge")
        self.btn_conf_reload = QPushButton("Recarregar")
        self.btn_conf_reload.setProperty("compact", True)
        self._set_icon(self.btn_conf_reload, "refresh")
        self.btn_conf_reload.clicked.connect(lambda: self._load_conflicts(self.current_path) if self.current_path else None)
        card.add_header_action(self.btn_conf_reload)

        self.conflict_status = QLabel("Nenhum rebase ou merge em andamento.")
        self.conflict_status.setWordWrap(True)
        card.body.addWidget(self.conflict_status)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.conflicts_list = QListWidget()
        self.conflicts_list.setProperty("flat", True)
        self.conflicts_list.setMaximumWidth(260)
        self.conflicts_list.currentItemChanged.connect(self._on_conflict_selected)
        split.addWidget(self.conflicts_list)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(6)
        self.conflict_info = QLabel("")
        self.conflict_info.setProperty("muted", True)
        rl.addWidget(self.conflict_info)
        self.conflict_edit = ConflictEdit()
        self.conflict_edit.setPlaceholderText("O conteúdo do arquivo em conflito aparece aqui (editável).")
        rl.addWidget(self.conflict_edit, 1)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([220, 560])
        card.body.addWidget(split, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_conf_ours = QPushButton("Usar ours")
        self.btn_conf_ours.setToolTip("Usar ours (HEAD)")
        self._set_icon(self.btn_conf_ours, "check")
        self.btn_conf_ours.clicked.connect(lambda: self.resolve_selected_conflict("ours"))
        self.btn_conf_theirs = QPushButton("Usar theirs")
        self.btn_conf_theirs.setToolTip("Usar theirs (aplicado)")
        self._set_icon(self.btn_conf_theirs, "check")
        self.btn_conf_theirs.clicked.connect(lambda: self.resolve_selected_conflict("theirs"))
        self.btn_conf_save = QPushButton("Salvar resolução")
        self.btn_conf_save.setToolTip("Salvar o arquivo editado e marcar como resolvido")
        self._set_icon(self.btn_conf_save, "save")
        self.btn_conf_save.clicked.connect(self.save_conflict_resolution)
        self.btn_conf_continue = QPushButton("Continuar")
        self.btn_conf_continue.setToolTip("Continuar o rebase ou merge em andamento")
        self.btn_conf_continue.setProperty("accent", True)
        self._set_icon(self.btn_conf_continue, "check-circle", "accent_text")
        self.btn_conf_continue.clicked.connect(self._prompt_continue_conflict)
        self.btn_conf_abort = QPushButton("Abortar")
        self.btn_conf_abort.setToolTip("Abortar o rebase ou merge")
        self.btn_conf_abort.setProperty("danger", True)
        self._set_icon(self.btn_conf_abort, "abort", "danger")
        self.btn_conf_abort.clicked.connect(self._prompt_abort_conflict)
        for btn in (self.btn_conf_ours, self.btn_conf_theirs, self.btn_conf_save):
            row.addWidget(btn)
        row.addStretch(1)
        for btn in (self.btn_conf_continue, self.btn_conf_abort):
            row.addWidget(btn)
        card.body.addLayout(row)
        self._conflict_buttons = [
            self.btn_conf_ours,
            self.btn_conf_theirs,
            self.btn_conf_save,
            self.btn_conf_continue,
            self.btn_conf_abort,
            self.btn_conf_reload,
        ]
        lay.addWidget(card, 1)
        return page

    def _build_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(make_tray_icon(self.resolved_theme), self)
        menu = QMenu(self)
        act_open = QAction("Open", self)
        act_open.triggered.connect(self._show_from_tray)
        act_clone = QAction("Clone", self)
        act_clone.triggered.connect(self._tray_clone)
        act_quit = QAction("Quit", self)
        act_quit.triggered.connect(self._quit)
        menu.addAction(act_open)
        menu.addAction(act_clone)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.setToolTip("Git-Panel")
        self.tray.show()

    def _tray_clone(self) -> None:
        self._show_from_tray()
        # espera a janela aparecer/ativar antes de abrir o pedido da URL do GitHub
        QTimer.singleShot(180, self._clone_url)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        """Alt+F4 / fechar janela some para a bandeja; o app segue em segundo plano."""
        if self._quitting or self.tray is None:
            event.accept()
            return
        event.ignore()
        self.hide()

    def _show_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._show_from_tray()

    def _quit(self) -> None:
        """Sai de verdade: esconde janela/bandeja e encerra o processo na hora.

        Nao depende de QApplication.quit()/teardown do Qt, que ficava preso
        esperando workers do QThreadPool (fetch/GitHub) e deixava o processo vivo.
        """
        self._quitting = True
        self.timer.stop()
        if self.tray is not None:
            self.tray.hide()
        self.hide()
        try:
            self.store.save()
        except Exception:  # noqa: BLE001 - na saida nao pode travar
            pass
        try:
            from PySide6.QtNetwork import QLocalServer

            from .app import SERVER_NAME

            QLocalServer.removeServer(SERVER_NAME)
        except Exception:  # noqa: BLE001 - saida nao pode travar por causa do socket
            pass
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(0)

    # --- lista de repos ---------------------------------------------------

    def _refresh_repos(self, select_path: str | None = None) -> None:
        keep = select_path or self.current_path
        self.repo_list.blockSignals(True)
        self.repo_list.clear()
        selected_row = -1
        for row, entry in enumerate(self.store.repos):
            status = inspect_repo(entry.path, entry.remote)
            item = QListWidgetItem(f"{entry.name}\n{status.summary}")
            item.setData(
                Qt.ItemDataRole.UserRole,
                {
                    "name": entry.name,
                    "path": entry.path,
                    "branch": status.branch or "HEAD",
                    "ahead": status.ahead,
                    "behind": status.behind,
                    "dirty": len(status.dirty),
                    "schedule": entry.auto_sync.time if entry.auto_sync.enabled else None,
                    "error": status.error,
                },
            )
            item.setToolTip(entry.path)
            item.setSizeHint(QSize(0, NavDelegate.HEIGHT))
            self.repo_list.addItem(item)
            if keep and entry.path == keep:
                selected_row = row
        self.repo_list.blockSignals(False)
        self.repo_count_badge.set_badge(str(len(self.store.repos)), "neutral")
        if self.repo_list.count():
            self.repo_list.setCurrentRow(selected_row if selected_row >= 0 else 0)
            self._on_repo_selected(self.repo_list.currentItem())
        else:
            self.current_path = None
            self._clear_details()

    def _on_repo_selected(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None = None) -> None:
        if current is None:
            self.current_path = None
            self._clear_details()
            return
        data = current.data(Qt.ItemDataRole.UserRole)
        path = data.get("path") if isinstance(data, dict) else data
        if not path:
            return
        changed = path != self.current_path
        self.current_path = path
        self._load_repo(path)
        if changed:
            self._clear_pr_tab()
            self._clear_history_tab()
            self._clear_conflict_tab()
        self._load_branches(path)
        self._on_tab_changed(self.tabs.currentIndex())

    def _clear_details(self) -> None:
        self.name_label.setText("Nenhum repositório selecionado")
        self._dirty_changes = []
        self.commit_edit.clear()
        self.commit_edit.setPlaceholderText("Mensagem do commit (vazio = sugestão automática)")
        self.path_label.setText("")
        self.remote_label.setText("")
        self.status_label.setText("")
        self.changes_list.clear()
        self.diff_view.clear()
        self.next_label.setText("Agenda desligada")
        self.last_label.setText("Nunca rodou")
        self.branches_list.clear()
        self.branches_status.setText("Selecione um repositório.")
        self.badge_branch.set_badge("—", "neutral")
        for badge in (self.badge_ahead, self.badge_behind, self.badge_dirty):
            badge.hide()
        self.badge_schedule.set_badge("Agenda desligada", "neutral")
        self.changes_badge.set_badge("0", "neutral")
        self.tabs.set_badge(TAB_REPO, "")
        self.info_bar.clear()
        self._clear_pr_tab()
        self._clear_history_tab()
        self._clear_conflict_tab()
        for btn in self._action_buttons + [self.btn_open, self.btn_pr_open] + self._conflict_buttons:
            btn.setEnabled(False)

    def _load_repo(self, path: str) -> None:
        entry = self.store.get(path)
        if entry is None:
            return
        status = inspect_repo(entry.path, entry.remote)
        self.name_label.setText(entry.name)
        self.path_label.setText(entry.path)
        if status.slug:
            self.remote_label.setText(f"GitHub: github.com/{status.slug}")
            self.btn_open.setEnabled(True)
        else:
            self.remote_label.setText(f"Remota: {status.remote_url or 'nenhuma origin configurada'}")
            self.btn_open.setEnabled(False)
        self.status_label.setText(
            f"branch {status.branch or 'HEAD destacado'} → {status.upstream or 'sem upstream'}"
        )
        self.badge_branch.set_badge(f"branch {status.branch or 'HEAD'}", "accent")
        for badge, count, kind, fmt in (
            (self.badge_ahead, status.ahead, "accent", "↑{} não enviados"),
            (self.badge_behind, status.behind, "warn", "↓{} não baixados"),
            (self.badge_dirty, len(status.dirty), "error", "●{} alterações"),
        ):
            if count:
                badge.set_badge(fmt.format(count), kind)
                badge.show()
            else:
                badge.hide()
        self.changes_badge.set_badge(str(len(status.dirty)), "accent" if status.dirty else "neutral")
        self.tabs.set_badge(TAB_REPO, str(len(status.dirty)) if status.dirty else "")
        self._dirty_changes = list(status.dirty)
        suggestion = suggest_commit_message(status.dirty)
        if suggestion:
            self.commit_edit.setPlaceholderText(f"Sugestão: {suggestion}")
        else:
            self.commit_edit.setPlaceholderText("Mensagem do commit (vazio = sugestão automática)")
        self.changes_list.blockSignals(True)
        self.changes_list.clear()
        if status.dirty:
            for change in status.dirty:
                item = QListWidgetItem(change.label)
                item.setData(Qt.ItemDataRole.UserRole, change.path)
                self.changes_list.addItem(item)
        else:
            self.changes_list.addItem("(nenhuma alteração local)")
        self.changes_list.blockSignals(False)
        self.diff_view.clear()

        auto = entry.auto_sync
        self.chk_enabled.setChecked(auto.enabled)
        hh, mm = (int(x) for x in auto.time.split(":"))
        self.time_edit.setTime(QTime(hh, mm))
        for idx, chk in enumerate(self.day_checks):
            chk.setChecked(idx in auto.days)
        self.mode_combo.setCurrentIndex(0 if auto.mode == MODE_COMMIT_PUSH else 1)
        self.chk_pull.setChecked(auto.pull_before_push)
        self._update_next_preview()
        if entry.last_sync:
            last = entry.last_sync
            when = str(last.get("at", ""))[:16].replace("T", " ")
            self.last_label.setText(f"Último: {when}  {last.get('status', '')} — {last.get('detail', '')}")
        else:
            self.last_label.setText("Nunca rodou")

        for btn in (self.btn_refresh, self.btn_pull, self.btn_push, self.btn_save, self.btn_run_now):
            btn.setEnabled(True)
        self._history_loaded_for = None
        self._load_conflicts(entry.path)
        self._update_branch_buttons()

    def _update_next_preview(self, *_args: Any) -> None:
        auto = self._auto_from_widgets()
        if not auto.enabled:
            self.next_label.setText("Agenda desligada")
            self.badge_schedule.set_badge("Desligada", "neutral")
            return
        if not any(chk.isChecked() for chk in self.day_checks):
            self.next_label.setText("Escolha pelo menos um dia")
            self.badge_schedule.set_badge("Sem dias", "warn")
            return
        nxt = scheduler.next_run_after(auto, datetime.now())
        if nxt is None:
            self.next_label.setText("Sem próximo horário")
            self.badge_schedule.set_badge("Sem horário", "warn")
        else:
            self.next_label.setText(f"Próximo: {nxt.strftime('%d/%m %H:%M')}")
            self.badge_schedule.set_badge(f"Ligada · {auto.time}", "success")

    def _auto_from_widgets(self):
        from ..core.config import AutoSync

        days = tuple(i for i, chk in enumerate(self.day_checks) if chk.isChecked())
        return AutoSync(
            enabled=self.chk_enabled.isChecked(),
            time=self.time_edit.time().toString("HH:mm"),
            days=days or (0, 1, 2, 3, 4, 5, 6),
            mode=self.mode_combo.currentData() or MODE_COMMIT_PUSH,
            pull_before_push=self.chk_pull.isChecked(),
        )

    # --- diff do arquivo selecionado -------------------------------------

    def _on_change_selected(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None = None) -> None:
        if current is None or not self.current_path:
            self.diff_view.clear()
            return
        file_path = current.data(Qt.ItemDataRole.UserRole)
        if not file_path:
            self.diff_view.clear()
            return
        self.diff_view.set_diff(diff_for_file(self.current_path, file_path))

    # --- acoes gerais -----------------------------------------------------

    def _add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Escolha a pasta do repositório git", str(self._default_browse_dir()))
        if not folder:
            return
        status = inspect_repo(folder)
        if not status.is_repo:
            QMessageBox.warning(self, "Git Panel", f"A pasta não é um repositório git:\n{status.error}")
            return
        entry = self.store.add_repo(status.path)
        self._refresh_repos(select_path=entry.path)

    def _default_browse_dir(self):
        from ..core import paths

        return paths.clone_root()

    def _clone_url(self) -> None:
        url, ok = QInputDialog.getText(
            self,
            "Clonar do GitHub",
            "URL do repositório (https://github.com/usuario/repo.git):",
        )
        if not ok or not url.strip():
            return
        url = url.strip()

        def job():
            result = clone_repo(url)
            if result.ok:
                worker_store = ConfigStore(self.store.file)
                worker_store.add_repo(result.path)
            return result

        self._run_worker(job, self._on_cloned)

    def _on_cloned(self, result: Any) -> None:
        if not result.ok:
            self._append_log(f"clone falhou: {result.message}")
            self._info("error", "Clone falhou", result.message)
            return
        self._append_log(f"clone: {result.path}")
        self._info("success", "Repositório clonado", result.path)
        self._refresh_repos(select_path=result.path)

    def _remove_repo(self) -> None:
        if not self.current_path:
            return
        name = Path(self.current_path).name
        answer = QMessageBox.question(
            self,
            "Remover do painel",
            f"Remover '{name}' da lista?\nO repositório na pasta não é apagado.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.store.remove_repo(self.current_path)
        self.current_path = None
        self._refresh_repos()

    def _save_schedule(self) -> None:
        if not self.current_path:
            return
        entry = self.store.get(self.current_path)
        if entry is None:
            return
        auto = self._auto_from_widgets()
        if auto.enabled and not any(chk.isChecked() for chk in self.day_checks):
            QMessageBox.warning(self, "Git Panel", "Escolha pelo menos um dia da semana.")
            return
        auto.last_slot = entry.auto_sync.last_slot  # preserva o slot ja executado
        auto.commit_message = entry.auto_sync.commit_message
        auto.skip_hooks = entry.auto_sync.skip_hooks
        entry.auto_sync = auto
        self.store.save()
        self._update_next_preview()
        self._append_log(
            f"agenda salva: {entry.name} — {'ligada' if auto.enabled else 'desligada'} "
            f"{auto.time} modo={auto.mode} dias={auto.days}"
        )
        self._refresh_repos(select_path=entry.path)

    def _manual_commit(self, push: bool) -> None:
        if not self.current_path:
            return
        entry = self.store.get(self.current_path)
        if entry is None:
            return
        snapshot = RepoEntry.from_dict(entry.to_dict())
        message = self.commit_edit.text().strip()
        skip_hooks = bool(entry.auto_sync.skip_hooks)

        def job():
            result = manual_commit(snapshot, message, skip_hooks=skip_hooks)
            pushed = None
            if push and result.ok:
                pushed = run_git(snapshot.path, "push", timeout=300)
            elif push and result.status == "no_changes":
                # nada novo para commitar, mas pode haver commits locais para enviar
                pushed = run_git(snapshot.path, "push", timeout=300)
            return result, pushed

        self._run_worker(job, self._on_commit_done)

    def _on_commit_done(self, payload: Any) -> None:
        result, pushed = payload
        push_ok = pushed is not None and pushed.ok
        push_err = ""
        if pushed is not None and not pushed.ok:
            push_err = pushed.err or pushed.out or "erro desconhecido"
        if result.ok:
            self.commit_edit.clear()
            self._append_log(f"commit {result.commit}: {result.detail}")
            if pushed is None:
                self._info("success", "Commit criado", f"{result.commit} {result.detail}")
            elif push_ok:
                self._append_log(f"push: {pushed.out or 'ok'}")
                self._info("success", "Commit + Push", f"{result.commit} {result.detail} — enviado")
            else:
                self._append_log(f"push falhou: {push_err}")
                self._info("warn", f"Commit {result.commit} feito, push falhou", push_err)
            self._refresh_history_current()
        elif result.status == "no_changes":
            if pushed is None:
                self._info("info", "Nada para commitar", "Não há alterações locais")
            elif push_ok:
                self._append_log("push (sem commit novo): ok")
                self._info("success", "Push concluído", "Nada novo para commitar; commits locais enviados")
            else:
                self._append_log(f"push falhou: {push_err}")
                self._info("error", "Push falhou", push_err)
        else:
            self._append_log(f"commit falhou: {result.detail}")
            self._info("error", "Commit falhou", result.detail)
        self._refresh_repos(select_path=self.current_path)
        self._update_log()

    def _refresh_history_current(self) -> None:
        self._history_loaded_for = None
        if self.tabs.currentIndex() == TAB_HISTORY and self.current_path:
            self._load_history(self.current_path)

    def _manual_action(self, kind: str) -> None:
        if not self.current_path:
            return
        entry = self.store.get(self.current_path)
        if entry is None:
            return
        path = entry.path

        def job():
            if kind == "fetch":
                return kind, run_git(path, "fetch", "--prune", timeout=180)
            if kind == "pull":
                return kind, run_git(path, "pull", "--rebase", "--autostash", timeout=300)
            status = inspect_repo(path, entry.remote)
            if status.dirty and status.ahead == 0:
                return "push_blocked", status
            return kind, run_git(path, "push", timeout=300)

        self._run_worker(job, self._on_manual_done)

    def _on_manual_done(self, payload: Any) -> None:
        kind, result = payload
        if kind == "push_blocked":
            self._info(
                "warn",
                "Alterações sem commit",
                f"{len(result.dirty)} alteração(ões) local(is): escreva uma mensagem e use Commit ou Commit + Push.",
            )
            return
        if result.ok:
            text = result.out or "ok"
            self._append_log(f"{kind}: {text}")
            self._info("success", f"{kind} concluído", text.splitlines()[0] if text else "ok")
        else:
            error = result.err or result.out or "erro desconhecido"
            self._append_log(f"{kind} falhou: {error}")
            self._info("error", f"{kind} falhou", error)
        self._refresh_repos(select_path=self.current_path)

    def _execute_now(self) -> None:
        if not self.current_path:
            return
        entry = self.store.get(self.current_path)
        if entry is None:
            return
        snapshot = RepoEntry.from_dict(entry.to_dict())
        config_file = self.store.file

        def job():
            worker_store = ConfigStore(config_file)
            return run_sync(snapshot, now=datetime.now(), store=worker_store)

        self._run_worker(job, self._on_sync_done)

    def _on_sync_done(self, result: Any) -> None:
        if isinstance(result, SyncResult):
            self._append_log(result.label)
            if result.status not in ("no_changes", "skipped"):
                level = "success" if result.ok else ("error" if result.status == "error" else "warn")
                self._info(level, "Sync", result.label)
                notify(self, "Git Panel", result.label, "info" if result.ok else "warn", 6000)
        self.store.load()
        self._refresh_repos(select_path=self.current_path)
        self._update_log()

    def _open_on_github(self) -> None:
        if not self.current_path:
            return
        entry = self.store.get(self.current_path)
        if entry is None:
            return
        status = inspect_repo(entry.path, entry.remote)
        if status.slug:
            QDesktopServices.openUrl(QUrl(f"https://github.com/{status.slug}"))

    # --- branches ---------------------------------------------------------

    def _load_branches(self, path: str | None) -> None:
        if not path:
            return
        current_name = None
        item = self.branches_list.currentItem()
        if item is not None:
            data = item.data(Qt.ItemDataRole.UserRole) or {}
            current_name = data.get("name")
        branches = list_branches(path)
        self.branches_list.blockSignals(True)
        self.branches_list.clear()
        selected_row = -1
        for row, br in enumerate(branches):
            marker = "●" if br["current"] else " "
            tag = "  [remoto]" if br["remote"] else ""
            upstream = f"  → {br['upstream']}" if br.get("upstream") else ""
            subject = (br.get("subject") or "")[:70]
            item = QListWidgetItem(f"{marker} {br['name']}{tag}{upstream}\n     {br['sha']}  {subject}")
            item.setData(Qt.ItemDataRole.UserRole, br)
            self.branches_list.addItem(item)
            if current_name and br["name"] == current_name:
                selected_row = row
        self.branches_list.blockSignals(False)
        if selected_row >= 0:
            self.branches_list.setCurrentRow(selected_row)
        elif self.branches_list.count():
            self.branches_list.setCurrentRow(0)
        self.branches_status.setText(f"{len(branches)} branch(es) — selecione e use os botões.")
        self._update_branch_buttons()

    def _selected_branch(self) -> dict | None:
        item = self.branches_list.currentItem()
        if item is None:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        return data if isinstance(data, dict) else None

    def _update_branch_buttons(self) -> None:
        has_repo = bool(self.current_path)
        br = self._selected_branch()
        self.btn_br_new.setEnabled(has_repo and not self.busy)
        self.btn_br_refresh.setEnabled(has_repo and not self.busy)
        self.btn_br_switch.setEnabled(has_repo and br is not None and not br.get("current") and not self.busy)
        self.btn_br_publish.setEnabled(has_repo and br is not None and not br.get("remote") and not self.busy)
        self.btn_br_delete.setEnabled(
            has_repo and br is not None and not br.get("remote") and not br.get("current") and not self.busy
        )

    def _prompt_new_branch(self) -> None:
        if not self.current_path:
            return
        name, ok = QInputDialog.getText(self, "Nova branch", "Nome da branch (criada a partir da atual):")
        if ok and name.strip():
            self.create_branch(name.strip())

    def create_branch(self, name: str) -> None:
        path = self.current_path
        if not path:
            return
        self._run_worker(lambda: create_branch(path, name), lambda res: self._on_branch_op("nova branch", res))

    def _prompt_switch_branch(self) -> None:
        br = self._selected_branch()
        if not br:
            return
        self.switch_branch(br)

    def switch_branch(self, br: dict) -> None:
        path = self.current_path
        if not path:
            return
        name = br.get("name", "")
        if br.get("remote"):
            self._run_worker(lambda: switch_to_remote_branch(path, name), lambda res: self._on_branch_op("trocar branch", res))
        else:
            self._run_worker(lambda: switch_branch(path, name), lambda res: self._on_branch_op("trocar branch", res))

    def _prompt_publish_branch(self) -> None:
        br = self._selected_branch()
        if not br or br.get("remote"):
            return
        self.publish_branch(br.get("name", ""))

    def publish_branch(self, name: str) -> None:
        path = self.current_path
        if not path:
            return
        self._run_worker(lambda: publish_branch(path, name), lambda res: self._on_branch_op("publicar branch", res))

    def _prompt_delete_branch(self) -> None:
        br = self._selected_branch()
        if not br or br.get("remote") or br.get("current"):
            return
        name = br.get("name", "")
        answer = QMessageBox.question(
            self,
            "Apagar branch",
            f"Apagar a branch local '{name}'?\nSe tiver commits não mesclados o git recusa.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.delete_branch(name)

    def delete_branch(self, name: str, force: bool = False) -> None:
        path = self.current_path
        if not path:
            return
        self._run_worker(lambda: delete_branch(path, name, force=force), lambda res: self._on_branch_op("apagar branch", res))

    def _on_branch_op(self, label: str, result: Any) -> None:
        self._refresh_repos(select_path=self.current_path)
        self._load_branches(self.current_path)
        if result.ok:
            self.branches_status.setText(f"{label}: ok")
            self._append_log(f"{label}: {result.out or 'ok'}")
        else:
            error = result.err or result.out or "erro desconhecido"
            self.branches_status.setText(f"{label} falhou: {error}")
            self._append_log(f"{label} falhou: {error}")
            self._info("error", f"{label} falhou", error)

    # --- pull requests ----------------------------------------------------

    def _clear_pr_tab(self) -> None:
        self.pulls = []
        self.current_pr = None
        self._pulls_loaded_for = None
        self.pulls_list.clear()
        self.pr_detail.clear()
        self.contributors_list.clear()
        self.btn_pr_open.setEnabled(False)
        self.tabs.set_badge(TAB_PRS, "")

    def _on_tab_changed(self, index: int) -> None:
        if 0 <= index < self.pages.count():
            self.pages.setCurrentIndex(index)
        if not self.current_path:
            return
        if index == TAB_BRANCHES:
            self._load_branches(self.current_path)
        elif index == TAB_PRS and self._pulls_loaded_for != self.current_path:
            self._refresh_pulls()
        elif index == TAB_HISTORY and self._history_loaded_for != self.current_path:
            self._load_history(self.current_path)
        elif index == TAB_CONFLICTS:
            self._load_conflicts(self.current_path)

    def _refresh_pulls(self) -> None:
        if not self.current_path:
            return
        entry = self.store.get(self.current_path)
        if entry is None:
            return
        status = inspect_repo(entry.path, entry.remote)
        if not status.slug:
            self.tabs.set_badge(TAB_PRS, "")
            self.pulls_list.clear()
            self.contributors_list.clear()
            self.pr_detail.setPlainText("Este repositório não tem remota do GitHub (origin).")
            return
        slug = status.slug
        loaded_for = self.current_path

        def job():
            token = github.resolve_token()
            if not token:
                return {"error": "Conecte o GitHub (botão no topo) para ver os pull requests.", "slug": slug}
            try:
                pulls = github.list_pulls(slug, token)
            except github.GitHubError as exc:
                return {"error": str(exc), "slug": slug}
            try:
                contribs = github.contributors(slug, token)
            except github.GitHubError:
                contribs = []
            return {"pulls": pulls, "contributors": contribs, "slug": slug, "for": loaded_for}

        self._run_worker(job, self._on_pulls_loaded)

    def _on_pulls_loaded(self, payload: Any) -> None:
        if payload.get("for") not in (None, self.current_path):
            return
        if payload.get("error"):
            self.pulls = []
            self.tabs.set_badge(TAB_PRS, "")
            self.pulls_list.clear()
            self.contributors_list.clear()
            self.pr_detail.setPlainText(payload["error"])
            self.btn_pr_open.setEnabled(False)
            return
        self._pulls_loaded_for = payload.get("for")
        self.pulls = payload.get("pulls", [])
        self.tabs.set_badge(TAB_PRS, str(len(self.pulls)) if self.pulls else "")
        self.pulls_list.blockSignals(True)
        self.pulls_list.clear()
        for pr in self.pulls:
            author = (pr.get("user") or {}).get("login", "?")
            head = (pr.get("head") or {}).get("ref", "?")
            base = (pr.get("base") or {}).get("ref", "?")
            item = QListWidgetItem(f"#{pr.get('number')}  {pr.get('title', '')}\n@{author}  ·  {head} → {base}")
            item.setData(Qt.ItemDataRole.UserRole, pr)
            self.pulls_list.addItem(item)
        self.pulls_list.blockSignals(False)
        self.contributors_list.clear()
        for contrib in payload.get("contributors", []):
            self.contributors_list.addItem(
                f"@{contrib.get('login', '?')} — {contrib.get('contributions', 0)} contribuições"
            )
        if self.pulls:
            self.pr_detail.setPlainText(f"{len(self.pulls)} pull request(s) aberto(s). Selecione um para ver detalhes.")
            self.pulls_list.setCurrentRow(0)
        else:
            self.current_pr = None
            self.pr_detail.setPlainText("Nenhum pull request aberto.")
            self.btn_pr_open.setEnabled(False)

    def _on_pr_selected(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None = None) -> None:
        if current is None:
            self.current_pr = None
            self.btn_pr_open.setEnabled(False)
            return
        pr = current.data(Qt.ItemDataRole.UserRole)
        if not isinstance(pr, dict):
            return
        self.current_pr = pr
        self.btn_pr_open.setEnabled(True)
        self.pr_detail.setPlainText(_format_pr_detail(pr))
        if not self.current_path or self.busy:
            return
        entry = self.store.get(self.current_path)
        if entry is None:
            return
        status = inspect_repo(entry.path, entry.remote)
        if not status.slug:
            return
        slug, number = status.slug, pr.get("number")

        def job():
            token = github.resolve_token()
            if not token:
                return {"error": "sem token"}
            try:
                detail = github.pull_detail(slug, token, number)
                files = github.pull_files(slug, token, number)
            except github.GitHubError as exc:
                return {"error": str(exc)}
            return {"detail": detail, "files": files, "number": number}

        self._run_worker(job, self._on_pr_detail)

    def _on_pr_detail(self, payload: Any) -> None:
        if not self.current_pr:
            return
        if payload.get("number") != self.current_pr.get("number"):
            self._on_pr_selected(self.pulls_list.currentItem())
            return
        if payload.get("error"):
            return
        self.pr_detail.setPlainText(_format_pr_detail(self.current_pr, payload.get("detail"), payload.get("files")))

    def _prompt_merge_pull(self) -> None:
        if not self.current_pr:
            return
        method = self.merge_combo.currentData() or "merge"
        number = self.current_pr.get("number")
        title = self.current_pr.get("title", "")
        answer = QMessageBox.question(
            self,
            "Aceitar merge",
            f"Aceitar o merge do PR #{number} — {title}?\nMétodo: {method}",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.merge_pull(number, method)

    def merge_pull(self, number: int, method: str = "merge") -> None:
        if not self.current_path:
            return
        entry = self.store.get(self.current_path)
        if entry is None:
            return
        status = inspect_repo(entry.path, entry.remote)
        if not status.slug:
            return
        slug = status.slug

        def job():
            token = github.resolve_token()
            if not token:
                return {"ok": False, "error": "sem token do GitHub"}
            try:
                data = github.merge_pull(slug, token, number, method)
            except github.GitHubError as exc:
                return {"ok": False, "error": str(exc)}
            return {"ok": True, "message": (data or {}).get("message", "merge concluído"), "number": number, "method": method}

        self._run_worker(job, self._on_merge_done)

    def _on_merge_done(self, payload: Any) -> None:
        if payload.get("ok"):
            text = f"PR #{payload.get('number')} integrado ({payload.get('method')}): {payload.get('message')}"
            self._append_log(text)
            self.pr_detail.setPlainText(text)
            self._info("success", "Merge aceito", text)
            notify(self, "Git Panel", text, "info", 6000)
            self._pulls_loaded_for = None
            self._refresh_repos(select_path=self.current_path)
            self._refresh_pulls()
        else:
            error = payload.get("error", "falha no merge")
            self._append_log(f"merge falhou: {error}")
            self.pr_detail.setPlainText(f"Merge não aceito: {error}")
            self._info("warn", "Merge não aceito", error)
            notify(self, "Merge não aceito", error, "warn", 8000)

    def _open_pr_on_github(self) -> None:
        if not self.current_path or not self.current_pr:
            return
        entry = self.store.get(self.current_path)
        if entry is None:
            return
        status = inspect_repo(entry.path, entry.remote)
        if status.slug:
            QDesktopServices.openUrl(QUrl(f"https://github.com/{status.slug}/pull/{self.current_pr.get('number')}"))

    # --- comandos da barra e busca ---------------------------------------

    def _info(self, level: str, title: str, body: str = "") -> None:
        self.info_bar.show_message(level, title, body)

    def _refresh_all_repos(self) -> None:
        paths = [entry.path for entry in self.store.repos]
        if not paths:
            self._info("info", "Nenhum repositório", "Adicione uma pasta ou clone um repositório primeiro.")
            return

        def job():
            results = []
            for path in paths:
                res = run_git(path, "fetch", "--prune", timeout=180)
                results.append((path, res.ok, res.err or res.out or "ok"))
            return results

        self._run_worker(job, self._on_refresh_all_done)

    def _on_refresh_all_done(self, results: Any) -> None:
        ok = sum(1 for _, good, _ in results if good)
        self._append_log(f"fetch em {len(results)} repo(s): {ok} ok")
        for path, good, message in results:
            if not good:
                self._append_log(f"fetch falhou em {path}: {message}")
        level = "success" if ok == len(results) else ("error" if ok == 0 else "warn")
        self._info(level, "Atualizar tudo", f"{ok} de {len(results)} repositório(s) atualizados.")
        self._refresh_repos(select_path=self.current_path)

    # --- tema -------------------------------------------------------------

    def _set_theme_mode(self, mode: str) -> None:
        self.theme_mode = self.store.set_theme(mode)
        self._apply_theme(self.theme_mode)
        self._append_log(f"tema: {self.theme_mode}")

    def _apply_theme(self, mode: str) -> None:
        resolved = apply_theme(QApplication.instance(), mode)
        self.resolved_theme = resolved
        self.diff_view.set_theme(resolved)
        self.commit_diff_view.set_theme(resolved)
        self.conflict_edit.set_theme(resolved)
        self.info_bar.set_theme(resolved)
        for switch in self.findChildren(ToggleSwitch):
            switch.set_theme(resolved)
        for card in self.findChildren(Card):
            card.set_theme(resolved)
        self.repo_delegate.set_theme(resolved)
        self.repo_list.viewport().update()
        self.tabs.set_theme(resolved)
        self._clock_icon.setPixmap(pixmap("clock", tokens(resolved)["muted"], 16))
        for btn, mode in ((self.btn_theme_light, THEME_LIGHT), (self.btn_theme_dark, THEME_DARK)):
            btn.blockSignals(True)
            btn.setChecked(resolved == mode)
            btn.blockSignals(False)
        self._refresh_icons()

    def _on_system_scheme_changed(self) -> None:
        if self.theme_mode == THEME_SYSTEM:
            self._apply_theme(THEME_SYSTEM)

    # --- historico de commits ---------------------------------------------

    def _clear_history_tab(self) -> None:
        self.commits = []
        self.current_commit = None
        self._history_loaded_for = None
        self.commits_list.clear()
        self.commit_meta.setText("Selecione um commit para ver detalhes e diff.")
        self.commit_diff_view.clear()

    def _load_history(self, path: str | None) -> None:
        if not path:
            return
        self.commits = commit_history(path, limit=60)
        self._history_loaded_for = path
        self.current_commit = None
        self.commits_list.blockSignals(True)
        self.commits_list.clear()
        for commit in self.commits:
            refs = f"  [{', '.join(commit['refs'])}]" if commit.get("refs") else ""
            when = str(commit.get("date", ""))[:16].replace("T", " ")
            item = QListWidgetItem(f"{commit['short']}  {commit['subject']}{refs}\n{commit['author']} · {when}")
            item.setData(Qt.ItemDataRole.UserRole, commit["sha"])
            self.commits_list.addItem(item)
        if not self.commits:
            self.commits_list.addItem("(sem commits)")
        self.commits_list.blockSignals(False)
        self.commit_meta.setText(f"{len(self.commits)} commit(s). Selecione um para ver detalhes e diff.")
        self.commit_diff_view.clear()
        if self.commits:
            self.commits_list.setCurrentRow(0)
        self._update_action_buttons()

    def _on_commit_selected(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None = None) -> None:
        if current is None or not self.current_path:
            return
        sha = current.data(Qt.ItemDataRole.UserRole)
        if not sha:
            self.current_commit = None
            self.commit_diff_view.clear()
            return
        commit = next((c for c in self.commits if c["sha"] == sha), None)
        self.current_commit = {"sha": sha, "short": (commit or {}).get("short", sha[:7]), "subject": (commit or {}).get("subject", "")}
        self.commit_meta.setText(f"{self.current_commit['short']}  {self.current_commit['subject']} — carregando…")
        if self.busy:
            return
        path = self.current_path

        def job():
            detail = commit_detail(path, sha)
            diff = commit_diff(path, sha)
            return {"sha": sha, "detail": detail, "diff": diff}

        self._run_worker(job, self._on_commit_loaded)

    def _on_commit_loaded(self, payload: Any) -> None:
        if not self.current_commit:
            return
        if payload.get("sha") != self.current_commit.get("sha"):
            # o usuario trocou a selecao enquanto o commit anterior carregava
            self._on_commit_selected(self.commits_list.currentItem())
            return
        detail = payload.get("detail") or {}
        if detail.get("error"):
            self.commit_meta.setText(f"erro ao ler commit: {detail['error']}")
            self.commit_diff_view.clear()
            return
        lines = [f"{detail.get('short', '')}  {detail.get('subject', '')}"]
        lines.append(f"autor: {detail.get('author', '?')} <{detail.get('email', '')}>   {detail.get('date', '')}")
        if detail.get("body"):
            lines.append(detail["body"])
        files = detail.get("files") or []
        if files:
            lines.append(f"Arquivos ({len(files)}):")
            for f in files[:20]:
                binary = "  (binário)" if f.get("binary") else f"  (+{f.get('additions', 0)} −{f.get('deletions', 0)})"
                lines.append(f"  {f.get('status', '?')}  {f.get('path', '?')}{binary}")
            if len(files) > 20:
                lines.append(f"  … +{len(files) - 20} arquivo(s)")
        self.commit_meta.setText("\n".join(lines))
        self.commit_diff_view.set_diff(payload.get("diff", ""))

    # --- conflitos (rebase / merge) ---------------------------------------

    def _clear_conflict_tab(self) -> None:
        self._conflict_state = {"rebase": False, "merge": False, "in_progress": False, "files": []}
        self.current_conflict_file = None
        self.conflicts_list.blockSignals(True)
        self.conflicts_list.clear()
        self.conflicts_list.blockSignals(False)
        self.conflict_edit.set_content("")
        self.conflict_info.setText("")
        self.conflict_status.setText("Nenhum rebase ou merge em andamento.")
        self.tabs.set_badge(TAB_CONFLICTS, "")
        self._update_conflict_buttons()

    def _load_conflicts(self, path: str | None) -> None:
        if not path:
            return
        state = conflict_state(path)
        self._conflict_state = state
        previous = self.current_conflict_file
        files = state.get("files", [])
        self.tabs.set_badge(TAB_CONFLICTS, str(len(files)) if files else "")
        self.conflicts_list.blockSignals(True)
        self.conflicts_list.clear()
        selected_row = -1
        for row, name in enumerate(files):
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.conflicts_list.addItem(item)
            if name == previous:
                selected_row = row
        self.conflicts_list.blockSignals(False)
        if files:
            kind = "Rebase" if state.get("rebase") else "Merge"
            self.conflict_status.setText(
                f"{kind} em andamento — {len(files)} arquivo(s) em conflito. "
                "Resolva cada um (ours, theirs ou editando) e clique em Continuar."
            )
            self.conflicts_list.setCurrentRow(selected_row if selected_row >= 0 else 0)
        else:
            self.current_conflict_file = None
            self.conflict_edit.set_content("")
            self.conflict_info.setText("")
            if state.get("in_progress"):
                kind = "Rebase" if state.get("rebase") else "Merge"
                self.conflict_status.setText(f"{kind} em andamento, sem arquivos em conflito. Clique em Continuar.")
            else:
                self.conflict_status.setText("Nenhum rebase ou merge em andamento.")
        self._update_conflict_buttons()

    def _update_conflict_buttons(self) -> None:
        base = bool(self.current_path) and not self.busy
        has_file = base and bool(self.current_conflict_file)
        in_progress = base and bool(self._conflict_state.get("in_progress"))
        for btn in (self.btn_conf_ours, self.btn_conf_theirs, self.btn_conf_save):
            btn.setEnabled(has_file)
        self.btn_conf_continue.setEnabled(in_progress)
        self.btn_conf_abort.setEnabled(in_progress)
        self.btn_conf_reload.setEnabled(base)

    def _update_action_buttons(self) -> None:
        enabled = not self.busy and bool(self.current_path)
        for btn in self._action_buttons:
            btn.setEnabled(enabled)
        if not self.busy:
            self._update_branch_buttons()
        self._update_conflict_buttons()

    def _on_conflict_selected(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None = None) -> None:
        if current is None or not self.current_path:
            self.current_conflict_file = None
            self.conflict_edit.set_content("")
            self.conflict_info.setText("")
            self._update_conflict_buttons()
            return
        file_path = current.data(Qt.ItemDataRole.UserRole)
        if not file_path:
            return
        self.current_conflict_file = file_path
        self.conflict_edit.set_content(read_working_file(self.current_path, file_path))
        sides = conflict_sides(self.current_path, file_path)

        def count(text: str | None) -> str:
            return "ausente" if text is None else f"{len(text.splitlines())} linhas"

        self.conflict_info.setText(
            f"{file_path} — ours: {count(sides.get('ours'))} · theirs: {count(sides.get('theirs'))} · "
            f"base: {count(sides.get('base'))} · marcadores: {'sim' if has_conflict_markers(self.conflict_edit.toPlainText()) else 'não'}"
        )
        self._update_conflict_buttons()

    def resolve_selected_conflict(self, side: str) -> None:
        path, file_path = self.current_path, self.current_conflict_file
        if not path or not file_path:
            return
        label = "usar ours" if side == "ours" else "usar theirs"
        self._run_worker(lambda: resolve_conflict(path, file_path, side), lambda res: self._on_conflict_op(label, res))

    def save_conflict_resolution(self) -> None:
        path, file_path = self.current_path, self.current_conflict_file
        if not path or not file_path:
            return
        content = self.conflict_edit.toPlainText()
        if has_conflict_markers(content):
            self.conflict_status.setText(
                f"Ainda há marcadores de conflito em {file_path}. Resolva-os antes de salvar."
            )
            return
        self._run_worker(lambda: save_resolution(path, file_path, content), lambda res: self._on_conflict_op("salvar resolução", res))

    def continue_conflict(self) -> None:
        path = self.current_path
        if not path:
            return
        self._run_worker(lambda: continue_conflict_op(path), lambda res: self._on_conflict_op("continuar", res))

    def abort_conflict(self) -> None:
        path = self.current_path
        if not path:
            return
        self._run_worker(lambda: abort_conflict_op(path), lambda res: self._on_conflict_op("abortar", res))

    def _prompt_continue_conflict(self) -> None:
        if self._conflict_state.get("files"):
            answer = QMessageBox.question(
                self,
                "Continuar com conflitos",
                f"Ainda há {len(self._conflict_state['files'])} arquivo(s) em conflito. Tentar continuar mesmo assim?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.continue_conflict()

    def _prompt_abort_conflict(self) -> None:
        kind = "rebase" if self._conflict_state.get("rebase") else "merge"
        answer = QMessageBox.question(
            self,
            f"Abortar {kind}",
            f"Abortar o {kind} em andamento? As alterações feitas durante o {kind} são desfeitas.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.abort_conflict()

    def _on_conflict_op(self, label: str, result: Any) -> None:
        self._refresh_repos(select_path=self.current_path)
        self._load_conflicts(self.current_path)
        if result.ok:
            out = (result.out or "ok").splitlines()
            self._append_log(f"{label}: {result.out or 'ok'}")
            self._info("success", label.capitalize(), out[0] if out else "ok")
        else:
            err = result.err or result.out or "erro desconhecido"
            self._append_log(f"{label} falhou: {err}")
            self.conflict_status.setText(f"{self.conflict_status.text()}  —  {label} falhou: {err}")
            self._info("error", f"{label} falhou", err)

    # --- agendador embutido ----------------------------------------------

    def _tick_schedules(self) -> None:
        if self.busy or daemon.daemon_alive():
            return
        self.store.load()
        now = datetime.now()
        for entry in list(self.store.repos):
            auto = entry.auto_sync
            if not scheduler.is_due(auto, now):
                continue
            slot = scheduler.last_slot_before(auto, now)
            if slot is None:
                continue
            if not self.store.claim_slot(entry.path, scheduler.slot_id(slot)):
                continue
            snapshot = RepoEntry.from_dict(entry.to_dict())
            config_file = self.store.file
            entry_name = entry.name

            def job(snap=snapshot, cfg=config_file, run_at=now):
                worker_store = ConfigStore(cfg)
                result = run_sync(snap, now=run_at, store=worker_store)
                return entry_name, result

            self._run_worker(job, self._on_auto_sync_done)
            return

    def _on_auto_sync_done(self, payload: Any) -> None:
        name, result = payload
        self._append_log(f"[auto] {name}: {result.label}")
        level = "info" if result.ok else ("error" if result.status == "error" else "warn")
        self._info("success" if result.ok else level, f"Push automático — {name}", f"{result.status}: {result.detail}")
        notify(self, "Push automático", f"{name}: {result.status} — {result.detail}", level, 8000)
        self.store.load()
        self._refresh_repos(select_path=self.current_path)
        self._update_log()

    # --- GitHub -----------------------------------------------------------

    def _refresh_github(self) -> None:
        def job():
            token = github.resolve_token()
            if not token:
                return {"ok": False, "error": "sem token"}
            try:
                user = github.current_user(token)
                avatar = None
                url = user.get("avatar_url")
                if url:
                    try:
                        avatar = github.fetch_bytes(url)
                    except github.GitHubError:
                        avatar = None
            except github.GitHubError as exc:
                return {"ok": False, "error": str(exc)}
            return {"ok": True, "login": user.get("login", "?"), "avatar": avatar}

        self._run_worker(job, self._on_github_checked)

    def _on_github_checked(self, payload: Any) -> None:
        if isinstance(payload, dict) and payload.get("ok"):
            self.gh_login = payload["login"]
            self._show_account_avatar(payload.get("avatar"), self.gh_login)
        else:
            self.gh_login = None
            self._show_account_logged_out()

    def _show_account_avatar(self, data: bytes | None, login: str) -> None:
        t = tokens(self.resolved_theme)
        source = QPixmap()
        if data:
            source.loadFromData(data)
        pix = self._circular_avatar(source, 28) if not source.isNull() else self._initial_avatar(login, 28, t["accent"], t["accent_text"])
        self.btn_account.setText("")
        self.btn_account.setProperty("ghost", False)
        self.btn_account.setProperty("compact", False)
        self.btn_account.setProperty("avatar", True)
        self.btn_account.setIcon(QIcon(pix))
        self.btn_account.setIconSize(QSize(28, 28))
        self.btn_account.setFixedSize(32, 32)
        self.btn_account.setToolTip(f"GitHub: @{login}")
        self._repolish(self.btn_account)

    def _show_account_logged_out(self) -> None:
        t = tokens(self.resolved_theme)
        self.btn_account.setProperty("avatar", False)
        self.btn_account.setProperty("ghost", True)
        self.btn_account.setProperty("compact", True)
        self.btn_account.setMinimumSize(0, 0)
        self.btn_account.setMaximumSize(16777215, 16777215)
        self.btn_account.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.btn_account.setText("Entrar")
        self.btn_account.setIcon(icon("user", t["text"], 16))
        self.btn_account.setIconSize(QSize(16, 16))
        self.btn_account.setToolTip("Entrar com o GitHub")
        self.btn_account.adjustSize()
        self._repolish(self.btn_account)

    @staticmethod
    def _circular_avatar(source: QPixmap, size: int) -> QPixmap:
        dpr = 2
        side = size * dpr
        scaled = source.scaled(
            side,
            side,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        out = QPixmap(side, side)
        out.fill(Qt.GlobalColor.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addEllipse(0, 0, side, side)
        p.setClipPath(clip)
        p.drawPixmap((side - scaled.width()) // 2, (side - scaled.height()) // 2, scaled)
        p.end()
        out.setDevicePixelRatio(dpr)
        return out

    @staticmethod
    def _initial_avatar(login: str, size: int, bg: str, fg: str) -> QPixmap:
        dpr = 2
        side = size * dpr
        out = QPixmap(side, side)
        out.fill(Qt.GlobalColor.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(bg))
        p.drawEllipse(0, 0, side, side)
        font = p.font()
        font.setPixelSize(int(side * 0.52))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor(fg))
        p.drawText(out.rect(), Qt.AlignmentFlag.AlignCenter, (login[:1] or "?").upper())
        p.end()
        out.setDevicePixelRatio(dpr)
        return out

    def _on_account_clicked(self) -> None:
        if self.gh_login:
            self._refresh_github()
        else:
            self._connect_github()

    def _connect_github(self) -> None:
        token, ok = QInputDialog.getText(
            self,
            "Conectar GitHub",
            "Cole um Personal Access Token (escopos: repo, read:org):",
            QLineEdit.EchoMode.Password,
        )
        if not ok or not token.strip():
            self._refresh_github()
            return
        github.save_token(token.strip())

        def job():
            try:
                user = github.current_user(token.strip())
                avatar = None
                url = user.get("avatar_url")
                if url:
                    try:
                        avatar = github.fetch_bytes(url)
                    except github.GitHubError:
                        avatar = None
            except github.GitHubError as exc:
                return {"ok": False, "error": str(exc)}
            return {"ok": True, "login": user.get("login", "?"), "avatar": avatar}

        self._run_worker(job, self._on_github_checked)

    # --- infra da UI ------------------------------------------------------

    def _run_worker(self, fn: Callable[[], Any], on_done: Callable[[Any], None]) -> None:
        if self.busy:
            return
        self._set_busy(True)
        worker = FunctionWorker(fn)
        # Mantem referencia viva ate o sinal chegar; sem isso o worker e coletado antes do callback.
        self._active_worker = worker
        worker.signals.finished.connect(lambda result, cb=on_done: self._worker_finished(cb, result))
        worker.signals.failed.connect(self._worker_failed)
        self.pool.start(worker)

    def _worker_finished(self, cb: Callable[[Any], None], result: Any) -> None:
        self._active_worker = None
        self._set_busy(False)
        cb(result)

    def _worker_failed(self, message: str) -> None:
        self._active_worker = None
        self._set_busy(False)
        self._append_log(f"erro: {message}")

    def _set_busy(self, flag: bool) -> None:
        self.busy = flag
        enabled = not flag and bool(self.current_path)
        for btn in self._action_buttons:
            btn.setEnabled(enabled)
        self.commit_edit.setEnabled(enabled)
        self.btn_add.setEnabled(not flag)
        self.btn_clone.setEnabled(not flag)
        self.btn_reconnect.setEnabled(not flag)
        if not flag:
            self._update_branch_buttons()
        self._update_conflict_buttons()

    def _append_log(self, text: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{stamp}] {text}")

    def _update_log(self) -> None:
        records = read_log(limit=40)
        lines = []
        for rec in reversed(records):
            at = str(rec.get("at", ""))[:16].replace("T", " ")
            name = rec.get("name", "?")
            lines.append(f"{at}  {name}: {rec.get('status', '')} — {rec.get('detail', '')}")
        if not lines:
            lines = ["(sem registros ainda)"]
        self.log_view.setPlainText("\n".join(lines))
