# The GUI's Docs tab: a list of the documents (and the model examples folder) on the left, the selected one on the right.

# =========================================
# Imports
# =========================================

import os

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QTextBrowser, QWidget

from lib.support.defines import EMSIM_DIR, EXAMPLES_DIR

# =========================================
# Defines
# =========================================

DOCS_DIR = EMSIM_DIR / "docs"
DOCUMENTS = {
    "README": DOCS_DIR / "README.md",
    "Model guide": DOCS_DIR / "MODEL_GUIDE.md",
    "Solver physics": DOCS_DIR / "SOLVER_PHYSICS.md",
}

# =========================================
# Classes and functions
# =========================================

class DocsView(QWidget):
    """Shows the markdown docs rendered, laid out like the Results tab: the list is always there, the README is
    shown first. The last line opens the model examples folder in Explorer instead."""

    def __init__(self):
        """Build the list on the left (one line per document, then Model examples) and the document view on the right."""
        super().__init__()
        self.doc_list = QListWidget()
        self.doc_list.setFixedWidth(200)
        for title, document_path in DOCUMENTS.items():
            document_item = QListWidgetItem(title)
            document_item.setData(Qt.ItemDataRole.UserRole, document_path)
            document_item.setToolTip(f"Show {document_path.name}")
            self.doc_list.addItem(document_item)
        examples_item = QListWidgetItem("Model examples")
        examples_item.setToolTip(f"Open {EXAMPLES_DIR} in Explorer, to copy one into a project as its model.xml")
        self.doc_list.addItem(examples_item)
        self.doc_list.itemClicked.connect(self.open_item)
        self.document_view = QTextBrowser()
        self.document_view.setOpenExternalLinks(True)
        layout = QHBoxLayout(self)
        layout.addWidget(self.doc_list)
        layout.addWidget(self.document_view)
        self.doc_list.setCurrentRow(0)
        self.open_item(self.doc_list.item(0))

    def open_item(self, item):
        """Open the clicked line: its document in the view, or the model examples folder in Explorer."""
        document_path = item.data(Qt.ItemDataRole.UserRole)
        if document_path is None:
            os.startfile(EXAMPLES_DIR)
            return
        self.show_document(document_path)

    def show_document(self, document_path):
        """Show a markdown document rendered. setSource reads it as markdown by its .md ending, so links between the
        docs open in the same view, and web links in the browser."""
        if not document_path.is_file():
            self.document_view.setPlainText(f"{document_path} is missing")
            return
        self.document_view.setSource(QUrl.fromLocalFile(str(document_path)))
