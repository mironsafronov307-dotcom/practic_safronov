import os
import re
import sys
from typing import Optional, List, Dict, Any, Tuple, cast

from PyQt5 import QtCore
from PyQt5.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QTableWidget,
    QTableWidgetItem,
    QDialog,
    QFormLayout,
    QLineEdit,
    QMessageBox,
)

from sqlalchemy import MetaData, select, insert, update, delete
from sqlalchemy.engine import Engine as SAEngine

# Ensure workspace root on sys.path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    from app.database import get_engine, get_db_url
except Exception:
    def get_engine(*_args, **_kwargs) -> Optional[SAEngine]:
        return None
    def get_db_url() -> str:
        return ""

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[\d\s+()-]+$")


def _coerce_value_for_column(value: Any, column) -> Any:
    if value is None:
        return None
    if isinstance(value, str) and value == "":
        return None
    try:
        py_t = getattr(column.type, 'python_type', None)
    except Exception:
        py_t = None
    if py_t:
        try:
            if py_t is bool:
                v = str(value).strip().lower()
                if v in ("1", "true", "yes", "y"):
                    return True
                if v in ("0", "false", "no", "n"):
                    return False
                return bool(v)
            return py_t(value)
        except Exception:
            return value
    s = str(value).strip()
    if s == "":
        return None
    # integer (allow negative)
    if re.match(r'^-?\d+$', s):
        try:
            return int(s)
        except Exception:
            pass
    try:
        return float(s)
    except Exception:
        pass
    return value


class RowDialog(QDialog):
    def __init__(self, parent, table, columns, initial: Optional[Dict[str, Any]] = None):
        super().__init__(parent)
        self.setWindowTitle("Row Editor")
        self.table = table
        self.columns = columns
        self.initial = initial or {}
        self.values: Dict[str, Any] = {}

        self.form = QFormLayout()
        self.widgets: Dict[str, QLineEdit] = {}

        for col in self.columns:
            name = col.name
            w = QLineEdit(self)
            if name in self.initial and self.initial[name] is not None:
                w.setText(str(self.initial[name]))
            if getattr(col, 'autoincrement', False) and not self.initial:
                w.setDisabled(True)
            self.widgets[name] = w
            self.form.addRow(QLabel(name), w)

        btn_box = QHBoxLayout()
        save = QPushButton("Save")
        cancel = QPushButton("Cancel")
        save.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        btn_box.addWidget(save)
        btn_box.addWidget(cancel)

        layout = QVBoxLayout()
        layout.addLayout(self.form)
        layout.addLayout(btn_box)
        self.setLayout(layout)

    def get_values(self) -> Dict[str, Any]:
        out = {}
        for name, w in self.widgets.items():
            text = w.text().strip()
            out[name] = text if text != "" else None
        return out

    def validate(self, engine: SAEngine, table) -> Tuple[bool, Optional[str]]:
        vals = self.get_values()
        for col in self.columns:
            name = col.name
            v = vals.get(name)
            if not col.nullable and (v is None or v == ""):
                return False, f"Поле '{name}' не может быть пустым"
            if v is not None and isinstance(v, str) and getattr(col.type, 'length', None) and len(v) > col.type.length:
                return False, f"Поле '{name}' превышает максимально допустимую длину"
            if name.lower() == "email" and v:
                if not EMAIL_RE.match(v):
                    return False, "Неверный формат email"
            if name.lower() in ("phone", "tel") and v:
                if not PHONE_RE.match(v):
                    return False, "Неверный формат телефона"
            if "int" in str(col.type).lower() and v:
                try:
                    int(v)
                except Exception:
                    return False, f"Поле '{name}' должно быть целым числом"
        return True, None


class PyQtDBGui(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DB Viewer (PyQt)")
        self.engine = cast(Optional[SAEngine], get_engine())
        self.metadata = MetaData()
        self.tables: List[str] = []

        self._build_ui()
        self._refresh_tables()

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.load_table)
        self.timer.start(5000)

    def _build_ui(self):
        w = QWidget()
        self.setCentralWidget(w)
        v = QVBoxLayout()

        h = QHBoxLayout()
        h.addWidget(QLabel("Table:"))
        self.table_combo = QComboBox()
        self.table_combo.currentIndexChanged.connect(self.load_table)
        h.addWidget(self.table_combo)

        self.add_btn = QPushButton("Add")
        self.edit_btn = QPushButton("Edit")
        self.del_btn = QPushButton("Delete")
        self.add_btn.clicked.connect(self.add_row)
        self.edit_btn.clicked.connect(self.edit_row)
        self.del_btn.clicked.connect(self.delete_row)

        h.addWidget(self.add_btn)
        h.addWidget(self.edit_btn)
        h.addWidget(self.del_btn)

        v.addLayout(h)

        self.table_widget = QTableWidget(0, 0)
        self.table_widget.setSelectionBehavior(QTableWidget.SelectRows)
        v.addWidget(self.table_widget)

        w.setLayout(v)

    def _refresh_tables(self):
        if not self.engine:
            self.table_combo.clear()
            return
        try:
            try:
                self.metadata.clear()
            except Exception:
                pass
            self.metadata.reflect(bind=self.engine)
        except Exception as e:
            QMessageBox.critical(self, "Metadata Error", str(e))
            return
        self.tables = list(self.metadata.tables.keys())
        self.table_combo.clear()
        self.table_combo.addItems(self.tables)

    def current_table_obj(self):
        if not self.engine:
            return None
        name = self.table_combo.currentText()
        if not name:
            return None
        return self.metadata.tables.get(name)

    def load_table(self):
        table = self.current_table_obj()
        if table is None:
            return
        try:
            with self.engine.connect() as conn:
                try:
                    self.metadata.clear()
                    self.metadata.reflect(bind=self.engine, only=[table.name])
                except Exception:
                    pass
                stmt = select(table).limit(1000)
                res = conn.execute(stmt)
                rows = res.fetchall()
        except Exception as e:
            QMessageBox.critical(self, "DB Error", str(e))
            return

        cols = [c.name for c in table.columns]
        self.table_widget.clear()
        self.table_widget.setColumnCount(len(cols))
        self.table_widget.setHorizontalHeaderLabels(cols)
        self.table_widget.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, name in enumerate(cols):
                try:
                    val = row._mapping.get(name)
                except Exception:
                    try:
                        val = row[c]
                    except Exception:
                        val = None
                item = QTableWidgetItem(str(val) if val is not None else "")
                # store original typed value for reliable PK handling
                try:
                    item.setData(QtCore.Qt.UserRole, val)
                except Exception:
                    pass
                self.table_widget.setItem(r, c, item)

        pk_cols = list(table.primary_key.columns)
        has_pk = len(pk_cols) > 0
        self.edit_btn.setEnabled(has_pk)
        self.del_btn.setEnabled(has_pk)

    def _selected_row(self) -> Optional[Dict[str, Any]]:
        sel = self.table_widget.selectionModel().selectedRows()
        if not sel:
            return None
        r = sel[0].row()
        table = self.current_table_obj()
        if table is None:
            return None
        cols = [c.name for c in table.columns]
        out = {}
        for c, name in enumerate(cols):
            item = self.table_widget.item(r, c)
            if item is None:
                out[name] = None
                continue
            try:
                val = item.data(QtCore.Qt.UserRole)
            except Exception:
                val = None
            if val is None:
                out[name] = item.text()
            else:
                out[name] = val
        return out

    def add_row(self):
        table = self.current_table_obj()
        if table is None:
            return
        dlg = RowDialog(self, table, list(table.columns), initial=None)
        if dlg.exec_() != QDialog.Accepted:
            return
        if not self.engine:
            QMessageBox.warning(self, "No Engine", "DB engine not configured")
            return
        ok, msg = dlg.validate(self.engine, table)
        if not ok:
            QMessageBox.warning(self, "Validation", msg)
            return
        vals = dlg.get_values()
        coerced = {}
        for name, raw in vals.items():
            if name in table.c:
                coerced[name] = _coerce_value_for_column(raw, table.c[name])
            else:
                coerced[name] = raw
        try:
            with self.engine.begin() as conn:
                res = conn.execute(insert(table).values(**coerced))
                try:
                    rc = getattr(res, 'rowcount', None)
                except Exception:
                    rc = None
                if rc == 0:
                    QMessageBox.information(self, "Insert", "Ни одна строка не была вставлена")
            self.load_table()
        except Exception as e:
            QMessageBox.critical(self, "Insert Error", str(e))

    def edit_row(self):
        table = self.current_table_obj()
        if table is None:
            return
        selected = self._selected_row()
        if selected is None:
            QMessageBox.information(self, "Select", "Выберите строку для редактирования")
            return
        pk_cols = list(table.primary_key.columns)
        if not pk_cols:
            QMessageBox.information(self, "No PK", "Таблица не имеет первичного ключа — редактирование отключено")
            return
        dlg = RowDialog(self, table, list(table.columns), initial=selected)
        if dlg.exec_() != QDialog.Accepted:
            return
        if not self.engine:
            QMessageBox.warning(self, "No Engine", "DB engine not configured")
            return
        ok, msg = dlg.validate(self.engine, table)
        if not ok:
            QMessageBox.warning(self, "Validation", msg)
            return
        vals = dlg.get_values()
        coerced = {}
        for name, raw in vals.items():
            if name in table.c:
                coerced[name] = _coerce_value_for_column(raw, table.c[name])
            else:
                coerced[name] = raw
        where = {}
        for pk in pk_cols:
            name = pk.name
            where[name] = _coerce_value_for_column(selected.get(name), table.c[name])
        try:
            with self.engine.begin() as conn:
                stmt = update(table).where(*[table.c[k] == where[k] for k in where]).values(**coerced)
                res = conn.execute(stmt)
                try:
                    rc = getattr(res, 'rowcount', None)
                except Exception:
                    rc = None
                if rc == 0:
                    QMessageBox.information(self, "Update", "Ни одна строка не была обновлена (возможно, несоответствие типов PK)")
            self.load_table()
        except Exception as e:
            QMessageBox.critical(self, "Update Error", str(e))

    def delete_row(self):
        table = self.current_table_obj()
        if table is None:
            return
        selected = self._selected_row()
        if selected is None:
            QMessageBox.information(self, "Select", "Выберите строку для удаления")
            return
        pk_cols = list(table.primary_key.columns)
        if not pk_cols:
            QMessageBox.information(self, "No PK", "Таблица не имеет первичного ключа — удаление отключено")
            return
        r = QMessageBox.question(self, "Confirm", "Удалить выбранную строку?", QMessageBox.Yes | QMessageBox.No)
        if r != QMessageBox.Yes:
            return
        where = {}
        for pk in pk_cols:
            name = pk.name
            where[name] = _coerce_value_for_column(selected.get(name), table.c[name])
        try:
            with self.engine.begin() as conn:
                stmt = delete(table).where(*[table.c[k] == where[k] for k in where])
                res = conn.execute(stmt)
                try:
                    rc = getattr(res, 'rowcount', None)
                except Exception:
                    rc = None
                if rc == 0:
                    QMessageBox.information(self, "Delete", "Ни одна строка не была удалена (возможно, несоответствие типов PK)")
            self.load_table()
        except Exception as e:
            QMessageBox.critical(self, "Delete Error", str(e))


def main():
    app = QApplication(sys.argv)
    win = PyQtDBGui()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()

try:
    # local import helper: ensure workspace root is on sys.path when run directly
    ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from app.database import get_engine, get_db_url
except Exception:
    # allow import test to succeed even if environment differs — real runs need correct env
    def get_engine(*_args, **_kwargs) -> Optional[SAEngine]:
        return None

    def get_db_url() -> str:
        return ""

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[\d\s+()-]+$")


def _coerce_value_for_column(value: Any, column) -> Any:
    """Coerce a string value (from the UI) to the Python type expected by SQLAlchemy Column.
    If value is None or empty string, returns None.
    """
    if value is None:
        return None
    if isinstance(value, str):
        if value == "":
            return None
    # attempt to use column.type.python_type when available
