from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .actions import ACTION_DEFINITIONS, build_default_params, get_action_definition
from .models import ScriptDocument, ScriptStep
from .runner import PyAutoGuiBackend, RunResult, ScriptRunner
from .samples import build_sample_script
from .storage import ScriptRepository, StoredScriptInfo, default_storage_root


class RunnerBridge(QObject):
    """Bridge execution thread messages back to the GUI thread."""

    log_message = Signal(str)
    finished = Signal(object)


class StepEditorDialog(QDialog):
    """Large modal editor for a single script step."""

    def __init__(self, step: ScriptStep, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._step = ScriptStep.from_dict(step.to_dict())
        self._field_widgets: dict[str, QWidget] = {}
        self._hydrating = False
        self._preview_backend: PyAutoGuiBackend | None = None

        self.setWindowTitle("编辑步骤")
        self.resize(820, 900)
        self.setMinimumSize(720, 780)
        self._build_ui()
        self._load_step()

        self.cursor_timer = QTimer(self)
        self.cursor_timer.timeout.connect(self._refresh_cursor_position)
        self.cursor_timer.start(250)

    @property
    def step(self) -> ScriptStep:
        """Return the edited step."""

        return self._step

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(14)

        header_box = QGroupBox("步骤基本信息")
        header_layout = QGridLayout(header_box)
        header_layout.setContentsMargins(16, 16, 16, 16)
        header_layout.setHorizontalSpacing(12)
        header_layout.setVerticalSpacing(12)
        header_layout.setColumnStretch(1, 1)

        self.step_name_edit = QLineEdit()
        self.step_name_edit.setMinimumHeight(42)
        self.step_action_combo = QComboBox()
        self.step_action_combo.setMinimumHeight(42)
        for definition in ACTION_DEFINITIONS:
            self.step_action_combo.addItem(f"{definition.category} · {definition.label}", definition.key)
        self.step_enabled_check = QCheckBox("启用该步骤")
        self.action_description = QLabel()
        self.action_description.setWordWrap(True)
        self.action_description.setObjectName("MutedLabel")
        self.step_summary_label = QLabel()
        self.step_summary_label.setWordWrap(True)

        header_layout.addWidget(QLabel("步骤名称"), 0, 0)
        header_layout.addWidget(self.step_name_edit, 0, 1)
        header_layout.addWidget(QLabel("动作类型"), 1, 0)
        header_layout.addWidget(self.step_action_combo, 1, 1)
        header_layout.addWidget(self.step_enabled_check, 2, 0, 1, 2)
        header_layout.addWidget(self.action_description, 3, 0, 1, 2)
        header_layout.addWidget(self.step_summary_label, 4, 0, 1, 2)
        root.addWidget(header_box)

        form_box = QGroupBox("动作参数")
        form_layout = QVBoxLayout(form_box)
        form_layout.setContentsMargins(16, 16, 16, 16)
        form_layout.setSpacing(12)

        self.editor_form = QFormLayout()
        self.editor_form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        self.editor_form.setLabelAlignment(Qt.AlignLeft | Qt.AlignBottom)
        self.editor_form.setFormAlignment(Qt.AlignTop)
        self.editor_form.setHorizontalSpacing(12)
        self.editor_form.setVerticalSpacing(14)

        form_container = QWidget()
        form_container.setObjectName("EditorFormContainer")
        form_container.setLayout(self.editor_form)

        form_scroll = QScrollArea()
        form_scroll.setWidgetResizable(True)
        form_scroll.setWidget(form_container)
        form_layout.addWidget(form_scroll, 1)

        helper_card = QFrame()
        helper_card.setObjectName("HelperCard")
        helper_layout = QGridLayout(helper_card)
        helper_layout.setContentsMargins(14, 14, 14, 14)
        helper_layout.setSpacing(10)
        helper_layout.addWidget(QLabel("实时坐标助手"), 0, 0, 1, 2)

        self.cursor_value_label = QLabel("当前鼠标：--, --")
        self.cursor_value_label.setObjectName("HelperValue")
        self.capture_xy_button = QPushButton("填入 X / Y")
        self.capture_from_button = QPushButton("填入起点")
        self.capture_to_button = QPushButton("填入终点")

        helper_layout.addWidget(self.cursor_value_label, 1, 0, 1, 2)
        helper_layout.addWidget(self.capture_xy_button, 2, 0)
        helper_layout.addWidget(self.capture_from_button, 2, 1)
        helper_layout.addWidget(self.capture_to_button, 3, 0, 1, 2)
        form_layout.addWidget(helper_card)
        root.addWidget(form_box, 1)

        button_box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        root.addWidget(button_box)

        self.step_name_edit.textChanged.connect(self._update_step_name)
        self.step_action_combo.currentIndexChanged.connect(self._change_step_action)
        self.step_enabled_check.toggled.connect(self._update_step_enabled)
        self.capture_xy_button.clicked.connect(lambda: self._apply_cursor_to_fields("x", "y"))
        self.capture_from_button.clicked.connect(lambda: self._apply_cursor_to_fields("from_x", "from_y"))
        self.capture_to_button.clicked.connect(lambda: self._apply_cursor_to_fields("to_x", "to_y"))

    def _load_step(self) -> None:
        definition = get_action_definition(self._step.action)
        self._hydrating = True
        self.step_name_edit.setText(self._step.name)
        self.step_enabled_check.setChecked(self._step.enabled)
        index = self.step_action_combo.findData(self._step.action)
        if index >= 0:
            self.step_action_combo.setCurrentIndex(index)
        self.action_description.setText(definition.description)
        self.step_summary_label.setText(f"步骤摘要：{self._step.summary}")
        self._rebuild_form()
        self._hydrating = False

    def _clear_form(self) -> None:
        while self.editor_form.rowCount():
            self.editor_form.removeRow(0)
        self._field_widgets.clear()

    def _rebuild_form(self) -> None:
        self._clear_form()
        definition = get_action_definition(self._step.action)
        for field in definition.fields:
            value = self._step.params.get(field.name, field.default)
            widget: QWidget
            if field.kind == "int":
                control = QSpinBox()
                control.setRange(int(field.minimum or -999999), int(field.maximum or 999999))
                control.setValue(int(value))
                control.setMinimumHeight(42)
                control.valueChanged.connect(lambda new_value, name=field.name: self._update_step_param(name, new_value))
                widget = control
            elif field.kind == "float":
                control = QDoubleSpinBox()
                control.setDecimals(field.decimals)
                control.setSingleStep(0.05)
                control.setRange(float(field.minimum or -999999.0), float(field.maximum or 999999.0))
                control.setValue(float(value))
                control.setMinimumHeight(42)
                control.valueChanged.connect(lambda new_value, name=field.name: self._update_step_param(name, new_value))
                widget = control
            elif field.kind == "choice":
                control = QComboBox()
                control.addItems(field.choices)
                control.setCurrentText(str(value))
                control.setMinimumHeight(42)
                control.currentTextChanged.connect(lambda new_value, name=field.name: self._update_step_param(name, new_value))
                widget = control
            elif field.kind == "multiline":
                control = QPlainTextEdit()
                control.setPlainText(str(value))
                control.setMinimumHeight(190)
                control.textChanged.connect(
                    lambda name=field.name, editor=control: self._update_step_param(name, editor.toPlainText())
                )
                widget = control
            else:
                control = QLineEdit()
                control.setText(str(value))
                control.setMinimumHeight(42)
                if field.placeholder:
                    control.setPlaceholderText(field.placeholder)
                control.textChanged.connect(lambda new_value, name=field.name: self._update_step_param(name, new_value))
                widget = control

            widget.setToolTip(field.help_text)
            self._field_widgets[field.name] = widget
            label = QLabel(field.label)
            label.setObjectName("FieldLabel")
            label.setWordWrap(True)
            self.editor_form.addRow(label, widget)
        self._update_capture_buttons()

    def _update_capture_buttons(self) -> None:
        field_names = set(self._field_widgets)
        self.capture_xy_button.setEnabled({"x", "y"}.issubset(field_names))
        self.capture_from_button.setEnabled({"from_x", "from_y"}.issubset(field_names))
        self.capture_to_button.setEnabled({"to_x", "to_y"}.issubset(field_names))

    def _set_field_value(self, field_name: str, value: int) -> None:
        widget = self._field_widgets.get(field_name)
        if widget is None:
            return
        if isinstance(widget, (QSpinBox, QDoubleSpinBox)):
            widget.setValue(value)
        elif isinstance(widget, QLineEdit):
            widget.setText(str(value))

    def _apply_cursor_to_fields(self, x_name: str, y_name: str) -> None:
        if self._preview_backend is None:
            try:
                self._preview_backend = PyAutoGuiBackend()
            except Exception as exc:
                QMessageBox.warning(self, "无法读取鼠标位置", str(exc))
                return
        try:
            x, y = self._preview_backend.cursor_position()
        except Exception as exc:
            QMessageBox.warning(self, "无法读取鼠标位置", str(exc))
            return
        if x_name not in self._field_widgets or y_name not in self._field_widgets:
            QMessageBox.information(self, "当前动作不支持", "当前动作没有对应的坐标字段。")
            return
        self._set_field_value(x_name, x)
        self._set_field_value(y_name, y)

    def _refresh_cursor_position(self) -> None:
        try:
            if self._preview_backend is None:
                self._preview_backend = PyAutoGuiBackend()
            x, y = self._preview_backend.cursor_position()
        except Exception:
            return
        self.cursor_value_label.setText(f"当前鼠标：{x}, {y}")

    def _update_step_name(self, value: str) -> None:
        if self._hydrating:
            return
        self._step.name = value.strip() or get_action_definition(self._step.action).label

    def _change_step_action(self) -> None:
        if self._hydrating:
            return
        action_key = str(self.step_action_combo.currentData())
        old_label = get_action_definition(self._step.action).label
        definition = get_action_definition(action_key)
        self._step.action = action_key
        self._step.params = build_default_params(action_key)
        if not self._step.name or self._step.name == old_label:
            self._step.name = definition.label
        self._hydrating = True
        self.step_name_edit.setText(self._step.name)
        self.action_description.setText(definition.description)
        self.step_summary_label.setText(f"步骤摘要：{self._step.summary}")
        self._rebuild_form()
        self._hydrating = False

    def _update_step_enabled(self, checked: bool) -> None:
        if self._hydrating:
            return
        self._step.enabled = checked

    def _update_step_param(self, name: str, value: object) -> None:
        if self._hydrating:
            return
        self._step.params[name] = value
        self.step_summary_label.setText(f"步骤摘要：{self._step.summary}")


class MacroStudioWindow(QMainWindow):
    """Main application window."""

    def __init__(self, repository: ScriptRepository | None = None) -> None:
        super().__init__()
        self.repository = repository or ScriptRepository()
        self.current_script = build_sample_script()
        self.current_path: Path | None = None
        self.is_dirty = False
        self._hydrating = False
        self._refreshing_table = False
        self._runner_thread: threading.Thread | None = None
        self._run_stop_event: threading.Event | None = None
        self._preview_backend: PyAutoGuiBackend | None = None
        self._execution_active = False
        self._library_cache: list[StoredScriptInfo] = []
        self._splitters_initialized = False

        self.bridge = RunnerBridge()
        self.bridge.log_message.connect(self.append_log)
        self.bridge.finished.connect(self._on_run_finished)

        self.setWindowTitle("Macro Studio - Windows 鼠标键盘脚本工作台")
        self.resize(1680, 1020)
        self.setMinimumSize(1360, 860)
        self._build_ui()
        self._apply_style()
        self._wire_shortcuts()
        self._load_script(self.current_script, None)
        self.refresh_library()
        self._start_cursor_timer()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        hero = QFrame()
        hero.setObjectName("HeroCard")
        hero.setMinimumHeight(124)
        hero.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(16, 12, 16, 12)
        hero_layout.setSpacing(12)

        hero_text = QVBoxLayout()
        hero_text.setSpacing(3)
        title = QLabel("Windows 自动化脚本工作台")
        title.setObjectName("HeroTitle")
        title.setWordWrap(True)
        subtitle = QLabel("每个步骤都用独立弹窗编辑，不再挤在小面板里。")
        subtitle.setObjectName("HeroSubtitle")
        subtitle.setWordWrap(True)
        self.storage_label = QLabel(f"脚本默认保存位置：{self.repository.scripts_dir}")
        self.storage_label.setObjectName("HeroMeta")
        self.storage_label.setWordWrap(True)
        hero_text.addWidget(title)
        hero_text.addWidget(subtitle)
        hero_text.addWidget(self.storage_label)
        hero_layout.addLayout(hero_text, 1)

        hero_actions = QGridLayout()
        hero_actions.setHorizontalSpacing(8)
        hero_actions.setVerticalSpacing(8)
        self.new_button = QPushButton("新建脚本")
        self.save_button = QPushButton("保存到脚本库")
        self.import_button = QPushButton("导入脚本")
        self.export_button = QPushButton("导出脚本")
        self.run_button = QPushButton("执行脚本")
        self.dry_run_button = QPushButton("模拟执行")
        self.stop_button = QPushButton("停止执行")
        self.stop_button.setEnabled(False)
        for button in (
            self.new_button,
            self.save_button,
            self.import_button,
            self.export_button,
            self.run_button,
            self.dry_run_button,
            self.stop_button,
        ):
            button.setMinimumHeight(30)
        hero_actions.addWidget(self.new_button, 0, 0)
        hero_actions.addWidget(self.save_button, 0, 1)
        hero_actions.addWidget(self.import_button, 1, 0)
        hero_actions.addWidget(self.export_button, 1, 1)
        hero_actions.addWidget(self.run_button, 2, 0)
        hero_actions.addWidget(self.dry_run_button, 2, 1)
        hero_actions.addWidget(self.stop_button, 3, 0, 1, 2)
        hero_layout.addLayout(hero_actions)
        root.addWidget(hero)

        meta_box = QGroupBox("脚本信息")
        meta_box.setMaximumHeight(148)
        meta_layout = QGridLayout(meta_box)
        meta_layout.setContentsMargins(14, 12, 14, 12)
        meta_layout.setHorizontalSpacing(12)
        meta_layout.setVerticalSpacing(8)
        self.name_edit = QLineEdit()
        self.name_edit.setMinimumHeight(34)
        self.description_edit = QPlainTextEdit()
        self.description_edit.setFixedHeight(52)
        self.loop_spin = QSpinBox()
        self.loop_spin.setRange(1, 9999)
        self.loop_spin.setMinimumHeight(34)
        self.stop_on_error_check = QCheckBox("遇到错误时立即停止")
        self.stop_on_error_check.setChecked(True)
        self.script_path_value = QLabel("尚未保存到脚本库")
        self.script_path_value.setObjectName("MutedLabel")
        meta_layout.addWidget(QLabel("脚本名称"), 0, 0)
        meta_layout.addWidget(self.name_edit, 0, 1)
        meta_layout.addWidget(QLabel("重复执行次数"), 0, 2)
        meta_layout.addWidget(self.loop_spin, 0, 3)
        meta_layout.addWidget(QLabel("脚本说明"), 1, 0, Qt.AlignTop)
        meta_layout.addWidget(self.description_edit, 1, 1, 1, 3)
        meta_layout.addWidget(self.stop_on_error_check, 2, 0, 1, 2)
        meta_layout.addWidget(QLabel("当前脚本文件"), 2, 2)
        meta_layout.addWidget(self.script_path_value, 2, 3)
        root.addWidget(meta_box)

        self.body_splitter = QSplitter(Qt.Horizontal)
        self.body_splitter.setChildrenCollapsible(False)
        self.body_splitter.setHandleWidth(12)
        self.body_splitter.addWidget(self._build_library_panel())
        self.body_splitter.addWidget(self._build_editor_panel())
        self.body_splitter.setStretchFactor(0, 0)
        self.body_splitter.setStretchFactor(1, 1)
        root.addWidget(self.body_splitter, 1)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.mode_status = QLabel("空闲")
        self.cursor_status = QLabel("鼠标位置：--, --")
        self.status_bar.addPermanentWidget(self.mode_status)
        self.status_bar.addPermanentWidget(self.cursor_status)

        self.new_button.clicked.connect(self.new_script)
        self.save_button.clicked.connect(self.save_to_library)
        self.import_button.clicked.connect(self.import_script)
        self.export_button.clicked.connect(self.export_script)
        self.run_button.clicked.connect(lambda: self.start_run(dry_run=False))
        self.dry_run_button.clicked.connect(lambda: self.start_run(dry_run=True))
        self.stop_button.clicked.connect(self.stop_run)
        self.name_edit.textChanged.connect(self._sync_script_meta)
        self.description_edit.textChanged.connect(self._sync_script_meta)
        self.loop_spin.valueChanged.connect(self._sync_script_meta)
        self.stop_on_error_check.toggled.connect(self._sync_script_meta)

    def _build_library_panel(self) -> QWidget:
        panel = QGroupBox("脚本库")
        panel.setMinimumWidth(210)
        panel.setMaximumWidth(280)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        self.library_search = QLineEdit()
        self.library_search.setPlaceholderText("搜索历史脚本")
        self.library_count_label = QLabel("0 个脚本")
        self.library_count_label.setObjectName("MutedLabel")
        self.library_list = QListWidget()
        self.library_open_button = QPushButton("加载选中脚本")
        self.library_delete_button = QPushButton("删除选中脚本")
        self.library_refresh_button = QPushButton("刷新脚本库")

        layout.addWidget(self.library_search)
        layout.addWidget(self.library_count_label)
        layout.addWidget(self.library_list, 1)
        layout.addWidget(self.library_open_button)
        layout.addWidget(self.library_delete_button)
        layout.addWidget(self.library_refresh_button)

        self.library_search.textChanged.connect(self._filter_library)
        self.library_open_button.clicked.connect(self.load_selected_library_script)
        self.library_delete_button.clicked.connect(self.delete_selected_library_script)
        self.library_refresh_button.clicked.connect(self.refresh_library)
        self.library_list.itemDoubleClicked.connect(lambda _item: self.load_selected_library_script())
        return panel

    def _build_editor_panel(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        toolbar_box = QGroupBox("步骤编排")
        toolbar_box.setMaximumHeight(82)
        toolbar_layout = QHBoxLayout(toolbar_box)
        toolbar_layout.setContentsMargins(14, 12, 14, 12)
        toolbar_layout.setSpacing(8)
        self.add_action_combo = QComboBox()
        self.add_action_combo.setMinimumHeight(34)
        for definition in ACTION_DEFINITIONS:
            self.add_action_combo.addItem(f"{definition.category} · {definition.label}", definition.key)
        self.add_step_button = QPushButton("添加步骤")
        self.edit_step_button = QPushButton("编辑步骤")
        self.duplicate_step_button = QPushButton("复制步骤")
        self.move_up_button = QPushButton("上移")
        self.move_down_button = QPushButton("下移")
        self.remove_step_button = QPushButton("删除步骤")
        toolbar_layout.addWidget(QLabel("动作模板"))
        toolbar_layout.addWidget(self.add_action_combo, 1)
        toolbar_layout.addWidget(self.add_step_button)
        toolbar_layout.addWidget(self.edit_step_button)
        toolbar_layout.addWidget(self.duplicate_step_button)
        toolbar_layout.addWidget(self.move_up_button)
        toolbar_layout.addWidget(self.move_down_button)
        toolbar_layout.addWidget(self.remove_step_button)
        layout.addWidget(toolbar_box, 0)

        steps_box = QGroupBox("步骤列表")
        steps_box.setMinimumHeight(300)
        steps_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        steps_layout = QVBoxLayout(steps_box)
        steps_layout.setContentsMargins(14, 14, 14, 14)
        steps_layout.setSpacing(8)
        self.steps_table = QTableWidget(0, 4)
        self.steps_table.setHorizontalHeaderLabels(["启用", "步骤名称", "动作", "摘要"])
        self.steps_table.verticalHeader().setVisible(False)
        self.steps_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.steps_table.setSelectionMode(QTableWidget.SingleSelection)
        self.steps_table.setFocusPolicy(Qt.WheelFocus)
        self.steps_table.setAlternatingRowColors(True)
        self.steps_table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.steps_table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.steps_table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.steps_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.steps_table.verticalScrollBar().setSingleStep(24)
        self.steps_table.horizontalHeader().setStretchLastSection(True)
        self.steps_table.horizontalHeader().setMinimumSectionSize(70)
        self.steps_table.setColumnWidth(0, 58)
        self.steps_table.setColumnWidth(1, 210)
        self.steps_table.setColumnWidth(2, 180)
        self.steps_table.setToolTip("鼠标移到表格上后可直接滚轮滚动，双击步骤可打开编辑窗口。")
        self.steps_table.itemSelectionChanged.connect(self._load_selected_step_into_preview)
        self.steps_table.itemChanged.connect(self._handle_table_item_changed)
        self.steps_table.itemDoubleClicked.connect(lambda _item: self.edit_selected_step())
        steps_layout.addWidget(self.steps_table)
        layout.addWidget(steps_box, 3)

        preview_box = QGroupBox("步骤详情")
        preview_box.setMinimumHeight(170)
        preview_box.setMaximumHeight(220)
        preview_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        preview_layout = QVBoxLayout(preview_box)
        preview_layout.setContentsMargins(14, 12, 14, 12)
        preview_layout.setSpacing(8)
        self.preview_name_label = QLabel("未选择步骤")
        self.preview_name_label.setObjectName("PreviewTitle")
        self.preview_meta_label = QLabel("请选择左侧步骤，然后点击“编辑步骤”或直接双击步骤。")
        self.preview_meta_label.setWordWrap(True)
        self.preview_meta_label.setObjectName("MutedLabel")
        self.action_description = QLabel("弹出窗口会显示完整参数表单，适合坐标、拖拽、组合键和文本输入等动作。")
        self.action_description.setWordWrap(True)
        self.action_description.setObjectName("MutedLabel")
        self.step_summary_label = QLabel("步骤摘要：")
        self.step_summary_label.setWordWrap(True)
        self.preview_hint_label = QLabel("推荐：双击步骤直接打开大窗口编辑。")
        self.preview_hint_label.setWordWrap(True)
        self.preview_hint_label.setObjectName("HintLabel")
        self.panel_edit_button = QPushButton("弹出窗口编辑当前步骤")
        self.panel_edit_button.setMinimumHeight(36)
        self.panel_edit_button.setEnabled(False)
        preview_layout.addWidget(self.preview_name_label)
        preview_layout.addWidget(self.preview_meta_label)
        preview_layout.addWidget(self.action_description)
        preview_layout.addWidget(self.step_summary_label)
        preview_layout.addWidget(self.preview_hint_label)
        preview_layout.addWidget(self.panel_edit_button)
        preview_layout.addStretch(1)
        layout.addWidget(preview_box, 1)

        log_box = QGroupBox("运行日志")
        log_box.setMinimumHeight(250)
        log_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        log_layout = QVBoxLayout(log_box)
        log_layout.setContentsMargins(14, 14, 14, 14)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(230)
        log_layout.addWidget(self.log_view)
        layout.addWidget(log_box, 3)

        self.add_step_button.clicked.connect(self.add_step)
        self.edit_step_button.clicked.connect(self.edit_selected_step)
        self.panel_edit_button.clicked.connect(self.edit_selected_step)
        self.duplicate_step_button.clicked.connect(self.duplicate_step)
        self.move_up_button.clicked.connect(lambda: self.move_step(-1))
        self.move_down_button.clicked.connect(lambda: self.move_step(1))
        self.remove_step_button.clicked.connect(self.remove_step)
        return container

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow {
                background: #f6f0e8;
            }
            QFrame#HeroCard {
                border-radius: 22px;
                background: qlineargradient(
                    x1: 0, y1: 0, x2: 1, y2: 1,
                    stop: 0 #173b3f,
                    stop: 0.55 #24545a,
                    stop: 1 #bc7844
                );
            }
            QLabel#HeroTitle {
                color: #fff8ef;
                font-size: 20px;
                font-weight: 700;
            }
            QLabel#HeroSubtitle {
                color: #f4e8dc;
                font-size: 12px;
            }
            QLabel#HeroMeta {
                color: #efe0cf;
                font-size: 10px;
            }
            QGroupBox {
                border: 1px solid #dbcdbd;
                border-radius: 16px;
                margin-top: 10px;
                font-weight: 700;
                color: #243638;
                background: #fffaf5;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 14px;
                padding: 0 6px;
            }
            QLineEdit, QPlainTextEdit {
                background: #fffefd;
                border: 1px solid #d8c6b4;
                border-radius: 10px;
                padding: 6px 9px;
                color: #203537;
                selection-background-color: #c87741;
                selection-color: white;
            }
            QSpinBox, QDoubleSpinBox, QComboBox {
                background: #fffefd;
                border: 1px solid #d8c6b4;
                border-radius: 10px;
                color: #203537;
                min-height: 32px;
                padding-left: 8px;
                padding-right: 28px;
                selection-background-color: #c87741;
                selection-color: white;
            }
            QListWidget, QTableWidget {
                background: #fffefd;
                border: 1px solid #d8c6b4;
                border-radius: 10px;
                color: #203537;
                selection-background-color: #c87741;
                selection-color: white;
                padding: 0;
            }
            QTableWidget {
                gridline-color: #efe2d4;
                alternate-background-color: #faf1e7;
            }
            QComboBox::drop-down {
                border: none;
                width: 28px;
            }
            QSpinBox::up-button, QSpinBox::down-button,
            QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
                width: 20px;
                border: none;
                background: transparent;
            }
            QScrollArea {
                border: 1px solid #ead9c7;
                border-radius: 14px;
                background: #fffdfa;
            }
            QWidget#EditorFormContainer {
                background: #fffdfa;
            }
            QPushButton {
                background: #234c50;
                color: #fff9f0;
                border: none;
                border-radius: 12px;
                padding: 7px 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background: #2d6064;
            }
            QPushButton:disabled {
                background: #b7ada3;
                color: #f5f0e8;
            }
            QLabel#MutedLabel {
                color: #6e6b66;
            }
            QLabel#FieldLabel {
                color: #294447;
                font-size: 14px;
                font-weight: 700;
                padding-top: 8px;
                padding-bottom: 2px;
            }
            QLabel#PreviewTitle {
                color: #173b3f;
                font-size: 18px;
                font-weight: 700;
            }
            QLabel#HintLabel {
                color: #7a421b;
                font-size: 12px;
                font-weight: 700;
            }
            QFrame#HelperCard {
                border-radius: 14px;
                background: #f3e2cf;
                border: 1px solid #d8c6b4;
            }
            QLabel#HelperValue {
                font-size: 18px;
                font-weight: 700;
                color: #7a421b;
            }
            QStatusBar {
                background: #fffaf5;
                color: #355053;
            }
            """
        )

    def _wire_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.new_script)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self.save_to_library)
        QShortcut(QKeySequence("F2"), self, activated=self.edit_selected_step)
        QShortcut(QKeySequence("F5"), self, activated=lambda: self.start_run(dry_run=False))
        QShortcut(QKeySequence("Ctrl+Shift+P"), self, activated=lambda: self.start_run(dry_run=True))
        QShortcut(QKeySequence("Escape"), self, activated=self.stop_run)

    def _start_cursor_timer(self) -> None:
        self.cursor_timer = QTimer(self)
        self.cursor_timer.timeout.connect(self._refresh_cursor_position)
        self.cursor_timer.start(250)

    def _refresh_cursor_position(self) -> None:
        try:
            if self._preview_backend is None:
                self._preview_backend = PyAutoGuiBackend()
            x, y = self._preview_backend.cursor_position()
        except Exception:
            return
        self.cursor_status.setText(f"鼠标位置：{x}, {y}")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._splitters_initialized:
            return
        self.body_splitter.setSizes([220, 1380])
        self._splitters_initialized = True

    def append_log(self, message: str) -> None:
        self.log_view.appendPlainText(message)
        self.log_view.verticalScrollBar().setValue(self.log_view.verticalScrollBar().maximum())

    def _filter_library(self) -> None:
        keyword = self.library_search.text().strip().lower()
        self.library_list.clear()
        visible = 0
        for item in self._library_cache:
            display_name = item.path.stem
            if keyword and keyword not in display_name.lower():
                continue
            list_item = QListWidgetItem(display_name)
            list_item.setData(Qt.UserRole, str(item.path))
            list_item.setToolTip(str(item.path))
            self.library_list.addItem(list_item)
            visible += 1
        self.library_count_label.setText(f"{visible} 个脚本")

    def refresh_library(self) -> None:
        self._library_cache = self.repository.list_scripts()
        self._filter_library()

    def _load_script(self, script: ScriptDocument, path: Path | None) -> None:
        self._hydrating = True
        self.current_script = script
        self.current_path = path
        self.name_edit.setText(script.name)
        self.description_edit.setPlainText(script.description)
        self.loop_spin.setValue(script.loop_count)
        self.stop_on_error_check.setChecked(script.stop_on_error)
        self.script_path_value.setText(str(path) if path else "尚未保存到脚本库")
        self._refresh_steps_table(select_row=0 if script.steps else None)
        self._hydrating = False
        self._set_dirty(False)
        if script.steps:
            self.steps_table.selectRow(0)
            self._load_selected_step_into_preview()
        else:
            self._clear_preview()
        self.append_log(f"已加载脚本：{script.name}")

    def _sync_script_meta(self) -> None:
        if self._hydrating:
            return
        self.current_script.name = self.name_edit.text().strip() or "未命名脚本"
        self.current_script.description = self.description_edit.toPlainText().strip()
        self.current_script.loop_count = self.loop_spin.value()
        self.current_script.stop_on_error = self.stop_on_error_check.isChecked()
        self._set_dirty(True)

    def _selected_row(self) -> int | None:
        row = self.steps_table.currentRow()
        return row if row >= 0 else None

    def _selected_step(self) -> ScriptStep | None:
        row = self._selected_row()
        if row is None or row >= len(self.current_script.steps):
            return None
        return self.current_script.steps[row]

    def _refresh_steps_table(self, select_row: int | None = None) -> None:
        self._refreshing_table = True
        self.steps_table.setRowCount(len(self.current_script.steps))
        for row, step in enumerate(self.current_script.steps):
            enabled_item = QTableWidgetItem("")
            enabled_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            enabled_item.setCheckState(Qt.Checked if step.enabled else Qt.Unchecked)
            name_item = QTableWidgetItem(step.name)
            action_item = QTableWidgetItem(get_action_definition(step.action).label)
            summary_item = QTableWidgetItem(step.summary)
            for item in (name_item, action_item, summary_item):
                item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            self.steps_table.setItem(row, 0, enabled_item)
            self.steps_table.setItem(row, 1, name_item)
            self.steps_table.setItem(row, 2, action_item)
            self.steps_table.setItem(row, 3, summary_item)
        self._refreshing_table = False
        if select_row is not None and 0 <= select_row < self.steps_table.rowCount():
            self.steps_table.selectRow(select_row)

    def _handle_table_item_changed(self, item: QTableWidgetItem) -> None:
        if self._refreshing_table or item.column() != 0:
            return
        row = item.row()
        if row < 0 or row >= len(self.current_script.steps):
            return
        self.current_script.steps[row].enabled = item.checkState() == Qt.Checked
        self._set_dirty(True)
        self._load_selected_step_into_preview()

    def _clear_preview(self) -> None:
        self.preview_name_label.setText("未选择步骤")
        self.preview_meta_label.setText("请选择左侧步骤，然后点击“编辑步骤”或直接双击步骤。")
        self.action_description.setText("弹出窗口会显示完整参数表单，适合坐标、拖拽、组合键和文本输入等动作。")
        self.step_summary_label.setText("步骤摘要：")
        self.panel_edit_button.setEnabled(False)
        self.edit_step_button.setEnabled(False)

    def _load_selected_step_into_preview(self) -> None:
        step = self._selected_step()
        if step is None:
            self._clear_preview()
            return
        definition = get_action_definition(step.action)
        state_text = "已启用" if step.enabled else "已禁用"
        self.preview_name_label.setText(step.name)
        self.preview_meta_label.setText(f"动作：{definition.label}　|　分类：{definition.category}　|　状态：{state_text}")
        self.action_description.setText(definition.description)
        self.step_summary_label.setText(f"步骤摘要：{step.summary}")
        self.panel_edit_button.setEnabled(True)
        self.edit_step_button.setEnabled(True)

    def new_script(self) -> None:
        if not self.maybe_save_before_continue():
            return
        self._load_script(build_sample_script(), None)

    def save_to_library(self) -> bool:
        self._sync_script_meta()
        try:
            path = self.repository.save_script(self.current_script, self.current_path)
        except Exception as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
            return False
        self.current_path = path
        self.script_path_value.setText(str(path))
        self._set_dirty(False)
        self.refresh_library()
        self._select_library_path(path)
        self.append_log(f"脚本已保存：{path}")
        return True

    def _select_library_path(self, path: Path) -> None:
        for index in range(self.library_list.count()):
            item = self.library_list.item(index)
            if Path(str(item.data(Qt.UserRole))) == path:
                self.library_list.setCurrentItem(item)
                break

    def load_selected_library_script(self) -> None:
        item = self.library_list.currentItem()
        if item is None:
            return
        if not self.maybe_save_before_continue():
            return
        path = Path(str(item.data(Qt.UserRole)))
        script = self.repository.load_script(path)
        self._load_script(script, path)

    def delete_selected_library_script(self) -> None:
        item = self.library_list.currentItem()
        if item is None:
            return
        path = Path(str(item.data(Qt.UserRole)))
        reply = QMessageBox.question(
            self,
            "删除脚本",
            f"确定要删除脚本 “{path.stem}” 吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        self.repository.delete_script(path)
        self.refresh_library()
        self.append_log(f"已删除脚本：{path}")

    def import_script(self) -> None:
        if not self.maybe_save_before_continue():
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "导入脚本",
            str(default_storage_root()),
            "JSON Script (*.json)",
        )
        if not file_path:
            return
        try:
            saved_path = self.repository.import_script(Path(file_path))
            script = self.repository.load_script(saved_path)
        except Exception as exc:
            QMessageBox.critical(self, "导入失败", str(exc))
            return
        self.refresh_library()
        self._select_library_path(saved_path)
        self._load_script(script, saved_path)

    def export_script(self) -> None:
        self._sync_script_meta()
        suggested = self.current_script.name.replace("/", "_")
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出脚本",
            str(self.repository.scripts_dir / f"{suggested}.json"),
            "JSON Script (*.json)",
        )
        if not file_path:
            return
        try:
            path = self.repository.export_script(self.current_script, Path(file_path))
        except Exception as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        self.append_log(f"脚本已导出：{path}")

    def edit_selected_step(self) -> None:
        row = self._selected_row()
        step = self._selected_step()
        if row is None or step is None:
            return
        dialog = StepEditorDialog(step, self)
        if dialog.exec() != QDialog.Accepted:
            return
        self.current_script.steps[row] = dialog.step
        self._refresh_steps_table(select_row=row)
        self._load_selected_step_into_preview()
        self._set_dirty(True)
        self.append_log(f"已更新步骤：{dialog.step.name}")

    def add_step(self) -> None:
        action_key = str(self.add_action_combo.currentData())
        definition = get_action_definition(action_key)
        row = self._selected_row()
        insert_at = len(self.current_script.steps) if row is None else row + 1
        step = ScriptStep(action=action_key, name=definition.label, params=build_default_params(action_key))
        self.current_script.steps.insert(insert_at, step)
        dialog = StepEditorDialog(step, self)
        if dialog.exec() == QDialog.Accepted:
            self.current_script.steps[insert_at] = dialog.step
            self._refresh_steps_table(select_row=insert_at)
            self._load_selected_step_into_preview()
            self._set_dirty(True)
            self.append_log(f"已添加步骤：{dialog.step.name}")
            return
        self.current_script.steps.pop(insert_at)
        self._refresh_steps_table(select_row=min(insert_at - 1, len(self.current_script.steps) - 1))
        if self.current_script.steps:
            self._load_selected_step_into_preview()
        else:
            self._clear_preview()

    def duplicate_step(self) -> None:
        row = self._selected_row()
        step = self._selected_step()
        if row is None or step is None:
            return
        clone = ScriptStep.from_dict(step.to_dict())
        clone.step_id = f"{clone.step_id}_copy"
        clone.name = f"{step.name} - 副本"
        self.current_script.steps.insert(row + 1, clone)
        self._refresh_steps_table(select_row=row + 1)
        self._load_selected_step_into_preview()
        self._set_dirty(True)

    def move_step(self, offset: int) -> None:
        row = self._selected_row()
        if row is None:
            return
        target = row + offset
        if target < 0 or target >= len(self.current_script.steps):
            return
        self.current_script.steps[row], self.current_script.steps[target] = (
            self.current_script.steps[target],
            self.current_script.steps[row],
        )
        self._refresh_steps_table(select_row=target)
        self._load_selected_step_into_preview()
        self._set_dirty(True)

    def remove_step(self) -> None:
        row = self._selected_row()
        if row is None:
            return
        removed = self.current_script.steps.pop(row)
        self._refresh_steps_table(select_row=min(row, len(self.current_script.steps) - 1))
        if self.current_script.steps:
            self._load_selected_step_into_preview()
        else:
            self._clear_preview()
        self._set_dirty(True)
        self.append_log(f"已删除步骤：{removed.name}")

    def _set_dirty(self, dirty: bool) -> None:
        self.is_dirty = dirty
        marker = "*" if dirty else ""
        self.setWindowTitle(f"{marker}{self.current_script.name} - Macro Studio")

    def maybe_save_before_continue(self) -> bool:
        if not self.is_dirty:
            return True
        reply = QMessageBox.question(
            self,
            "脚本尚未保存",
            "当前脚本有未保存修改，是否先保存到脚本库？",
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
            QMessageBox.Yes,
        )
        if reply == QMessageBox.Cancel:
            return False
        if reply == QMessageBox.Yes:
            return self.save_to_library()
        return True

    def start_run(self, *, dry_run: bool) -> None:
        if self._execution_active:
            return
        self._sync_script_meta()
        if not self.current_script.steps:
            QMessageBox.information(self, "无法执行", "请至少添加一个步骤。")
            return
        script = self.current_script.clone()
        self._execution_active = True
        self._run_stop_event = threading.Event()
        self.run_button.setEnabled(False)
        self.dry_run_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.mode_status.setText("模拟执行中" if dry_run else "执行中")
        self.append_log("开始模拟执行。" if dry_run else "开始真实执行。")

        def worker() -> None:
            try:
                backend = PyAutoGuiBackend()
                runner = ScriptRunner(backend=backend)
                result = runner.execute(
                    script,
                    stop_event=self._run_stop_event,
                    log=self.bridge.log_message.emit,
                    dry_run=dry_run,
                )
            except Exception as exc:
                result = RunResult(
                    completed=False,
                    successful=False,
                    stopped=False,
                    steps_executed=0,
                    errors=[str(exc)],
                )
                self.bridge.log_message.emit(f"执行器异常：{exc}")
            self.bridge.finished.emit(result)

        self._runner_thread = threading.Thread(target=worker, daemon=True)
        self._runner_thread.start()

    def stop_run(self) -> None:
        if self._run_stop_event is not None:
            self._run_stop_event.set()
            self.append_log("已请求停止当前执行。")

    def _on_run_finished(self, result: object) -> None:
        self._execution_active = False
        self.run_button.setEnabled(True)
        self.dry_run_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        run_result = result if isinstance(result, RunResult) else RunResult(False, False, False, 0, ["未知结果"])
        if run_result.successful and run_result.completed:
            self.mode_status.setText("执行完成")
            self.append_log(f"执行完成，共执行 {run_result.steps_executed} 个步骤。")
        elif run_result.stopped:
            self.mode_status.setText("已停止")
            self.append_log("执行已停止。")
        else:
            self.mode_status.setText("执行失败")
            for error in run_result.errors:
                self.append_log(f"错误：{error}")

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self.maybe_save_before_continue():
            event.ignore()
            return
        self.stop_run()
        event.accept()


def run_gui() -> int:
    """Run the Qt event loop."""

    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    font = QFont("Microsoft YaHei UI", 10)
    if not font.exactMatch():
        font = QFont("Segoe UI", 10)
    app.setFont(font)
    window = MacroStudioWindow()
    window.show()
    return app.exec()
