import sys

# Ensure workspace root on sys.path
import os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import scripts.gui_pyqt as gui_mod
from PyQt5.QtWidgets import QMessageBox

# Build a patched delete_row that coerces PKs and checks rowcount

def _patched_delete_row(self):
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
        where[name] = gui_mod._coerce_value_for_column(selected.get(name), table.c[name])
    try:
        with self.engine.begin() as conn:
            stmt = gui_mod.delete(table).where(*[table.c[k] == where[k] for k in where])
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

# Patch the method
gui_mod.PyQtDBGui.delete_row = _patched_delete_row

# Run the original main
if __name__ == '__main__':
    gui_mod.main()
