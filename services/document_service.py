"""
Document service for The Highlight Chatbot.
Loads the knowledge base (PDFs) used to answer client questions.
"""

import logging
import threading
from pathlib import Path

import pymupdf

from config import config

logger = logging.getLogger(__name__)


class DocumentService:
    """Extracts and caches the text of the PDFs in the documents folder."""
    
    def __init__(self, docs_dir: str = None):
        self.docs_dir = Path(docs_dir or config.DOCS_DIR)
        self._lock = threading.Lock()
        self._signature = None
        self._text = ""
    
    def get_context(self) -> str:
        """Get the text of all documents, re-reading them only when they change."""
        with self._lock:
            files = sorted(self.docs_dir.glob('*.pdf'))
            signature = [(f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in files]
            if signature != self._signature:
                self._text = self._load(files)
                self._signature = signature
            return self._text
    
    def _load(self, files: list) -> str:
        """Extract text, skipping files that cannot be read."""
        texts = []
        for path in files:
            try:
                with pymupdf.open(path) as doc:
                    texts.append("\n".join(page.get_text() for page in doc))
            except Exception as e:
                logger.error("Could not read %s: %s", path.name, e)
        
        text = "\n\n".join(texts).strip()
        if not text:
            logger.warning("Knowledge base is empty: no readable PDFs in %s", self.docs_dir)
        if len(text) > config.MAX_CONTEXT_CHARS:
            logger.warning("Knowledge base truncated from %d to %d characters",
                           len(text), config.MAX_CONTEXT_CHARS)
        return text[:config.MAX_CONTEXT_CHARS]


# Singleton instance
document_service = DocumentService()
